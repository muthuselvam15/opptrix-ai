
import json
import time
from datetime import datetime, timedelta, timezone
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
    customer_id: Optional[str] = None,
) -> dict[str, Any]:
    now = utc_now_iso()

    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO searches (
                id, customer_id, industry, requested_location,
                actual_data_location, location_resolution,
                service_offered, ideal_customer, data_mode,
                source_attribution, fallback_reason, fallback_notice,
                total_leads, status, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
            """,
            (
                search_id,
                customer_id,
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

    updates = {key: value for key, value in fields.items() if key in allowed}

    if not updates:
        return

    set_clause = ", ".join(f"{key} = ?" for key in updates)
    params = list(updates.values()) + [search_id]

    with get_connection() as conn:
        conn.execute(
            f"UPDATE searches SET {set_clause} WHERE id = ?",
            params,
        )


def get_search(
    search_id: str,
    customer_id: Optional[str] = None,
) -> Optional[dict[str, Any]]:
    with get_connection() as conn:
        if customer_id is None:
            row = conn.execute(
                "SELECT * FROM searches WHERE id = ?",
                (search_id,),
            ).fetchone()
        else:
            row = conn.execute(
                """
                SELECT * FROM searches
                WHERE id = ? AND customer_id = ?
                """,
                (search_id, customer_id),
            ).fetchone()

    return dict(row) if row else None


def list_searches(
    limit: int = 50,
    customer_id: Optional[str] = None,
) -> list[dict[str, Any]]:
    with get_connection() as conn:
        if customer_id is None:
            rows = conn.execute(
                """
                SELECT * FROM searches
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM searches
                WHERE customer_id = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (customer_id, limit),
            ).fetchall()

    return [dict(row) for row in rows]


def delete_search(
    search_id: str,
    customer_id: Optional[str] = None,
) -> bool:
    with get_connection() as conn:
        if customer_id is None:
            cur = conn.execute(
                "DELETE FROM searches WHERE id = ?",
                (search_id,),
            )
        else:
            cur = conn.execute(
                """
                DELETE FROM searches
                WHERE id = ? AND customer_id = ?
                """,
                (search_id, customer_id),
            )

    return cur.rowcount > 0


# ---------------------------------------------------------------------------
# Leads
# ---------------------------------------------------------------------------

def _row_to_lead(row: Any, include_details: bool = False) -> dict[str, Any]:
    data = dict(row)

    base = {
        "id": data["id"],
        "search_id": data["search_id"],
        "name": data["name"],
        "industry": data["industry"],
        "location": data["location"],
        "address": data["address"],
        "website": data["website"],
        "phone": data["phone"],
        "email": data["email"],
        "source_name": data["source_name"],
        "source_url": data["source_url"],
        "data_mode": data["data_mode"],
        "observed_size": data["observed_size"],
        "score_total": data["score_total"],
        "score_tier": data["score_tier"],
        "analysis_source": data["analysis_source"],
        "pipeline_stage": data["pipeline_stage"],
        "created_at": data["created_at"],
    }

    if include_details:
        from pydantic import ValidationError
        from app.schemas.models import OpportunityItem

        try:
            raw_opportunities = json.loads(
                data["opportunities_json"] or "[]"
            )
        except Exception:
            raw_opportunities = []

        safe_opportunities: list[dict[str, Any]] = []

        if isinstance(raw_opportunities, list):
            for entry in raw_opportunities:
                if not isinstance(entry, dict):
                    continue

                try:
                    safe_opportunities.append(
                        OpportunityItem(**entry).model_dump()
                    )
                except ValidationError:
                    continue

        base.update(
            {
                "score_receipt": json.loads(
                    data["score_receipt_json"] or "[]"
                ),
                "analysis_summary": data["analysis_summary"],
                "opportunities": safe_opportunities,
                "missing_fields": json.loads(
                    data["missing_fields_json"] or "[]"
                ),
                "raw_tags": json.loads(data["raw_tags_json"] or "{}"),
            }
        )

    return base


