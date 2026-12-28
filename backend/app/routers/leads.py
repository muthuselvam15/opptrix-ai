import csv
import io
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse

from app.config.settings import load_industries_config
from app.db.repository import get_drafts_for_lead, get_lead, list_leads, update_lead_stage, upsert_lead
from app.schemas.models import LeadDetail, LeadsListResponse, LeadSummary, UpdateStageRequest, VerifyLeadRequest

router = APIRouter(prefix="/api/leads", tags=["leads"])


@router.get("", response_model=LeadsListResponse)
def get_leads(
    search_id: Optional[str] = None,
    industry: Optional[str] = None,
    tier: Optional[str] = Query(default=None, pattern="^(High|Medium|Low)$"),
    data_mode: Optional[str] = Query(default=None, pattern="^(LIVE|SIMULATED)$"),
    stage: Optional[str] = Query(default=None, pattern="^(New|Contacted|Replied|Won)$"),
    q: Optional[str] = None,
    sort: str = Query(default="score_desc", pattern="^(score_desc|score_asc|name_asc|recent)$"),
) -> LeadsListResponse:
    items = list_leads(
        search_id=search_id,
        industry=industry,
        tier=tier,
        data_mode=data_mode,
        stage=stage,
        q=q,
        sort=sort,
    )
    return LeadsListResponse(items=[LeadSummary(**i) for i in items], total=len(items))


@router.get("/compare", response_model=list[LeadDetail])
def compare_leads(ids: str = Query(..., description="Comma-separated lead IDs (max 3)")) -> list[LeadDetail]:
    id_list = [x.strip() for x in ids.split(",") if x.strip()][:3]
    if not id_list:
        raise HTTPException(status_code=400, detail="Provide at least one lead ID.")
    results: list[LeadDetail] = []
    for lid in id_list:
        lead = get_lead(lid)
        if lead:
            lead["drafts"] = get_drafts_for_lead(lid)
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
    sort: str = Query(default="score_desc", pattern="^(score_desc|score_asc|name_asc|recent)$"),
) -> StreamingResponse:
    items = list_leads(
        search_id=search_id,
        industry=industry,
        tier=tier,
        data_mode=data_mode,
        stage=stage,
        q=q,
        sort=sort,
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "id", "name", "industry", "location", "address", "website",
            "phone", "email", "data_mode", "source_name", "source_url",
            "observed_size", "score_total", "score_tier", "pipeline_stage", "analysis_source",
        ]
    )
    for row in items:
        writer.writerow(
            [
                row["id"], row["name"], row["industry"], row["location"],
                row["address"], row["website"], row["phone"], row["email"],
                row["data_mode"], row["source_name"], row["source_url"],
                row["observed_size"], row["score_total"], row["score_tier"],
                row["pipeline_stage"], row["analysis_source"],
            ]
        )
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="opptrix-leads.csv"'},
    )


@router.get("/{lead_id}", response_model=LeadDetail)
def get_lead_detail(lead_id: str) -> LeadDetail:
    lead = get_lead(lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found.")
    lead["drafts"] = get_drafts_for_lead(lead_id)
    return LeadDetail(**lead)


@router.patch("/{lead_id}/stage", response_model=LeadDetail)
def patch_lead_stage(lead_id: str, req: UpdateStageRequest) -> LeadDetail:
    updated = update_lead_stage(lead_id, req.pipeline_stage)
    if not updated:
        raise HTTPException(status_code=404, detail="Lead not found.")
    updated["drafts"] = get_drafts_for_lead(lead_id)
    return LeadDetail(**updated)


@router.post("/{lead_id}/verify", response_model=LeadDetail)
def verify_lead(lead_id: str, req: VerifyLeadRequest) -> LeadDetail:
    """Allow user to manually confirm a need or profile fit with a note/link and recalculate score."""
    lead = get_lead(lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found.")

    receipt = list(lead.get("score_receipt", []))
    target = next((r for r in receipt if r.get("criterion") == req.criterion), None)
    if not target:
        raise HTTPException(status_code=400, detail=f"Criterion '{req.criterion}' not found on this lead's Score Receipt.")

    max_pts = int(target["max_points"])
    if not req.confirmed:
        awarded = 0
    elif req.points_awarded is not None:
        awarded = min(req.points_awarded, max_pts)
    else:
        awarded = 30 if req.criterion == "evidence_of_need" else 20
        awarded = min(awarded, max_pts)

    target["points_awarded"] = awarded
    target["verification_status"] = "user_verified"
    prefix = "User verified" if req.confirmed else "User verified (not confirmed)"
    target["reason"] = f"{prefix}: {req.note.strip()}"
    target["evidence_refs"] = [
        {
            "label": "User verified note",
            "url": req.evidence_url.strip() if req.evidence_url.strip() else "Not available",
            "field": req.criterion,
            "verification_status": "user_verified",
        }
    ]

    thresholds = load_industries_config().get("tier_thresholds", {"high_min": 70, "medium_min": 40})
    new_total = min(100, sum(int(i["points_awarded"]) for i in receipt))
    if new_total >= thresholds["high_min"]:
        new_tier = "High"
    elif new_total >= thresholds["medium_min"]:
        new_tier = "Medium"
    else:
        new_tier = "Low"

    lead["score_receipt"] = receipt
    lead["score_total"] = new_total
    lead["score_tier"] = new_tier
    upsert_lead(lead)
    lead["drafts"] = get_drafts_for_lead(lead_id)
    return LeadDetail(**lead)
