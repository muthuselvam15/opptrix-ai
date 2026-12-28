import hashlib
import json
import logging
import re
import uuid
from typing import Any, Optional

from app.config.settings import get_settings
from app.db.repository import get_llm_cache, set_llm_cache, upsert_draft

logger = logging.getLogger("opptrix.outreach")


def run_outreach_ready(state: dict[str, Any]) -> dict[str, Any]:
    """LangGraph node: does NOT call Gemini automatically. Drafts generate only when user clicks."""
    search_id = state["search_id"]
    ev = {
        "search_id": search_id,
        "agent_name": "outreach",
        "status": "completed",
        "message": "Outreach agent ready. Drafts generate on demand when user clicks (no auto-send).",
        "payload": {"mode": "on_demand"},
    }
    state.setdefault("agent_events", []).append(ev)
    cb = state.get("event_callback")
    if cb:
        cb(ev)
    return state


def _extract_json(text: str) -> dict[str, str]:
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)\s*```", cleaned, flags=re.DOTALL | re.IGNORECASE)
    if fence:
        cleaned = fence.group(1).strip()
    data = json.loads(cleaned)
    return {"subject": str(data["subject"]).strip(), "body": str(data["body"]).strip()}


def _template_draft(lead: dict[str, Any], service_offered: str, language: str, error_note: str) -> dict[str, str]:
    name = lead.get("name", "your team")
    opps = lead.get("opportunities") or []
    evidence_line = opps[0]["evidence_quote"] if opps else ""

    if language == "ta":
        obs_line = (
            f"உங்கள் பதிவின் அடிப்படையில்: {evidence_line}\n"
            if evidence_line
            else "உங்கள் நிறுவனத்தின் பொதுப் பட்டியலைப் பார்த்தோம்.\n"
        )
        return {
            "subject": f"{name} — வணிக மேம்பாட்டு யோசனை",
            "body": (
                f"வணக்கம் {name} குழுவினருக்கு,\n\n"
                f"[மாதிரி வரைவு — Template Fallback: {error_note}]\n"
                f"{obs_line}"
                f"நாங்கள் '{service_offered}' சேவையை வழங்குகிறோம். இது உங்கள் வாடிக்கையாளர் அனுபவத்தை எளிதாக்க உதவும்.\n\n"
                "இதைப் பற்றி 10 நிமிடம் பேசலாமா?\n\n"
                "நன்றி,\nOPPTRIX AI User"
            ),
        }

    obs_line = (
        f"Based on our cited note: {evidence_line}\n"
        if evidence_line
        else "I came across your public listing and wanted to introduce a relevant idea.\n"
    )
    return {
        "subject": f"Idea for {service_offered[:48]} at {name}",
        "body": (
            f"Hello {name} team,\n\n"
            f"[Template Draft — {error_note}]\n"
            f"{obs_line}\n"
            f"We help organizations implement {service_offered}. "
            "If this is relevant right now, would you be open to a brief 10-minute walkthrough?\n\n"
            "Best regards,\nOPPTRIX AI User"
        ),
    }


def generate_draft_for_lead(
    lead: dict[str, Any],
    service_offered: str,
    language: str = "en",
    tone: str = "consultative",
) -> tuple[dict[str, Any], Optional[str]]:
    """
    On-demand outreach draft generator (called only when user clicks).
    Returns (saved_draft_dict, fallback_error_or_None). Never sends email.
    """
    settings = get_settings()
    lang_label = "Tamil (natural, polite business Tamil)" if language == "ta" else "English"
    opps = lead.get("opportunities") or []
    evidence = opps[0]["evidence_quote"] if opps else "No verified need signal available — keep pitch gentle and exploratory."

    prompt = (
        f"Write a short, respectful B2B outreach email draft in {lang_label} with a {tone} tone.\n"
        f"Recipient business: {lead['name']} ({lead['location']})\n"
        f"Service offered: {service_offered}\n"
        f"Cited evidence: {evidence}\n"
        f"Fields NOT listed (do NOT invent or mention as flaws): {', '.join(lead.get('missing_fields', [])) or 'none'}\n\n"
        "Return ONLY valid JSON: {\"subject\": \"...\", \"body\": \"...\"}. "
        "Keep body under 140 words. Do not invent phone numbers, names, or statistics."
    )

    cache_key = f"draft:{settings.gemini_model}:{language}:{tone}:{hashlib.sha256(prompt.encode('utf-8')).hexdigest()}"
    draft_id = f"draft-{lead['id']}-{language}"

    if not settings.gemini_api_key.strip():
        err = "GEMINI_API_KEY is not configured in backend/.env"
        logger.warning("Outreach draft fallback to template (lead=%s, lang=%s): %s", lead["id"], language, err)
        tpl = _template_draft(lead, service_offered, language, err)
        saved = upsert_draft(draft_id, lead["id"], language, "template", tpl["subject"], tpl["body"], is_edited=False)
        return saved, err

    hit = get_llm_cache(cache_key)
    if hit:
        try:
            parsed = _extract_json(hit["response_text"])
            saved = upsert_draft(draft_id, lead["id"], language, "gemini", parsed["subject"], parsed["body"], is_edited=False)
            return saved, None
        except Exception as exc:
            logger.warning("Cached outreach draft JSON parse failed: %s", exc)

    try:
        from google import genai

        client = genai.Client(api_key=settings.gemini_api_key.strip())
        response = client.models.generate_content(
            model=settings.gemini_model,
            contents=prompt,
        )
        raw_text = response.text or ""
        parsed = _extract_json(raw_text)
        set_llm_cache(cache_key, settings.gemini_model, f"outreach_{language}", raw_text)
        saved = upsert_draft(draft_id, lead["id"], language, "gemini", parsed["subject"], parsed["body"], is_edited=False)
        return saved, None
    except Exception as exc:
        err = f"{type(exc).__name__}: {exc}"
        logger.error("Gemini outreach draft failed (model=%s, lang=%s): %s", settings.gemini_model, language, err)
        tpl = _template_draft(lead, service_offered, language, err)
        saved = upsert_draft(draft_id, lead["id"], language, "template", tpl["subject"], tpl["body"], is_edited=False)
        return saved, err
