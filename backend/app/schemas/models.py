
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator


DataMode = Literal["LIVE", "SIMULATED"]
ScoreTier = Literal["High", "Medium", "Low"]
PipelineStage = Literal["New", "Contacted", "Replied", "Won"]
SearchStatus = Literal["PENDING", "RUNNING", "COMPLETED", "FAILED"]
AgentName = Literal["research", "extraction", "scoring", "analysis", "outreach"]
AgentStatus = Literal["pending", "running", "completed", "fallback", "error"]
VerificationStatus = Literal["verified", "unverified", "simulated", "user_verified"]
ContentSource = Literal["gemini", "template", "not_run"]
DraftLanguage = Literal["en", "ta"]
ChatRole = Literal["user", "assistant"]


class EvidenceRef(BaseModel):
    label: str
    url: str = "Not available"
    field: str = "general"
    verification_status: VerificationStatus = "unverified"


class ChatHistoryItem(BaseModel):
    role: ChatRole
    content: str = Field(min_length=1, max_length=4000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    history: list[ChatHistoryItem] = Field(default_factory=list)


class ChatResponse(BaseModel):
    message: str


class PaytmCheckoutRequest(BaseModel):
    plan_id: Literal["starter", "growth", "retail_pro", "professional", "business"]


class PaytmCheckoutResponse(BaseModel):
    payment_url: str
    params: dict[str, str]
    demo: bool = False
    order_id: str = ""


class RenewalHistoryItem(BaseModel):
    payment_order_id: str
    plan_id: str
    previous_expiry: str | None = None
    renewed_at: str
    new_expiry: str
    amount: str
    renewal_type: Literal["initial", "renewal"]


class SubscriptionDetailsResponse(BaseModel):
    active: bool
    plan_id: str | None = None
    status: str = "none"
    started_at: str | None = None
    expires_at: str | None = None
    last_payment_order_id: str | None = None
    renewal_history: list[RenewalHistoryItem] = Field(default_factory=list)


class ScoreReceiptItem(BaseModel):
    criterion: Literal[
        "evidence_of_need",
        "customer_profile_fit",
        "public_contact",
        "record_completeness",
    ]
    label: str
    points_awarded: int = Field(ge=0)
    max_points: int = Field(gt=0)
    verification_status: VerificationStatus
    reason: str
    evidence_refs: list[EvidenceRef] = Field(default_factory=list)


class OpportunityItem(BaseModel):
    title: str
    detail: str
    evidence_quote: str
    source_url: str = "Not available"
    verification_status: VerificationStatus = "verified"


class OutreachDraft(BaseModel):
    id: str
    lead_id: str
    language: DraftLanguage
    source: Literal["gemini", "template"]
    subject: str
    body: str
    is_edited: bool = False
    updated_at: str


class GenerateDraftRequest(BaseModel):
    language: DraftLanguage = "en"
    tone: Literal["consultative", "concise"] = "consultative"
    overwrite: bool = False


class UpdateDraftRequest(BaseModel):
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=5000)


class IndustryConfigItem(BaseModel):
    id: str
    label: str
    tagline: str
    description: str
    icon: str
    osm_tags: list[dict[str, str]]
    keywords: list[str]
    sample_service: str
    sample_icp: str


class IndustriesConfigResponse(BaseModel):
    version: str
    scoring_weights: dict[str, int]
    tier_thresholds: dict[str, int]
    industries: list[IndustryConfigItem]


class SearchCreateRequest(BaseModel):
    industry: str = Field(min_length=1, max_length=64)
    location: str = Field(min_length=1, max_length=120)
    service_offered: str = Field(min_length=2, max_length=300)
    ideal_customer: str = Field(min_length=2, max_length=300)
    force_demo: bool = False


class SearchAcceptedResponse(BaseModel):
    search_id: str
    status: SearchStatus
    stream_url: str


class AgentEvent(BaseModel):
    id: Optional[int] = None
    search_id: str
    agent_name: AgentName
    status: AgentStatus
    message: str
    payload: dict = Field(default_factory=dict)
    created_at: str


class LeadSummary(BaseModel):
    id: str
    search_id: str
    name: str
    industry: str
    location: str
    address: str
    website: str
    phone: str
    email: str
    source_name: str
    source_url: str
    data_mode: DataMode
    observed_size: str
    score_total: int = Field(ge=0, le=100)
    score_tier: ScoreTier
    analysis_source: ContentSource
    pipeline_stage: PipelineStage
    created_at: str


class LeadDetail(LeadSummary):
    score_receipt: list[ScoreReceiptItem] = Field(default_factory=list)
    analysis_summary: str = "Not available"
    opportunities: list[OpportunityItem] = Field(default_factory=list)
    missing_fields: list[str] = Field(default_factory=list)
    raw_tags: dict = Field(default_factory=dict)
    drafts: list[OutreachDraft] = Field(default_factory=list)


class LeadsListResponse(BaseModel):
    items: list[LeadSummary]
    total: int


class UpdateStageRequest(BaseModel):
    pipeline_stage: PipelineStage


class VerifyLeadRequest(BaseModel):
    criterion: Literal[
        "evidence_of_need",
        "customer_profile_fit",
    ] = "evidence_of_need"

    confirmed: bool = True
    note: str = Field(min_length=1, max_length=500)
    evidence_url: str = Field(default="Not available", max_length=500)

    @field_validator("note")
    @classmethod
    def validate_note(cls, value: str) -> str:
        cleaned = value.strip()

        if not cleaned:
            raise ValueError("Verification note cannot be empty.")

        return cleaned

    @field_validator("evidence_url")
    @classmethod
    def clean_evidence_url(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned or cleaned == "Not available":
            return "Not available"
        from urllib.parse import urlparse

        parsed = urlparse(cleaned)
        if parsed.scheme in ("http", "https") and parsed.netloc:
            return cleaned
        raise ValueError("evidence_url must be http, https, or 'Not available'.")


class SearchSummary(BaseModel):
    id: str
    industry: str
    requested_location: str
    actual_data_location: str
    location_resolution: str
    service_offered: str
    ideal_customer: str
    data_mode: DataMode
    source_attribution: str
    fallback_reason: Optional[str] = None
    fallback_notice: Optional[str] = None
    total_leads: int
    status: SearchStatus
    created_at: str


class SearchDetailResponse(SearchSummary):
    agent_events: list[AgentEvent] = Field(default_factory=list)
    leads: list[LeadSummary] = Field(default_factory=list)
