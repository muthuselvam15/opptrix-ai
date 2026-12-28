from fastapi import APIRouter, HTTPException

from app.agents.outreach import generate_draft_for_lead
from app.db.repository import get_drafts_for_lead, get_lead, get_search, upsert_draft
from app.schemas.models import DraftLanguage, GenerateDraftRequest, OutreachDraft, UpdateDraftRequest

router = APIRouter(prefix="/api/leads/{lead_id}/drafts", tags=["outreach"])


@router.get("", response_model=list[OutreachDraft])
def list_lead_drafts(lead_id: str) -> list[OutreachDraft]:
    if not get_lead(lead_id):
        raise HTTPException(status_code=404, detail="Lead not found.")
    return [OutreachDraft(**d) for d in get_drafts_for_lead(lead_id)]


@router.post("/generate", response_model=OutreachDraft)
def generate_lead_draft(lead_id: str, req: GenerateDraftRequest) -> OutreachDraft:
    """Generate an editable EN/TA draft ONLY when the user clicks. Never sends email."""
    lead = get_lead(lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found.")
    existing = next((d for d in get_drafts_for_lead(lead_id) if d["language"] == req.language), None)
    if existing and existing.get("is_edited") and not req.overwrite:
        raise HTTPException(
            status_code=409,
            detail="An edited draft already exists for this language. Pass overwrite=true to replace it.",
        )
    search = get_search(lead["search_id"])
    service_offered = search["service_offered"] if search else "business workflow improvement"
    saved, _err = generate_draft_for_lead(
        lead=lead,
        service_offered=service_offered,
        language=req.language,
        tone=req.tone,
    )
    return OutreachDraft(**saved)


@router.put("/{language}", response_model=OutreachDraft)
def update_lead_draft(lead_id: str, language: DraftLanguage, req: UpdateDraftRequest) -> OutreachDraft:
    lead = get_lead(lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found.")
    existing = next((d for d in get_drafts_for_lead(lead_id) if d["language"] == language), None)
    draft_id = existing["id"] if existing else f"draft-{lead_id}-{language}"
    source = existing["source"] if existing else "template"
    saved = upsert_draft(
        draft_id=draft_id,
        lead_id=lead_id,
        language=language,
        source=source,
        subject=req.subject.strip(),
        body=req.body.strip(),
        is_edited=True,
    )
    return OutreachDraft(**saved)
