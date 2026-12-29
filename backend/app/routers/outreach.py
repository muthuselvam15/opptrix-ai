from fastapi import APIRouter, Depends, HTTPException

from app.auth.dependencies import get_current_user
from app.agents.outreach import generate_draft_for_lead
from app.db.repository import get_drafts_for_lead, get_lead, get_search, upsert_draft
from app.schemas.models import DraftLanguage, GenerateDraftRequest, OutreachDraft, UpdateDraftRequest

router = APIRouter(prefix="/api/leads/{lead_id}/drafts", tags=["outreach"])


@router.get("", response_model=list[OutreachDraft])
def list_lead_drafts(
    lead_id: str,
    current_user: dict = Depends(get_current_user),
) -> list[OutreachDraft]:
    customer_id = current_user["customer_id"]
    if not get_lead(lead_id, customer_id=customer_id):
        raise HTTPException(status_code=404, detail="Lead not found.")
    return [
        OutreachDraft(**draft)
        for draft in get_drafts_for_lead(lead_id, customer_id=customer_id)
    ]


@router.post("/generate", response_model=OutreachDraft)
def generate_lead_draft(
    lead_id: str,
    req: GenerateDraftRequest,
    current_user: dict = Depends(get_current_user),
) -> OutreachDraft:
    """Generate an editable EN/TA draft ONLY when the user clicks. Never sends email."""
    customer_id = current_user["customer_id"]
    lead = get_lead(lead_id, customer_id=customer_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found.")

    existing = next(
        (
            draft
            for draft in get_drafts_for_lead(lead_id, customer_id=customer_id)
            if draft["language"] == req.language
        ),
        None,
    )
    if existing and existing.get("is_edited") and not req.overwrite:
        raise HTTPException(
            status_code=409,
            detail="An edited draft already exists for this language. Pass overwrite=true to replace it.",
        )

    search = get_search(lead["search_id"], customer_id=customer_id)
    if not search:
        raise HTTPException(status_code=404, detail="Lead not found.")

    service_offered = search["service_offered"] or "business workflow improvement"
    saved, _err = generate_draft_for_lead(
        lead=lead,
        service_offered=service_offered,
        language=req.language,
        tone=req.tone,
        customer_id=customer_id,
    )
    return OutreachDraft(**saved)


@router.put("/{language}", response_model=OutreachDraft)
def update_lead_draft(
    lead_id: str,
    language: DraftLanguage,
    req: UpdateDraftRequest,
    current_user: dict = Depends(get_current_user),
) -> OutreachDraft:
    customer_id = current_user["customer_id"]
    lead = get_lead(lead_id, customer_id=customer_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found.")

    existing = next(
        (
            draft
            for draft in get_drafts_for_lead(lead_id, customer_id=customer_id)
            if draft["language"] == language
        ),
        None,
    )
    draft_id = existing["id"] if existing else f"draft-{lead_id}-{language}"
    source = existing["source"] if existing else "template"
    try:
        saved = upsert_draft(
            draft_id=draft_id,
            lead_id=lead_id,
            language=language,
            source=source,
            subject=req.subject.strip(),
            body=req.body.strip(),
            is_edited=True,
            customer_id=customer_id,
        )
    except ValueError:
        raise HTTPException(status_code=404, detail="Lead not found.")
    return OutreachDraft(**saved)