def upsert_lead(lead: dict[str, Any]) -> None:
    now = lead.get("created_at") or utc_now_iso()

    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO leads (
                id, search_id, name, industry, location, address,
                website, phone, email, source_name, source_url,
                data_mode, observed_size, raw_tags_json,
                score_total, score_tier, score_receipt_json,
                analysis_source, analysis_summary, opportunities_json,
                missing_fields_json, pipeline_stage, created_at
            )
            VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?, ?, ?, ?
            )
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
    customer_id: Optional[str] = None,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []

    if search_id:
        clauses.append("l.search_id = ?")
        params.append(search_id)

    if industry:
        clauses.append("LOWER(l.industry) = LOWER(?)")
        params.append(industry)

    if tier:
        clauses.append("l.score_tier = ?")
        params.append(tier)

    if data_mode:
        clauses.append("l.data_mode = ?")
        params.append(data_mode)

    if stage:
        clauses.append("l.pipeline_stage = ?")
        params.append(stage)

    if q:
        like = f"%{q.strip()}%"
        clauses.append(
            "(l.name LIKE ? OR l.address LIKE ? OR l.location LIKE ?)"
        )
        params.extend([like, like, like])

    if customer_id is not None:
        clauses.append("s.customer_id = ?")
        params.append(customer_id)

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    order_map = {
        "score_desc": "l.score_total DESC, l.name ASC",
        "score_asc": "l.score_total ASC, l.name ASC",
        "name_asc": "l.name ASC",
        "recent": "l.created_at DESC",
    }

    order_by = order_map.get(
        sort,
        "l.score_total DESC, l.name ASC",
    )

    with get_connection() as conn:
        rows = conn.execute(
            f"""
            SELECT l.*
            FROM leads l
            JOIN searches s ON s.id = l.search_id
            {where}
            ORDER BY {order_by}
            """,
            params,
        ).fetchall()

    return [
        _row_to_lead(row, include_details=include_details)
        for row in rows
    ]


def get_lead(
    lead_id: str,
    customer_id: Optional[str] = None,
) -> Optional[dict[str, Any]]:
    with get_connection() as conn:
        if customer_id is None:
            row = conn.execute(
                "SELECT * FROM leads WHERE id = ?",
                (lead_id,),
            ).fetchone()
        else:
            row = conn.execute(
                """
                SELECT l.*
                FROM leads l
                JOIN searches s ON s.id = l.search_id
                WHERE l.id = ? AND s.customer_id = ?
                """,
                (lead_id, customer_id),
            ).fetchone()

    return _row_to_lead(row, include_details=True) if row else None


def update_lead_stage(
    lead_id: str,
    stage: str,
    customer_id: Optional[str] = None,
) -> Optional[dict[str, Any]]:
    with get_connection() as conn:
        if customer_id is None:
            cur = conn.execute(
                """
                UPDATE leads
                SET pipeline_stage = ?
                WHERE id = ?
                """,
                (stage, lead_id),
            )
        else:
            cur = conn.execute(
                """
                UPDATE leads
                SET pipeline_stage = ?
                WHERE id = ?
                  AND search_id IN (
                      SELECT id FROM searches WHERE customer_id = ?
                  )
                """,
                (stage, lead_id, customer_id),
            )

    if cur.rowcount == 0:
        return None

    return get_lead(lead_id, customer_id=customer_id)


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
            INSERT INTO agent_events (
                search_id, agent_name, status, message,
                payload_json, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                search_id,
                agent_name,
                status,
                message,
                json.dumps(payload or {}),
                now,
            ),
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


