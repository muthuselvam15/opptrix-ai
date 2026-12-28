
import hashlib
import logging
import re
from typing import Any, Optional
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx

from app.config.settings import get_industry_by_id, get_settings, load_industries_config
from app.db.repository import get_http_cache, set_http_cache

logger = logging.getLogger("opptrix.scoring")
MISSING = "Not available"


def _normalize_url(url: str) -> Optional[str]:
    if not url or url == MISSING:
        return None
    u = url.strip()
    if not u.startswith(("http://", "https://")):
        u = "https://" + u
    parsed = urlparse(u)
    if not parsed.netloc or "." not in parsed.netloc:
        return None
    return u


def _robots_allows(url: str, user_agent: str, timeout: int) -> tuple[bool, str]:
    parsed = urlparse(url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    cache_key = f"robots:{hashlib.sha256(robots_url.encode('utf-8')).hexdigest()}"
    hit = get_http_cache(cache_key)
    robots_txt = ""

    if hit:
        robots_txt = hit["body"]
    else:
        try:
            with httpx.Client(
                timeout=timeout,
                headers={"User-Agent": user_agent},
                follow_redirects=True,
            ) as client:
                resp = client.get(robots_url)
                if resp.status_code == 200:
                    robots_txt = resp.text
            set_http_cache(cache_key, robots_url, 200, robots_txt, 86400)
        except Exception:
            return True, "robots.txt unreachable"

    if not robots_txt.strip():
        return True, "no robots.txt rules"

    rp = RobotFileParser()
    rp.parse(robots_txt.splitlines())
    allowed = rp.can_fetch(user_agent, url)
    return allowed, "allowed by robots.txt" if allowed else "disallowed by robots.txt"


def _fetch_homepage_cached(
    url: str,
    user_agent: str,
    timeout: int,
    ttl: int,
) -> tuple[Optional[str], Optional[str]]:
    """Fetch homepage HTML respecting robots.txt and cache."""
    if urlparse(url).netloc.endswith(".example"):
        return None, "non-routable .example domain"

    allowed, robots_note = _robots_allows(url, user_agent, timeout)
    if not allowed:
        return None, f"Skipped ({robots_note})"

    cache_key = f"site:{hashlib.sha256(url.encode('utf-8')).hexdigest()}"
    hit = get_http_cache(cache_key)

    if hit:
        return hit["body"], None

    try:
        with httpx.Client(
            timeout=timeout,
            headers={"User-Agent": user_agent},
            follow_redirects=True,
        ) as client:
            resp = client.get(url)
            if resp.status_code >= 400:
                return None, f"HTTP {resp.status_code}"

            html = resp.text[:250_000]

        set_http_cache(cache_key, url, resp.status_code, html, ttl)
        return html, None

    except Exception as exc:
        logger.warning("Homepage inspection failed: %s", type(exc).__name__)
        return None, type(exc).__name__


def _contains_whole_term(text: str, term: str) -> bool:
    """Match a complete word or phrase, not a substring inside another word."""
    term = term.strip().lower()
    if not term:
        return False

    pattern = rf"(?<!\w){re.escape(term)}(?!\w)"
    return re.search(pattern, text.lower()) is not None


def _select_checks_for_service(
    industry_cfg: dict[str, Any],
    service_offered: str,
) -> list[dict[str, Any]]:
    """Select only checks explicitly related to the requested service."""
    checks = industry_cfg.get("evidence_checks", [])
    matched = []

    for check in checks:
        keywords = check.get("service_keywords", [])
        if any(
            _contains_whole_term(service_offered, str(keyword))
            for keyword in keywords
        ):
            matched.append(check)

    return matched


def _score_evidence_of_need(
    lead: dict[str, Any],
    industry_cfg: dict[str, Any],
    service_offered: str,
    skip_live_website_checks: bool,
) -> dict[str, Any]:
    max_pts = 40
    website = lead.get("website", MISSING)
    data_mode = lead.get("data_mode", "SIMULATED")

    if data_mode == "SIMULATED":
        raw_tags = lead.get("raw_tags") or {}
        signal = raw_tags.get("observed_need_signal", MISSING)
        signal_src = raw_tags.get("observed_need_source", MISSING)

        if not signal or signal == MISSING:
            return {
                "criterion": "evidence_of_need",
                "label": "Evidence of Need",
                "points_awarded": 0,
                "max_points": max_pts,
                "verification_status": "unverified",
                "reason": (
                    "Unverified: no observed need signal listed in this "
                    "sample record. Missing fields are never counted as evidence."
                ),
                "evidence_refs": [],
            }

        sig_lower = signal.lower()

        if any(
            w in sig_lower
            for w in (
                "no online booking",
                "no cart",
                "no demo",
                "pdf price list",
                "phone-only",
                "without cart",
            )
        ):
            pts = 35
        elif any(
            w in sig_lower
            for w in (
                "whatsapp",
                "viewport",
                "https",
                "json-ld",
                "structured data",
                "static contact",
            )
        ):
            pts = 28
        else:
            pts = 20

        return {
            "criterion": "evidence_of_need",
            "label": "Evidence of Need",
            "points_awarded": min(pts, max_pts),
            "max_points": max_pts,
            "verification_status": "simulated",
            "reason": f"Simulated observation: {signal}",
            "evidence_refs": [
                {
                    "label": "Simulated Homepage Snapshot",
                    "url": signal_src if signal_src != MISSING else website,
                    "field": "website",
                    "verification_status": "simulated",
                }
            ],
        }

    norm_url = _normalize_url(website)

    if not norm_url:
        return {
            "criterion": "evidence_of_need",
            "label": "Evidence of Need",
            "points_awarded": 0,
            "max_points": max_pts,
            "verification_status": "unverified",
            "reason": (
                "Unverified: no public website listed to inspect. "
                "Missing OSM tags are never evidence of need."
            ),
            "evidence_refs": [],
        }

    if skip_live_website_checks:
        return {
            "criterion": "evidence_of_need",
            "label": "Evidence of Need",
            "points_awarded": 0,
            "max_points": max_pts,
            "verification_status": "unverified",
            "reason": "Unverified: live homepage check skipped in this run.",
            "evidence_refs": [
                {
                    "label": "Listed website (unchecked)",
                    "url": norm_url,
                    "field": "website",
                    "verification_status": "unverified",
                }
            ],
        }

    checks = _select_checks_for_service(industry_cfg, service_offered)

    if not checks:
        return {
            "criterion": "evidence_of_need",
            "label": "Evidence of Need",
            "points_awarded": 0,
            "max_points": max_pts,
            "verification_status": "unverified",
            "reason": "No check available for this service",
            "evidence_refs": [],
        }

    settings = get_settings()

    html, err = _fetch_homepage_cached(
        norm_url,
        settings.app_user_agent,
        settings.website_check_timeout_seconds,
        settings.http_cache_ttl_seconds,
    )

    if html is None:
        return {
            "criterion": "evidence_of_need",
            "label": "Evidence of Need",
            "points_awarded": 0,
            "max_points": max_pts,
            "verification_status": "unverified",
            "reason": (
                f"Unverified: could not inspect homepage ({err}). "
                "Awarded 0 points."
            ),
            "evidence_refs": [
                {
                    "label": f"Website check failed ({err})",
                    "url": norm_url,
                    "field": "website",
                    "verification_status": "unverified",
                }
            ],
        }

    html_lower = html.lower()
    total_pts = 0
    findings: list[str] = []

    for check in checks:
        check_type = check.get("check_type")
        markers = [
            marker.lower()
            for marker in check.get("markers", [])
        ]
        points = int(check.get("points", 0))

        if check_type == "url_scheme_http":
            if norm_url.lower().startswith("http://"):
                total_pts += points
                findings.append(
                    f"{check['label']}: observed HTTP (not HTTPS) (+{points})"
                )

        elif check_type == "homepage_absence_of_marker":
            if not any(marker in html_lower for marker in markers):
                total_pts += points
                findings.append(
                    f"{check['label']}: marker not observed on the "
                    f"fetched homepage (+{points}); this does not prove "
                    "the feature is absent elsewhere"
                )
            else:
                findings.append(
                    f"{check['label']}: marker observed on homepage (+0)"
                )

    awarded = min(total_pts, max_pts)

    return {
        "criterion": "evidence_of_need",
        "label": "Evidence of Need",
        "points_awarded": awarded,
        "max_points": max_pts,
        "verification_status": "verified",
        "reason": (
            "; ".join(findings)
            if findings
            else "Homepage inspected; no configured checks produced findings."
        ),
        "evidence_refs": [
            {
                "label": "Homepage check (robots.txt respected)",
                "url": norm_url,
                "field": "website",
                "verification_status": "verified",
            }
        ],
    }


def _score_profile_fit(
    lead: dict[str, Any],
    ideal_customer: str,
) -> dict[str, Any]:
    max_pts = 30
    observed = lead.get("observed_size", "Unverified")
    raw_tags = lead.get("raw_tags") or {}
    data_mode = lead.get("data_mode", "SIMULATED")
    icp_lower = (ideal_customer or "").lower()
    v_status = "simulated" if data_mode == "SIMULATED" else "verified"

    pts = 0
    reasons: list[str] = []
    refs: list[dict[str, Any]] = []
    src_url = lead.get("source_url", MISSING)

    observed_types = [
        str(raw_tags.get(key)).strip().lower()
        for key in ("amenity", "shop", "office", "healthcare")
        if raw_tags.get(key)
    ]

    type_aliases: dict[str, tuple[str, ...]] = {
        "clinic": ("clinic", "clinics", "polyclinic", "medical"),
        "hospital": ("hospital", "hospitals", "multi-specialty"),
        "dentist": ("dentist", "dental"),
        "doctors": ("doctor", "doctors", "clinic", "practice"),
        "supermarket": (
            "supermarket", "store", "stores",
            "grocery", "groceries", "mart",
        ),
        "clothes": (
            "clothes", "apparel", "boutique",
            "store", "stores", "fashion",
        ),
        "electronics": ("electronics", "store", "stores", "shop"),
        "department_store": (
            "department", "multi-category", "store", "stores",
        ),
        "furniture": ("furniture", "home", "store", "stores"),
        "it": ("it", "software", "tech", "b2b", "digital", "agency", "firms", "companies"),
        "company": ("company", "firm", "firms", "b2b", "software", "it", "office"),
        "telecommunication": ("telecom", "it", "tech", "b2b", "firms"),
    }

    matched_type: Optional[str] = None

    for observed_type in observed_types:
        aliases = type_aliases.get(observed_type, (observed_type,))

        if any(
            _contains_whole_term(icp_lower, alias)
            for alias in aliases
        ):
            matched_type = observed_type
            break

    if matched_type:
        pts += 15
        reasons.append(
            f"Observed category tag '{matched_type}' matches "
            "ideal customer description (+15)"
        )
        refs.append(
            {
                "label": f"Observed type tag ({matched_type})",
                "url": src_url,
                "field": "raw_tags",
                "verification_status": v_status,
            }
        )

    elif observed_types:
        reasons.append(
            f"Observed category tag '{observed_types[0]}' does not match "
            "the ideal customer description (0 pts)"
        )
        refs.append(
            {
                "label": f"Observed type tag ({observed_types[0]})",
                "url": src_url,
                "field": "raw_tags",
                "verification_status": v_status,
            }
        )

    has_website = lead.get("website", MISSING) != MISSING

    if any(
        _contains_whole_term(icp_lower, keyword)
        for keyword in ("website", "web presence", "online")
    ):
        if has_website:
            pts += 10
            reasons.append(
                "Public website listed, matching ideal customer criteria (+10)"
            )
            refs.append(
                {
                    "label": "Public website field",
                    "url": lead["website"],
                    "field": "website",
                    "verification_status": v_status,
                }
            )
        else:
            reasons.append("Website is not listed (0 pts)")

    if not observed or observed in ("Unverified", MISSING):
        reasons.append(
            "Size / doctor count: Unverified (not listed; 0 pts)"
        )
    else:
        obs_match = re.search(r"(\d+)", observed)
        icp_match = re.search(r"(\d+)\s*\+?", ideal_customer)

        if obs_match and icp_match:
            obs_num = int(obs_match.group(1))
            req_num = int(icp_match.group(1))

            if obs_num >= req_num:
                pts += 15
                reasons.append(
                    f"Observed size '{observed}' meets target "
                    f"threshold {req_num}+ (+15)"
                )
            else:
                pts += 5
                reasons.append(
                    f"Observed size '{observed}' below target "
                    f"threshold {req_num}+ (+5)"
                )
        else:
            pts += 10
            reasons.append(
                f"Observed size marker '{observed}' listed (+10)"
            )

        refs.append(
            {
                "label": "Observed size / profile field",
                "url": src_url,
                "field": "observed_size",
                "verification_status": v_status,
            }
        )

    final_pts = min(max_pts, pts)

    status = (
        "unverified"
        if (
            final_pts == 0
            and (not observed or observed in ("Unverified", MISSING))
        )
        else v_status
    )

    return {
        "criterion": "customer_profile_fit",
        "label": "Customer Profile Fit",
        "points_awarded": final_pts,
        "max_points": max_pts,
        "verification_status": status,
        "reason": (
            "; ".join(reasons)
            if reasons
            else "Unverified: no observable profile facts listed."
        ),
        "evidence_refs": refs,
    }


def _score_public_contact(lead: dict[str, Any]) -> dict[str, Any]:
    max_pts = 20
    has_email = lead.get("email", MISSING) != MISSING
    has_phone = lead.get("phone", MISSING) != MISSING
    v_status = (
        "simulated"
        if lead.get("data_mode") == "SIMULATED"
        else "verified"
    )

    pts = (12 if has_email else 0) + (8 if has_phone else 0)
    refs: list[dict[str, Any]] = []
    notes: list[str] = []

    if has_email:
        notes.append(f"Public email listed ({lead['email']})")
        refs.append(
            {
                "label": "Public email field",
                "url": lead.get("source_url", MISSING),
                "field": "email",
                "verification_status": v_status,
            }
        )
    else:
        notes.append("Email is not listed")

    if has_phone:
        notes.append(f"Public phone listed ({lead['phone']})")
        refs.append(
            {
                "label": "Public phone field",
                "url": lead.get("source_url", MISSING),
                "field": "phone",
                "verification_status": v_status,
            }
        )
    else:
        notes.append("Phone is not listed")

    return {
        "criterion": "public_contact",
        "label": "Public Contact",
        "points_awarded": pts,
        "max_points": max_pts,
        "verification_status": (
            v_status if (has_email or has_phone) else "unverified"
        ),
        "reason": ". ".join(notes) + ".",
        "evidence_refs": refs,
    }


def _score_completeness(lead: dict[str, Any]) -> dict[str, Any]:
    max_pts = 10

    core_checks = {
        "name": lead.get("name", MISSING) != MISSING,
        "address": lead.get("address", MISSING) != MISSING,
        "website": lead.get("website", MISSING) != MISSING,
        "contact": (
            lead.get("email", MISSING) != MISSING
            or lead.get("phone", MISSING) != MISSING
        ),
    }

    present = [
        key
        for key, ok in core_checks.items()
        if ok
    ]

    pts = round((len(present) / 4) * max_pts)
    v_status = (
        "simulated"
        if lead.get("data_mode") == "SIMULATED"
        else "verified"
    )

    return {
        "criterion": "record_completeness",
        "label": "Record Completeness",
        "points_awarded": pts,
        "max_points": max_pts,
        "verification_status": v_status,
        "reason": (
            f"{len(present)} of 4 core listing fields present "
            f"({', '.join(present) if present else 'none'})."
        ),
        "evidence_refs": [],
    }


def score_single_lead(
    lead: dict[str, Any],
    industry_cfg: dict[str, Any],
    service_offered: str,
    ideal_customer: str,
    skip_live_website_checks: bool = False,
) -> dict[str, Any]:
    """Pure deterministic scoring function."""
    thresholds = load_industries_config().get(
        "tier_thresholds",
        {"high_min": 70, "medium_min": 40},
    )

    receipt = [
        _score_evidence_of_need(
            lead,
            industry_cfg,
            service_offered,
            skip_live_website_checks,
        ),
        _score_profile_fit(lead, ideal_customer),
        _score_public_contact(lead),
        _score_completeness(lead),
    ]

    total = min(
        100,
        sum(item["points_awarded"] for item in receipt),
    )

    if total >= thresholds["high_min"]:
        tier = "High"
    elif total >= thresholds["medium_min"]:
        tier = "Medium"
    else:
        tier = "Low"

    scored = dict(lead)
    scored["score_receipt"] = receipt
    scored["score_total"] = total
    scored["score_tier"] = tier

    return scored


def run_scoring(state: dict[str, Any]) -> dict[str, Any]:
    search_id = state["search_id"]
    industry_cfg = (
        get_industry_by_id(state["industry"])
        or {"evidence_checks": []}
    )
    service_offered = state["service_offered"]
    ideal_customer = state["ideal_customer"]
    skip_web = bool(state.get("skip_live_website_checks", False))
    extracted = state.get("extracted_leads", [])

    def emit(
        status: str,
        message: str,
        payload: Optional[dict[str, Any]] = None,
    ) -> None:
        event = {
            "search_id": search_id,
            "agent_name": "scoring",
            "status": status,
            "message": message,
            "payload": payload or {},
        }

        state.setdefault("agent_events", []).append(event)
        callback = state.get("event_callback")

        if callback:
            callback(event)

    emit(
        "running",
        f"Scoring {len(extracted)} leads with deterministic rubric (40/30/20/10)...",
    )

    web_checks_attempted = 0
    web_checks_succeeded = 0
    scored_leads: list[dict[str, Any]] = []

    for lead in extracted:
        skip_this = skip_web

        if lead.get("data_mode") == "LIVE" and not skip_web:
            if lead.get("website", MISSING) != MISSING:
                if web_checks_attempted >= 10:
                    skip_this = True
                else:
                    web_checks_attempted += 1

        scored = score_single_lead(
            lead,
            industry_cfg,
            service_offered,
            ideal_customer,
            skip_this,
        )

        evidence_item = next(
            (
                item
                for item in scored["score_receipt"]
                if item["criterion"] == "evidence_of_need"
            ),
            None,
        )

        if (
            lead.get("data_mode") == "LIVE"
            and evidence_item
            and evidence_item["verification_status"] == "verified"
        ):
            web_checks_succeeded += 1

        scored_leads.append(scored)

    scored_leads.sort(
        key=lambda item: (
            -item["score_total"],
            item["name"],
        )
    )

    high = sum(
        1 for item in scored_leads
        if item["score_tier"] == "High"
    )
    medium = sum(
        1 for item in scored_leads
        if item["score_tier"] == "Medium"
    )
    low = sum(
        1 for item in scored_leads
        if item["score_tier"] == "Low"
    )

    state["scored_leads"] = scored_leads

    emit(
        "completed",
        (
            f"Scored {len(scored_leads)} leads deterministically: "
            f"{high} High, {medium} Medium, {low} Low "
            f"(homepage checks: {web_checks_succeeded}/"
            f"{web_checks_attempted} succeeded)."
        ),
        {
            "high": high,
            "medium": medium,
            "low": low,
            "live_website_checks_attempted": web_checks_attempted,
            "live_website_checks_succeeded": web_checks_succeeded,
        },
    )

    return state
