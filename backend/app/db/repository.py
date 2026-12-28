import json
import time
from datetime import datetime, timezone
from typing import Any, Optional

from app.db.database import get_connection


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# Searches
# ---------------------------------------------------------------------------

def create_search(
    search_id: str,
    industry: str,
    requested_location: str,
    actual_data_location: str,
    location_resolution: str,
    service_offered: str,
    ideal_customer: str,
    data_mode: str,
    source_attribution: str,
    status: str = "RUNNING",
    fallback_reason: Optional[str] = None,
    fallback_notice: Optional[str] = None,
) -> dict[str, Any]:
    now = utc_now_iso()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO searches (
                id, industry, requested_location, actual_data_location,
                location_resolution, service_offered, ideal_customer,
                data_mode, source_attribution, fallback_reason, fallback_notice,
                total_leads, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
            """,
            (
                search_id,
                industry,
                requested_location,
                actual_data_location,
                location_resolution,
                service_offered,
                ideal_customer,
                data_mode,
                source_attribution,
                fallback_reason,
                fallback_notice,
                status,
                now,
            ),
        )
    return get_search(search_id)  # type: ignore[return-value]


def update_search(search_id: str, **fields: Any) -> None:
    if not fields:
        return
    allowed = {
        "actual_data_location",
        "location_resolution",
        "data_mode",
        "source_attribution",
        "fallback_reason",
        "fallback_notice",
        "total_leads",
        "status",
    }
    updates = {k: v for k, v in fields.items() if k in allowed}
    if not updates:
        return
    set_clause = ", ".join(f"{k} = ?" for k in updates)
    params = list(updates.values()) + [search_id]
    with get_connection() as conn:
        conn.execute(f"UPDATE searches SET {set_clause} WHERE id = ?", params)


def get_search(search_id: str) -> Optional[dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM searches WHERE id = ?", (search_id,)).fetchone()
    return dict(row) if row else None


def list_searches(limit: int = 50) -> list[dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM searches ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def delete_search(search_id: str) -> bool:
    with get_connection() as conn:
        cur = conn.execute("DELETE FROM searches WHERE id = ?", (search_id,))
    return cur.rowcount > 0


# ---------------------------------------------------------------------------
# Leads
# ---------------------------------------------------------------------------

def _row_to_lead(row: Any, include_details: bool = False) -> dict[str, Any]:
    d = dict(row)
    base = {
        "id": d["id"],
        "search_id": d["search_id"],
        "name": d["name"],
        "industry": d["industry"],
        "location": d["location"],
        "address": d["address"],
        "website": d["website"],
        "phone": d["phone"],
        "email": d["email"],
        "source_name": d["source_name"],
        "source_url": d["source_url"],
        "data_mode": d["data_mode"],
        "observed_size": d["observed_size"],
        "score_total": d["score_total"],
        "score_tier": d["score_tier"],
        "analysis_source": d["analysis_source"],
        "pipeline_stage": d["pipeline_stage"],
        "created_at": d["created_at"],
    }
    if include_details:
        from pydantic import ValidationError
        from app.schemas.models import OpportunityItem

        try:
            raw_opps = json.loads(d["opportunities_json"] or "[]")
        except Exception:
            raw_opps = []
        safe_opps: list[dict[str, Any]] = []
        if isinstance(raw_opps, list):
            for entry in raw_opps:
                if not isinstance(entry, dict):
                    continue
                try:
                    safe_opps.append(OpportunityItem(**entry).model_dump())
                except ValidationError:
                    continue

        base.update(
            {
                "score_receipt": json.loads(d["score_receipt_json"] or "[]"),
                "analysis_summary": d["analysis_summary"],
                "opportunities": safe_opps,
                "missing_fields": json.loads(d["missing_fields_json"] or "[]"),
                "raw_tags": json.loads(d["raw_tags_json"] or "{}"),
            }
        )
    return base


def upsert_lead(lead: dict[str, Any]) -> None:
    now = lead.get("created_at") or utc_now_iso()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO leads (
                id, search_id, name, industry, location, address, website,
                phone, email, source_name, source_url, data_mode, observed_size,
                raw_tags_json, score_total, score_tier, score_receipt_json,
                analysis_source, analysis_summary, opportunities_json,
                missing_fields_json, pipeline_stage, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                score_total = excluded.score_total,
                score_tier = excluded.score_tier,
                score_receipt_json = excluded.score_receipt_json,
                analysis_source = excluded.analysis_source,
                analysis_summary = excluded.analysis_summary,
                opportunities_json = excluded.opportunities_json,
                missing_fields_json = excluded.missing_fields_json
            """,
            (
                lead["id"],
                lead["search_id"],
                lead["name"],
                lead["industry"],
                lead["location"],
                lead.get("address", "Not available"),
                lead.get("website", "Not available"),
                lead.get("phone", "Not available"),
                lead.get("email", "Not available"),
                lead["source_name"],
                lead.get("source_url", "Not available"),
                lead["data_mode"],
                lead.get("observed_size", "Unverified"),
                json.dumps(lead.get("raw_tags", {})),
                int(lead.get("score_total", 0)),
                lead.get("score_tier", "Low"),
                json.dumps(lead.get("score_receipt", [])),
                lead.get("analysis_source", "not_run"),
                lead.get("analysis_summary", "Not available"),
                json.dumps(lead.get("opportunities", [])),
                json.dumps(lead.get("missing_fields", [])),
                lead.get("pipeline_stage", "New"),
                now,
            ),
        )


