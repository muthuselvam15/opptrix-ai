import csv
import hashlib
import json
import logging
from typing import Any, Optional

import httpx

from app.config.settings import get_industry_by_id, get_settings, load_industries_config
from app.db.repository import get_http_cache, set_http_cache

logger = logging.getLogger("opptrix.research")

OSM_FRESHNESS_NOTE = "Source: OpenStreetMap. Listing details may be outdated; verify directly before outreach."


def _is_smb_target(ideal_customer: str) -> bool:
    cfg = load_industries_config()
    keywords = cfg.get("smb_intent_keywords", ["small", "medium", "independent", "local", "smb", "sme"])
    icp_lower = (ideal_customer or "").lower()
    return any(kw.lower() in icp_lower for kw in keywords)


def _match_large_company_exclusion(name: str, tags: dict[str, Any]) -> Optional[str]:
    """Return human-readable exclusion reason if record looks like a large company/chain, else None."""
    if tags.get("brand:wikidata"):
        return f"OSM brand:wikidata tag ({tags['brand:wikidata']})"
    if tags.get("brand"):
        return f"OSM brand tag ({tags['brand']})"

    operator = str(tags.get("operator") or "").strip()
    op_lower = operator.lower()
    name_lower = name.lower()

    exclusions = load_industries_config().get("large_company_exclusions", [])
    import re
    for term in exclusions:
        t = term.strip().lower()
        if not t:
            continue
        pattern = rf"\b{re.escape(t)}\b"
        if re.search(pattern, name_lower) or (op_lower and re.search(pattern, op_lower)):
            return f"config large_company_exclusions match ('{term}')"

    # Operator tag mentioning corporate/chain markers
    if operator and any(m in op_lower for m in ("ltd", "limited", "pvt", "corp", "group", "hospital", "network", "chain")):
        if tags.get("operator:wikidata") or tags.get("operator:type") == "business":
            return f"OSM operator tag ({operator})"

    return None


def _cache_key(prefix: str, payload: str) -> str:
    return f"{prefix}:{hashlib.sha256(payload.encode('utf-8')).hexdigest()}"


def _cached_get_json(url: str, params: dict[str, Any], headers: dict[str, str], timeout: int, ttl: int) -> tuple[Any, bool]:
    key = _cache_key("get", f"{url}?{json.dumps(params, sort_keys=True)}")
    hit = get_http_cache(key)
    if hit:
        return json.loads(hit["body"]), True
    with httpx.Client(timeout=timeout, headers=headers, follow_redirects=True) as client:
        resp = client.get(url, params=params)
        resp.raise_for_status()
        text = resp.text
    set_http_cache(key, url, resp.status_code, text, ttl)
    return json.loads(text), False


def _cached_post_json(url: str, data: dict[str, Any], headers: dict[str, str], timeout: int, ttl: int) -> tuple[Any, bool]:
    key = _cache_key("post", f"{url}|{json.dumps(data, sort_keys=True)}")
    hit = get_http_cache(key)
    if hit:
        return json.loads(hit["body"]), True
    with httpx.Client(timeout=timeout, headers=headers, follow_redirects=True) as client:
        resp = client.post(url, data=data)
        resp.raise_for_status()
        text = resp.text
    set_http_cache(key, url, resp.status_code, text, ttl)
    return json.loads(text), False


def _query_overpass_with_failover(
    primary_url: str,
    fallback_urls: list[str],
    data: dict[str, Any],
    headers: dict[str, str],
    timeout: int,
    ttl: int,
) -> tuple[Any, bool, str]:
    """Query configured Overpass endpoints in order; return data, cache flag, and endpoint."""
    endpoints: list[str] = []
    for candidate in [primary_url, *fallback_urls]:
        endpoint = candidate.strip().rstrip("/")
        if endpoint.startswith("https://") and endpoint not in endpoints:
            endpoints.append(endpoint)

    failures: list[str] = []
    for endpoint in endpoints:
        try:
            result, cached = _cached_post_json(
                endpoint,
                data=data,
                headers=headers,
                timeout=timeout,
                ttl=ttl,
            )
            if endpoint != endpoints[0]:
                logger.warning(
                    "Overpass primary endpoint unavailable; fallback endpoint succeeded: %s",
                    endpoint,
                )
            return result, cached, endpoint
        except Exception as exc:
            failure = f"{endpoint}: {type(exc).__name__}: {exc}"
            failures.append(failure)
            logger.warning("Overpass endpoint failed; trying next configured endpoint. %s", failure)

    detail = "; ".join(failures) if failures else "No valid HTTPS Overpass endpoint is configured."
    raise RuntimeError(f"All configured Overpass endpoints failed. {detail}")