def list_agent_events(
    search_id: str,
    customer_id: Optional[str] = None,
) -> list[dict[str, Any]]:
    with get_connection() as conn:
        if customer_id is None:
            rows = conn.execute(
                """
                SELECT * FROM agent_events
                WHERE search_id = ?
                ORDER BY id ASC
                """,
                (search_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT e.*
                FROM agent_events e
                JOIN searches s ON s.id = e.search_id
                WHERE e.search_id = ? AND s.customer_id = ?
                ORDER BY e.id ASC
                """,
                (search_id, customer_id),
            ).fetchall()

    return [
        {
            "id": row["id"],
            "search_id": row["search_id"],
            "agent_name": row["agent_name"],
            "status": row["status"],
            "message": row["message"],
            "payload": json.loads(row["payload_json"] or "{}"),
            "created_at": row["created_at"],
        }
        for row in rows
    ]


# ---------------------------------------------------------------------------
# Outreach Drafts
# ---------------------------------------------------------------------------

def get_drafts_for_lead(
    lead_id: str,
    customer_id: Optional[str] = None,
) -> list[dict[str, Any]]:
    with get_connection() as conn:
        if customer_id is None:
            rows = conn.execute(
                """
                SELECT * FROM outreach_drafts
                WHERE lead_id = ?
                ORDER BY language ASC
                """,
                (lead_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT d.*
                FROM outreach_drafts d
                JOIN leads l ON l.id = d.lead_id
                JOIN searches s ON s.id = l.search_id
                WHERE d.lead_id = ? AND s.customer_id = ?
                ORDER BY d.language ASC
                """,
                (lead_id, customer_id),
            ).fetchall()

    return [
        {
            "id": row["id"],
            "lead_id": row["lead_id"],
            "language": row["language"],
            "source": row["source"],
            "subject": row["subject"],
            "body": row["body"],
            "is_edited": bool(row["is_edited"]),
            "updated_at": row["updated_at"],
        }
        for row in rows
    ]


def upsert_draft(
    draft_id: str,
    lead_id: str,
    language: str,
    source: str,
    subject: str,
    body: str,
    is_edited: bool = False,
    customer_id: Optional[str] = None,
) -> dict[str, Any]:
    now = utc_now_iso()

    with get_connection() as conn:
        if customer_id is not None:
            owned_lead = conn.execute(
                """
                SELECT l.id
                FROM leads l
                JOIN searches s ON s.id = l.search_id
                WHERE l.id = ? AND s.customer_id = ?
                """,
                (lead_id, customer_id),
            ).fetchone()

            if not owned_lead:
                raise ValueError("Lead not found.")

        conn.execute(
            """
            INSERT INTO outreach_drafts (
                id, lead_id, language, source,
                subject, body, is_edited, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(lead_id, language) DO UPDATE SET
                source = excluded.source,
                subject = excluded.subject,
                body = excluded.body,
                is_edited = excluded.is_edited,
                updated_at = excluded.updated_at
            """,
            (
                draft_id,
                lead_id,
                language,
                source,
                subject,
                body,
                1 if is_edited else 0,
                now,
            ),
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
            """
            SELECT * FROM http_cache
            WHERE cache_key = ? AND expires_at > ?
            """,
            (cache_key, now),
        ).fetchone()

    return dict(row) if row else None


def set_http_cache(
    cache_key: str,
    url: str,
    status_code: int,
    body: str,
    ttl_seconds: int,
) -> None:
    now = int(time.time())

    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO http_cache (
                cache_key, url, status_code, body,
                created_at, expires_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(cache_key) DO UPDATE SET
                status_code = excluded.status_code,
                body = excluded.body,
                created_at = excluded.created_at,
                expires_at = excluded.expires_at
            """,
            (
                cache_key,
                url,
                status_code,
                body,
                now,
                now + ttl_seconds,
            ),
        )


def get_llm_cache(cache_key: str) -> Optional[dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM llm_cache WHERE cache_key = ?",
            (cache_key,),
        ).fetchone()

    return dict(row) if row else None


def set_llm_cache(
    cache_key: str,
    model: str,
    purpose: str,
    response_text: str,
) -> None:
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO llm_cache (
                cache_key, model, purpose, response_text, created_at
            )
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(cache_key) DO UPDATE SET
                model = excluded.model,
                purpose = excluded.purpose,
                response_text = excluded.response_text,
                created_at = excluded.created_at
            """,
            (
                cache_key,
                model,
                purpose,
                response_text,
                utc_now_iso(),
            ),
        )


# ---------------------------------------------------------------------------
# Paytm payments and subscriptions
# ---------------------------------------------------------------------------

def create_payment(
    order_id: str,
    customer_id: str,
    plan_id: str,
    amount: str,
) -> dict[str, Any]:
    now = utc_now_iso()

    with get_connection() as conn:
        customer = conn.execute(
            "SELECT id FROM customers WHERE id = ?",
            (customer_id,),
        ).fetchone()

        if not customer:
            raise ValueError("Customer account does not exist.")

        plan = conn.execute(
            """
            SELECT id FROM subscription_plans
            WHERE id = ? AND is_active = 1
            """,
            (plan_id,),
        ).fetchone()

        if not plan:
            raise ValueError("Unknown subscription plan.")

        conn.execute(
            """
            INSERT INTO payments (
                order_id, customer_id, plan_id, amount,
                status, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, 'INITIATED', ?, ?)
            ON CONFLICT(order_id) DO NOTHING
            """,
            (
                order_id,
                customer_id,
                plan_id,
                amount,
                now,
                now,
            ),
        )

    return get_payment(order_id)  # type: ignore[return-value]


def get_subscription_plan(
    plan_id: str,
) -> Optional[dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT * FROM subscription_plans
            WHERE id = ? AND is_active = 1
            """,
            (plan_id,),
        ).fetchone()

    return dict(row) if row else None


def get_payment(
    order_id: str,
    customer_id: Optional[str] = None,
) -> Optional[dict[str, Any]]:
    with get_connection() as conn:
        if customer_id is None:
            row = conn.execute(
                "SELECT * FROM payments WHERE order_id = ?",
                (order_id,),
            ).fetchone()
        else:
            row = conn.execute(
                """
                SELECT * FROM payments
                WHERE order_id = ? AND customer_id = ?
                """,
                (order_id, customer_id),
            ).fetchone()

    return dict(row) if row else None


def get_subscription(
    customer_id: str,
) -> Optional[dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM subscriptions WHERE customer_id = ?",
            (customer_id,),
        ).fetchone()

        if not row:
            return None

        subscription = dict(row)
        expires_at = datetime.fromisoformat(
            subscription["expires_at"]
        )

        if (
            expires_at <= datetime.now(timezone.utc)
            and subscription["status"] != "expired"
        ):
            conn.execute(
                """
                UPDATE subscriptions
                SET status = 'expired', updated_at = ?
                WHERE customer_id = ?
                """,
                (utc_now_iso(), customer_id),
            )
            subscription["status"] = "expired"

    return subscription


def get_subscription_renewals(
    customer_id: str,
) -> list[dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT * FROM subscription_renewals
            WHERE customer_id = ?
            ORDER BY renewed_at DESC
            """,
            (customer_id,),
        ).fetchall()

    return [dict(row) for row in rows]


def record_payment_result(
    order_id: str,
    status: str,
    paytm_txn_id: str = "",
) -> Optional[dict[str, Any]]:
    now = utc_now_iso()

    with get_connection() as conn:
        payment = conn.execute(
            "SELECT * FROM payments WHERE order_id = ?",
            (order_id,),
        ).fetchone()

        if not payment:
            return None

        payment_data = dict(payment)

        if (
            payment_data["status"] == "SUCCESS"
            and status == "SUCCESS"
            and payment_data["subscription_activated"] == 1
        ):
            return payment_data

        if status == "SUCCESS":
            updated = conn.execute(
                """
                UPDATE payments
                SET status = 'SUCCESS',
                    paytm_txn_id = ?,
                    subscription_activated = 1,
                    updated_at = ?
                WHERE order_id = ?
                  AND subscription_activated = 0
                """,
                (
                    paytm_txn_id or None,
                    now,
                    order_id,
                ),
            )

            if updated.rowcount == 1:
                previous_expiry, new_expiry, renewal_type = (
                    _activate_subscription(
                        conn,
                        customer_id=payment_data["customer_id"],
                        plan_id=payment_data["plan_id"],
                        order_id=order_id,
                        now=now,
                    )
                )

                conn.execute(
                    """
                    INSERT INTO subscription_renewals (
                        customer_id, payment_order_id, plan_id,
                        previous_expiry, renewed_at, new_expiry,
                        amount, renewal_type
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(payment_order_id) DO NOTHING
                    """,
                    (
                        payment_data["customer_id"],
                        order_id,
                        payment_data["plan_id"],
                        previous_expiry,
                        now,
                        new_expiry,
                        payment_data["amount"],
                        renewal_type,
                    ),
                )

        else:
            conn.execute(
                """
                UPDATE payments
                SET status = ?, paytm_txn_id = ?, updated_at = ?
                WHERE order_id = ? AND status != 'SUCCESS'
                """,
                (
                    status,
                    paytm_txn_id or None,
                    now,
                    order_id,
                ),
            )

        row = conn.execute(
            "SELECT * FROM payments WHERE order_id = ?",
            (order_id,),
        ).fetchone()

    return dict(row) if row else None


def _activate_subscription(
    conn: Any,
    customer_id: str,
    plan_id: str,
    order_id: str,
    now: str,
) -> tuple[Optional[str], str, str]:
    existing = conn.execute(
        "SELECT * FROM subscriptions WHERE customer_id = ?",
        (customer_id,),
    ).fetchone()

    current_time = datetime.fromisoformat(now)
    started_at = current_time
    expires_at = current_time + timedelta(days=30)
    previous_expiry: Optional[str] = None
    renewal_type = "initial"

    if existing:
        existing_data = dict(existing)
        existing_start = datetime.fromisoformat(
            existing_data["started_at"]
        )
        existing_expiry = datetime.fromisoformat(
            existing_data["expires_at"]
        )

        started_at = existing_start
        previous_expiry = existing_data["expires_at"]

        base_expiry = (
            existing_expiry
            if existing_expiry > current_time
            else current_time
        )

        expires_at = base_expiry + timedelta(days=30)
        renewal_type = "renewal"

    conn.execute(
        """
        INSERT INTO subscriptions (
            customer_id, plan_id, status, started_at,
            expires_at, last_payment_order_id, updated_at
        )
        VALUES (?, ?, 'active', ?, ?, ?, ?)
        ON CONFLICT(customer_id) DO UPDATE SET
            plan_id = excluded.plan_id,
            status = 'active',
            started_at = subscriptions.started_at,
            expires_at = excluded.expires_at,
            last_payment_order_id = excluded.last_payment_order_id,
            updated_at = excluded.updated_at
        """,
        (
            customer_id,
            plan_id,
            started_at.isoformat(),
            expires_at.isoformat(),
            order_id,
            now,
        ),
    )

    return previous_expiry, expires_at.isoformat(), renewal_type