def list_leads(
    search_id: Optional[str] = None,
    industry: Optional[str] = None,
    tier: Optional[str] = None,
    data_mode: Optional[str] = None,
    stage: Optional[str] = None,
    q: Optional[str] = None,
    sort: str = "score_desc",
    include_details: bool = False,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if search_id:
        clauses.append("search_id = ?")
        params.append(search_id)
    if industry:
        clauses.append("LOWER(industry) = LOWER(?)")
        params.append(industry)
    if tier:
        clauses.append("score_tier = ?")
        params.append(tier)
    if data_mode:
        clauses.append("data_mode = ?")
        params.append(data_mode)
    if stage:
        clauses.append("pipeline_stage = ?")
        params.append(stage)
    if q:
        like = f"%{q.strip()}%"
        clauses.append("(name LIKE ? OR address LIKE ? OR location LIKE ?)")
        params.extend([like, like, like])

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    order_map = {
        "score_desc": "score_total DESC, name ASC",
        "score_asc": "score_total ASC, name ASC",
        "name_asc": "name ASC",
        "recent": "created_at DESC",
    }
    order_by = order_map.get(sort, "score_total DESC, name ASC")
    with get_connection() as conn:
        rows = conn.execute(f"SELECT * FROM leads {where} ORDER BY {order_by}", params).fetchall()
    return [_row_to_lead(r, include_details=include_details) for r in rows]


def get_lead(lead_id: str) -> Optional[dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
    return _row_to_lead(row, include_details=True) if row else None


def update_lead_stage(lead_id: str, stage: str) -> Optional[dict[str, Any]]:
    with get_connection() as conn:
        cur = conn.execute(
            "UPDATE leads SET pipeline_stage = ? WHERE id = ?",
            (stage, lead_id),
        )
    if cur.rowcount == 0:
        return None
    return get_lead(lead_id)


# ---------------------------------------------------------------------------
# Agent Events
# ---------------------------------------------------------------------------

def add_agent_event(
    search_id: str,
    agent_name: str,
    status: str,
    message: str,
    payload: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    now = utc_now_iso()
    with get_connection() as conn:
        cur = conn.execute(
            """
            INSERT INTO agent_events (search_id, agent_name, status, message, payload_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (search_id, agent_name, status, message, json.dumps(payload or {}), now),
        )
        event_id = cur.lastrowid
    return {
        "id": event_id,
        "search_id": search_id,
        "agent_name": agent_name,
        "status": status,
        "message": message,
        "payload": payload or {},
        "created_at": now,
    }


def list_agent_events(search_id: str) -> list[dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM agent_events WHERE search_id = ? ORDER BY id ASC",
            (search_id,),
        ).fetchall()
    return [
        {
            "id": r["id"],
            "search_id": r["search_id"],
            "agent_name": r["agent_name"],
            "status": r["status"],
            "message": r["message"],
            "payload": json.loads(r["payload_json"] or "{}"),
            "created_at": r["created_at"],
        }
        for r in rows
    ]


# ---------------------------------------------------------------------------
# Outreach Drafts
# ---------------------------------------------------------------------------

def get_drafts_for_lead(lead_id: str) -> list[dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM outreach_drafts WHERE lead_id = ? ORDER BY language ASC",
            (lead_id,),
        ).fetchall()
    return [
        {
            "id": r["id"],
            "lead_id": r["lead_id"],
            "language": r["language"],
            "source": r["source"],
            "subject": r["subject"],
            "body": r["body"],
            "is_edited": bool(r["is_edited"]),
            "updated_at": r["updated_at"],
        }
        for r in rows
    ]


def upsert_draft(
    draft_id: str,
    lead_id: str,
    language: str,
    source: str,
    subject: str,
    body: str,
    is_edited: bool = False,
) -> dict[str, Any]:
    now = utc_now_iso()
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO outreach_drafts (id, lead_id, language, source, subject, body, is_edited, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(lead_id, language) DO UPDATE SET
                source = excluded.source,
                subject = excluded.subject,
                body = excluded.body,
                is_edited = excluded.is_edited,
                updated_at = excluded.updated_at
            """,
            (draft_id, lead_id, language, source, subject, body, 1 if is_edited else 0, now),
        )
    return {
        "id": draft_id,
        "lead_id": lead_id,
        "language": language,
        "source": source,
        "subject": subject,
        "body": body,
        "is_edited": is_edited,
        "updated_at": now,
    }


# ---------------------------------------------------------------------------
# HTTP & LLM Caches
# ---------------------------------------------------------------------------

def get_http_cache(cache_key: str) -> Optional[dict[str, Any]]:
    now = int(time.time())
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM http_cache WHERE cache_key = ? AND expires_at > ?",
            (cache_key, now),
        ).fetchone()
    return dict(row) if row else None


def set_http_cache(cache_key: str, url: str, status_code: int, body: str, ttl_seconds: int) -> None:
    now = int(time.time())
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO http_cache (cache_key, url, status_code, body, created_at, expires_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(cache_key) DO UPDATE SET
                status_code = excluded.status_code,
                body = excluded.body,
                created_at = excluded.created_at,
                expires_at = excluded.expires_at
            """,
            (cache_key, url, status_code, body, now, now + ttl_seconds),
        )


def get_llm_cache(cache_key: str) -> Optional[dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM llm_cache WHERE cache_key = ?", (cache_key,)).fetchone()
    return dict(row) if row else None


def set_llm_cache(cache_key: str, model: str, purpose: str, response_text: str) -> None:
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO llm_cache (cache_key, model, purpose, response_text, created_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(cache_key) DO UPDATE SET
                model = excluded.model,
                response_text = excluded.response_text,
                created_at = excluded.created_at
            """,
            (cache_key, model, purpose, response_text, utc_now_iso()),
        )