def _build_overpass_query(osm_tags: list[dict[str, str]], bbox: tuple[float, float, float, float], limit: int = 40) -> str:
    south, west, north, east = bbox
    selectors = []
    for tag in osm_tags:
        k = tag["key"]
        v = tag["value"]
        selectors.append(f'  node["{k}"="{v}"]({south},{west},{north},{east});')
        selectors.append(f'  way["{k}"="{v}"]({south},{west},{north},{east});')
    body = "\n".join(selectors)
    return f"[out:json][timeout:12];\n(\n{body}\n);\nout tags center {limit};"


def _load_sample_records(industry: str, requested_location: str) -> tuple[list[dict[str, Any]], str, Optional[str]]:
    """Load sample CSV records for an industry. Never relabels sample records with requested_location."""
    settings = get_settings()
    csv_path = settings.resolved_sample_csv_path
    with csv_path.open("r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    ind_rows = [r for r in rows if r["industry"].strip().lower() == industry.strip().lower()]
    if not ind_rows:
        return [], "Unknown", f"No sample records found for industry '{industry}'."

    req_norm = requested_location.strip().lower()
    exact_city_rows = [r for r in ind_rows if r["city"].strip().lower() == req_norm]
    if exact_city_rows:
        city_name = exact_city_rows[0]["city"]
        return exact_city_rows, city_name, f"Showing fictional demo records from {city_name}."

    # Honest fallback: keep the sample city's REAL name, never relabel!
    sample_city = ind_rows[0]["city"]
    notice = (
        f"No sample data is available for {requested_location}. "
        f"Showing simulated demo records from {sample_city} (not relabeled)."
    )
    return ind_rows, sample_city, notice


def run_research(state: dict[str, Any]) -> dict[str, Any]:
    settings = get_settings()
    industry = state["industry"].strip().lower()
    requested_location = state["requested_location"].strip()
    ideal_customer = state.get("ideal_customer", "")
    filter_large = _is_smb_target(ideal_customer)
    force_demo = bool(state.get("force_demo", False))
    headers = {"User-Agent": settings.app_user_agent, "Accept": "application/json"}

    def emit(status: str, message: str, payload: Optional[dict[str, Any]] = None) -> None:
        ev = {
            "search_id": state["search_id"],
            "agent_name": "research",
            "status": status,
            "message": message,
            "payload": payload or {},
        }
        state.setdefault("agent_events", []).append(ev)
        cb = state.get("event_callback")
        if cb:
            cb(ev)

    emit("running", f"Starting research for '{industry}' in '{requested_location}'...")

    industry_cfg = get_industry_by_id(industry)
    if not industry_cfg:
        msg = f"Unknown industry '{industry}' (not in industries.json)."
        emit("error", msg)
        raise ValueError(msg)

    if force_demo:
        rows, actual_city, notice = _load_sample_records(industry, requested_location)
        resolution = "Demo dataset mode requested; no external Nominatim/Overpass call performed."
        state.update(
            {
                "data_mode": "SIMULATED",
                "actual_data_location": actual_city,
                "location_resolution": resolution,
                "source_attribution": "Simulated Demo Dataset (fictional .example records)",
                "fallback_reason": "force_demo",
                "fallback_notice": notice,
                "raw_records": rows,
            }
        )
        emit(
            "fallback",
            f"Demo mode active: loaded {len(rows)} fictional {industry} records from {actual_city}.",
            {"data_mode": "SIMULATED", "actual_data_location": actual_city, "count": len(rows), "excluded_count": 0},
        )
        return state

    # Live mode: Step 1 -> Geocode location string into bbox via Nominatim
    try:
        nom_data, nom_cached = _cached_get_json(
            settings.nominatim_url,
            params={"q": requested_location, "format": "json", "limit": 1},
            headers=headers,
            timeout=settings.http_timeout_seconds,
            ttl=settings.http_cache_ttl_seconds,
        )
        if not nom_data:
            raise RuntimeError(f"Nominatim could not resolve location '{requested_location}'.")

        top = nom_data[0]
        bb = top["boundingbox"]  # [south, north, west, east]
        south, north, west, east = float(bb[0]), float(bb[1]), float(bb[2]), float(bb[3])
        display_name = top.get("display_name", requested_location)
        lat_span = north - south
        lon_span = east - west
        if lat_span > 0.6 or lon_span > 0.6:
            c_lat = float(top["lat"])
            c_lon = float(top["lon"])
            south, north = c_lat - 0.15, c_lat + 0.15
            west, east = c_lon - 0.15, c_lon + 0.15
            clamp_note = " (clamped to ~33km box around city center)"
        else:
            clamp_note = ""

        location_resolution = (
            f"Nominatim geocoded '{requested_location}' -> '{display_name}' "
            f"[bbox: {south:.3f},{west:.3f},{north:.3f},{east:.3f}]{clamp_note}"
            f"{' (cached)' if nom_cached else ''}."
        )

        # Step 2 -> Query Overpass API inside bbox
        query = _build_overpass_query(industry_cfg["osm_tags"], (south, west, north, east), limit=40)
        ov_data, ov_cached, overpass_url_used = _query_overpass_with_failover(
            primary_url=settings.overpass_url,
            fallback_urls=getattr(settings, "overpass_fallback_url_list", []),
            data={"data": query},
            headers=headers,
            timeout=settings.http_timeout_seconds,
            ttl=settings.http_cache_ttl_seconds,
        )
        location_resolution += f" Overpass endpoint: {overpass_url_used}."
        elements = ov_data.get("elements", [])
        valid_elements: list[dict[str, Any]] = []
        excluded: list[dict[str, str]] = []
        seen_names: set[str] = set()
        for el in elements:
            tags = el.get("tags") or {}
            name = (tags.get("name") or "").strip()
            if not name:
                continue
            norm = name.lower()
            if norm in seen_names:
                continue
            seen_names.add(norm)

            if filter_large:
                reason = _match_large_company_exclusion(name, tags)
                if reason:
                    excluded.append({"name": name, "reason": reason})
                    continue

            valid_elements.append(
                {
                    "id": f"osm-{el.get('type', 'node')}-{el.get('id')}",
                    "osm_type": el.get("type", "node"),
                    "osm_id": el.get("id"),
                    "name": name,
                    "industry": industry,
                    "city": requested_location,
                    "tags": tags,
                    "source_name": "OpenStreetMap (Overpass API) — may be outdated",
                    "source_url": f"https://www.openstreetmap.org/{el.get('type', 'node')}/{el.get('id')}",
                    "data_freshness_note": OSM_FRESHNESS_NOTE,
                }
            )

        if len(valid_elements) >= settings.min_live_results:
            excl_note = ""
            if filter_large:
                excl_note = f" Excluded {len(excluded)} large company/chain record(s) for SMB target."
            state.update(
                {
                    "data_mode": "LIVE",
                    "actual_data_location": requested_location,
                    "location_resolution": location_resolution + (" Overpass cached." if ov_cached else "") + excl_note,
                    "source_attribution": "© OpenStreetMap contributors (ODbL) via Nominatim & Overpass API. Listing data may be outdated.",
                    "fallback_reason": None,
                    "fallback_notice": None,
                    "raw_records": valid_elements[:25],
                }
            )
            emit(
                "completed",
                f"Live search found {len(valid_elements)} valid OpenStreetMap records in {requested_location} "
                f"(kept {min(len(valid_elements), 25)}, excluded {len(excluded)} large/chain records). "
                "Note: OpenStreetMap data may be outdated.",
                {
                    "data_mode": "LIVE",
                    "valid_found": len(valid_elements),
                    "excluded_count": len(excluded),
                    "excluded_samples": excluded[:10],
                    "smb_filter_active": filter_large,
                    "cached_nominatim": nom_cached,
                    "cached_overpass": ov_cached,
                    "data_freshness_note": OSM_FRESHNESS_NOTE,
                },
            )
            return state

        reason = f"insufficient_live_results ({len(valid_elements)} < {settings.min_live_results} after excluding {len(excluded)} large/chain)"
        logger.warning("Overpass returned %d valid results for %s/%s; falling back to sample CSV.", len(valid_elements), industry, requested_location)
    except Exception as exc:
        reason = f"live_api_error: {type(exc).__name__}: {exc}"
        location_resolution = f"Tried Nominatim/Overpass for '{requested_location}', failed: {type(exc).__name__}: {exc}"
        logger.warning("Live OSM research failed for %s/%s: %s", industry, requested_location, exc)

    # Fallback to sample_businesses.csv (honest city naming!)
    rows, actual_city, notice = _load_sample_records(industry, requested_location)
    state.update(
        {
            "data_mode": "SIMULATED",
            "actual_data_location": actual_city,
            "location_resolution": location_resolution,
            "source_attribution": "Simulated Demo Dataset (fictional .example records)",
            "fallback_reason": reason,
            "fallback_notice": notice,
            "raw_records": rows,
        }
    )
    emit(
        "fallback",
        f"Fallback active ({reason}). Loaded {len(rows)} simulated records from {actual_city}.",
        {"data_mode": "SIMULATED", "actual_data_location": actual_city, "reason": reason, "count": len(rows)},
    )
    return state
