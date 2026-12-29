import hashlib
import json
import logging
import re
import time
from typing import Any, Optional

from pydantic import ValidationError

from app.config.settings import get_settings
from app.gemini_client import create_gemini_client
from app.db.repository import get_llm_cache, set_llm_cache
from app.schemas.models import OpportunityItem

logger = logging.getLogger("opptrix.analysis")


def _receipt_source_and_status(lead: dict[str, Any]) -> tuple[str, str]:
    """Derive authoritative source_url and verification_status from score_receipt, never from Gemini."""
    evidence_item = next(
        (r for r in lead.get("score_receipt", []) if isinstance(r, dict) and r.get("criterion") == "evidence_of_need"),
        None,
    )
    if evidence_item:
        refs = evidence_item.get("evidence_refs") or []
        src_url = (
            refs[0].get("url")
            if refs and isinstance(refs[0], dict) and refs[0].get("url")
            else lead.get("source_url", "Not available")
        )
        v_status = evidence_item.get("verification_status") or "unverified"
        return str(src_url), str(v_status)
    return str(lead.get("source_url", "Not available")), "unverified"


def _validate_opportunities(raw_opps: Any, lead: dict[str, Any]) -> list[dict[str, Any]]:
    if not isinstance(raw_opps, list):
        return []
    src_url, v_status = _receipt_source_and_status(lead)
    valid: list[dict[str, Any]] = []
    for entry in raw_opps:
        if not isinstance(entry, dict):
            logger.warning("Dropping non-dict Gemini opportunity for lead=%s", lead.get("id"))
            continue
        candidate = {
            "title": entry.get("title"),
            "detail": entry.get("detail"),
            "evidence_quote": entry.get("evidence_quote"),
            "source_url": src_url,
            "verification_status": v_status,
        }
        try:
            valid.append(OpportunityItem(**candidate).model_dump())
        except ValidationError as exc:
            logger.warning("Dropping invalid Gemini opportunity for lead=%s: %s", lead.get("id"), exc)
    return valid


