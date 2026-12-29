import csv
import io
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse

from app.auth.dependencies import get_current_user
from app.config.settings import load_industries_config
from app.db.repository import (
    get_drafts_for_lead,
    get_lead,
    list_leads,
    update_lead_stage,
    upsert_lead,
)
from app.schemas.models import (
    LeadDetail,
    LeadsListResponse,
    LeadSummary,
    UpdateStageRequest,
    VerifyLeadRequest,
)

router = APIRouter(prefix="/api/leads", tags=["leads"])


@router.get("", response_model=LeadsListResponse)
def get_leads(
    search_id: Optional[str] = None,
    industry: Optional[str] = None,
    tier: Optional[str] = Query(default=None, pattern="^(High|Medium|Low)$"),
    data_mode: Optional[str] = Query(default=None, pattern="^(LIVE|SIMULATED)$"),
    stage: Optional[str] = Query(default=None, pattern="^(New|Contacted|Replied|Won)$"),
    q: Optional[str] = None,
    sort: str = Query(
        default="score_desc",
        pattern="^(score_desc|score_asc|name_asc|recent)$",
    ),
    current_user: dict = Depends(get_current_user),
) -> LeadsListResponse:
    items = list_leads(
        search_id=search_id,
        industry=industry,
        tier=tier,
        data_mode=data_mode,
        stage=stage,
        q=q,
        sort=sort,
        customer_id=current_user["customer_id"],
    )
    return LeadsListResponse(
        items=[LeadSummary(**item) for item in items],
        total=len(items),
    )


@router.get("/compare", response_model=list[LeadDetail])
def compare_leads(
    ids: str = Query(..., description="Comma-separated lead IDs (max 3)"),
    current_user: dict = Depends(get_current_user),
) -> list[LeadDetail]:
    customer_id = current_user["customer_id"]
    id_list = [item.strip() for item in ids.split(",") if item.strip()][:3]

    if not id_list:
        raise HTTPException(status_code=400, detail="Provide at least one lead ID.")

    results: list[LeadDetail] = []

    for lead_id in id_list:
        lead = get_lead(lead_id, customer_id=customer_id)

        if lead:
            lead["drafts"] = get_drafts_for_lead(lead_id, customer_id=customer_id)
            results.append(LeadDetail(**lead))

    if not results:
        raise HTTPException(status_code=404, detail="No matching leads found.")

    return results


@router.get("/export.csv")
def export_leads_csv(
    search_id: Optional[str] = None,
    industry: Optional[str] = None,
    tier: Optional[str] = Query(default=None, pattern="^(High|Medium|Low)$"),
    data_mode: Optional[str] = Query(default=None, pattern="^(LIVE|SIMULATED)$"),
    stage: Optional[str] = Query(default=None, pattern="^(New|Contacted|Replied|Won)$"),
    q: Optional[str] = None,
    sort: str = Query(
        default="score_desc",
        pattern="^(score_desc|score_asc|name_asc|recent)$",
    ),
    current_user: dict = Depends(get_current_user),
) -> StreamingResponse:
    items = list_leads(
        search_id=search_id,
        industry=industry,
        tier=tier,
        data_mode=data_mode,
        stage=stage,
        q=q,
        sort=sort,
        customer_id=current_user["customer_id"],
    )

    buf = io.StringIO()
    buf.write("\ufeff")
    writer = csv.writer(buf)

    def _csv_safe(value: object) -> str:
        text = "" if value is None else str(value)
        if text and text[0] in ("=", "+", "-", "@"):
            return "'" + text
        return text

    writer.writerow(
        [
            "id",
            "name",
            "industry",
            "location",
            "address",
            "website",
            "phone",
            "email",
            "data_mode",
            "source_name",
            "source_url",
            "observed_size",
            "score_total",
            "score_tier",
            "pipeline_stage",
            "analysis_source",
        ]
    )

    for row in items:
        writer.writerow(
            [
                _csv_safe(row["id"]),
                _csv_safe(row["name"]),
                _csv_safe(row["industry"]),
                _csv_safe(row["location"]),
                _csv_safe(row["address"]),
                _csv_safe(row["website"]),
                _csv_safe(row["phone"]),
                _csv_safe(row["email"]),
                _csv_safe(row["data_mode"]),
                _csv_safe(row["source_name"]),
                _csv_safe(row["source_url"]),
                _csv_safe(row["observed_size"]),
                row["score_total"],
                _csv_safe(row["score_tier"]),
                _csv_safe(row["pipeline_stage"]),
                _csv_safe(row["analysis_source"]),
            ]
        )

    buf.seek(0)

    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="opptrix-leads.csv"'
        },
    )


@router.get("/{lead_id}", response_model=LeadDetail)
def get_lead_detail(
    lead_id: str,
    current_user: dict = Depends(get_current_user),
) -> LeadDetail:
    customer_id = current_user["customer_id"]
    lead = get_lead(lead_id, customer_id=customer_id)

    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found.")

    lead["drafts"] = get_drafts_for_lead(lead_id, customer_id=customer_id)
    return LeadDetail(**lead)


@router.patch("/{lead_id}/stage", response_model=LeadDetail)
def patch_lead_stage(
    lead_id: str,
    req: UpdateStageRequest,
    current_user: dict = Depends(get_current_user),
) -> LeadDetail:
    customer_id = current_user["customer_id"]
    updated = update_lead_stage(
        lead_id,
        req.pipeline_stage,
        customer_id=customer_id,
    )

    if not updated:
        raise HTTPException(status_code=404, detail="Lead not found.")

    updated["drafts"] = get_drafts_for_lead(lead_id, customer_id=customer_id)
    return LeadDetail(**updated)


@router.post("/{lead_id}/verify", response_model=LeadDetail)
def verify_lead(
    lead_id: str,
    req: VerifyLeadRequest,
    current_user: dict = Depends(get_current_user),
) -> LeadDetail:
    """Manually verify or restore the automatic score of a lead criterion."""
    customer_id = current_user["customer_id"]
    lead = get_lead(lead_id, customer_id=customer_id)

    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found.")

    receipt = list(lead.get("score_receipt", []))

    target = next(
        (
            item
            for item in receipt
            if item.get("criterion") == req.criterion
        ),
        None,
    )

    if not target:
        raise HTTPException(
            status_code=400,
            detail=f"Criterion '{req.criterion}' not found.",
        )

    snapshot_key = "_original_auto_score"

    if req.confirmed:
        # Preserve original automatic values only on first verification.
        if snapshot_key not in target:
            target[snapshot_key] = {
                "points_awarded": target["points_awarded"],
                "verification_status": target["verification_status"],
                "reason": target["reason"],
                "evidence_refs": target.get("evidence_refs", []),
            }

        # Backend controls the full verification score.
        target["points_awarded"] = int(target["max_points"])
        target["verification_status"] = "user_verified"
        target["reason"] = f"User verified: {req.note}"

        target["evidence_refs"] = [
            {
                "label": "User verified note",
                "url": req.evidence_url or "Not available",
                "field": req.criterion,
                "verification_status": "user_verified",
            }
        ]

    else:
        original = target.get(snapshot_key)

        if original is None:
            raise HTTPException(
                status_code=400,
                detail="This criterion has no manual verification to undo.",
            )

        target["points_awarded"] = original["points_awarded"]
        target["verification_status"] = original["verification_status"]
        target["reason"] = original["reason"]
        target["evidence_refs"] = original["evidence_refs"]

        del target[snapshot_key]

    thresholds = load_industries_config().get(
        "tier_thresholds",
        {"high_min": 70, "medium_min": 40},
    )

    new_total = min(
        100,
        sum(int(item["points_awarded"]) for item in receipt),
    )

    if new_total >= thresholds["high_min"]:
        new_tier = "High"
    elif new_total >= thresholds["medium_min"]:
        new_tier = "Medium"
    else:
        new_tier = "Low"

    lead["score_receipt"] = receipt
    lead["score_total"] = new_total
    lead["score_tier"] = new_tier

    # The lead was first loaded through the authenticated customer's search.
    upsert_lead(lead)

    lead["drafts"] = get_drafts_for_lead(lead_id, customer_id=customer_id)

    return LeadDetail(**lead)