def _extract_json_block(text: str) -> Any:
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)\s*```", cleaned, flags=re.DOTALL | re.IGNORECASE)
    if fence:
        cleaned = fence.group(1).strip()
    return json.loads(cleaned)


def _template_analysis_for_lead(lead: dict[str, Any], service_offered: str, error_note: str) -> dict[str, Any]:
    missing = lead.get("missing_fields", [])
    missing_text = f" Fields not listed: {', '.join(missing)}." if missing else ""
    evidence_item = next(
        (r for r in lead.get("score_receipt", []) if r["criterion"] == "evidence_of_need"),
        None,
    )
    opportunities: list[dict[str, Any]] = []
    if evidence_item and evidence_item["points_awarded"] > 0:
        src_url = evidence_item["evidence_refs"][0]["url"] if evidence_item.get("evidence_refs") else lead.get("source_url", "Not available")
        opportunities.append(
            {
                "title": f"Potential fit for {service_offered[:60]}",
                "detail": "Based strictly on the cited observation below; verify directly during outreach.",
                "evidence_quote": evidence_item["reason"],
                "source_url": src_url,
                "verification_status": evidence_item["verification_status"],
            }
        )
    summary = (
        f"[Template Analysis — {error_note}] "
        f"{lead['name']} scored {lead['score_total']}/100 ({lead['score_tier']})."
        f"{missing_text}"
    )
    return {
        "analysis_source": "template",
        "analysis_summary": summary,
        "opportunities": opportunities,
    }


def _call_gemini_batch(leads: list[dict[str, Any]], service_offered: str, ideal_customer: str) -> tuple[Optional[list[dict[str, Any]]], bool, Optional[str]]:
    """
    Single batched Gemini call for top 5 leads. Cached in SQLite llm_cache.
    Returns (results_list | None, cache_hit, error_message | None).
    """
    settings = get_settings()
    if not settings.gemini_api_key.strip():
        err = "GEMINI_API_KEY is not configured in backend/.env"
        logger.warning("Analysis fallback to template: %s", err)
        return None, False, err

    compact_leads = [
        {
            "id": l["id"],
            "name": l["name"],
            "data_mode": l["data_mode"],
            "location": l["location"],
            "website": l["website"],
            "phone": l["phone"],
            "email": l["email"],
            "observed_size": l["observed_size"],
            "missing_fields": l.get("missing_fields", []),
            "score_total": l["score_total"],
            "score_receipt": l.get("score_receipt", []),
        }
        for l in leads
    ]

    prompt = (
        "You are an evidence-strict B2B research analyst.\n"
        f"Service offered: {service_offered}\n"
        f"Ideal customer: {ideal_customer}\n\n"
        "Rules:\n"
        "1. Return ONLY a JSON array with one object per lead below.\n"
        "2. Each object MUST have: id, analysis_summary, opportunities (list of {title, detail, evidence_quote, source_url, verification_status}).\n"
        "3. A missing field (e.g. 'Not available' or listed in missing_fields) MUST be described as 'not listed', NEVER as proof of a problem.\n"
        "4. Only include an opportunity if supported by an actual cited quote from score_receipt.\n"
        "5. If evidence_of_need points_awarded is 0 / unverified, return an empty opportunities array and say 'Unverified'.\n\n"
        f"Leads:\n{json.dumps(compact_leads, ensure_ascii=False)}"
    )

    cache_key = f"analysis:{settings.gemini_model}:{hashlib.sha256(prompt.encode('utf-8')).hexdigest()}"
    hit = get_llm_cache(cache_key)
    if hit:
        try:
            return _extract_json_block(hit["response_text"]), True, None
        except Exception as exc:
            logger.warning("Cached Gemini analysis failed JSON parse: %s", exc)

    client = create_gemini_client(settings.gemini_api_key.strip())
    retryable_statuses = {429, 500, 502, 503, 504}
    last_error: Optional[Exception] = None

    for attempt in range(3):
        try:
            response = client.models.generate_content(
                model=settings.gemini_model,
                contents=prompt,
            )
            raw_text = response.text or ""
            parsed = _extract_json_block(raw_text)
            if not isinstance(parsed, list):
                raise ValueError("Gemini did not return a JSON array.")
            set_llm_cache(cache_key, settings.gemini_model, "batched_analysis", raw_text)
            if attempt:
                logger.info("Gemini analysis succeeded after %d retry attempt(s).", attempt)
            return parsed, False, None
        except Exception as exc:
            last_error = exc
            status_code = (
                getattr(exc, "status_code", None)
                or getattr(exc, "code", None)
                or getattr(getattr(exc, "response", None), "status_code", None)
            )
            if status_code not in retryable_statuses or attempt == 2:
                break

            delay_seconds = 2 ** attempt
            logger.warning(
                "Gemini analysis transient HTTP %s; retrying attempt %d/2 in %d second(s).",
                status_code,
                attempt + 1,
                delay_seconds,
            )
            time.sleep(delay_seconds)

    err = f"{type(last_error).__name__}: {last_error}" if last_error else "Gemini request failed."
    logger.error("Gemini batched analysis failed (model=%s): %s", settings.gemini_model, err)
    return None, False, err


def run_analysis(state: dict[str, Any]) -> dict[str, Any]:
    search_id = state["search_id"]
    scored = list(state.get("scored_leads", []))
    top_n = scored[:5]
    rest = scored[5:]

    def emit(status: str, message: str, payload: Optional[dict[str, Any]] = None) -> None:
        ev = {
            "search_id": search_id,
            "agent_name": "analysis",
            "status": status,
            "message": message,
            "payload": payload or {},
        }
        state.setdefault("agent_events", []).append(ev)
        cb = state.get("event_callback")
        if cb:
            cb(ev)

    if not top_n:
        state["analyzed_leads"] = []
        emit("completed", "No leads to analyze.", {"analyzed": 0})
        return state

    emit("running", f"Running batched evidence analysis on top {len(top_n)} leads (single Gemini call)...")

    gemini_results, cache_hit, err = _call_gemini_batch(
        top_n,
        state["service_offered"],
        state["ideal_customer"],
    )

    analyzed_top: list[dict[str, Any]] = []
    if gemini_results is not None:
        by_id = {str(item.get("id")): item for item in gemini_results if isinstance(item, dict)}
        for lead in top_n:
            item = by_id.get(lead["id"])
            updated = dict(lead)
            if item:
                updated["analysis_source"] = "gemini"
                updated["analysis_summary"] = str(item.get("analysis_summary") or "Not available")
                updated["opportunities"] = _validate_opportunities(item.get("opportunities"), lead)
            else:
                updated.update(_template_analysis_for_lead(lead, state["service_offered"], "lead omitted from Gemini batch"))
            analyzed_top.append(updated)
        emit(
            "completed",
            f"Analyzed top {len(top_n)} leads via Gemini ({'cache hit' if cache_hit else 'live call'}).",
            {"analyzed": len(top_n), "source": "gemini", "cached": cache_hit},
        )
    else:
        err_note = err or "Gemini unavailable"
        for lead in top_n:
            updated = dict(lead)
            updated.update(_template_analysis_for_lead(lead, state["service_offered"], err_note))
            analyzed_top.append(updated)
        state.setdefault("errors", []).append(f"Analysis template fallback used: {err_note}")
        emit(
            "fallback",
            f"Template fallback used for top {len(top_n)} leads. Error: {err_note}",
            {"analyzed": len(top_n), "source": "template", "error": err_note},
        )

    for lead in rest:
        updated = dict(lead)
        updated["analysis_source"] = "not_run"
        updated["analysis_summary"] = "Not analyzed (outside top 5 batch)."
        updated["opportunities"] = []
        analyzed_top.append(updated)

    state["analyzed_leads"] = analyzed_top
    return state
