from datetime import datetime
from enum import Enum
from typing import Any
from pydantic import BaseModel, ConfigDict, Field


class CoverageDecision(str, Enum):
    COVERED = "Covered"
    NOT_COVERED = "Not Covered"
    CONDITIONALLY_COVERED = "Conditionally Covered"
    NOT_ADDRESSED = "Not Addressed"
    UNABLE_TO_DETERMINE = "Unable to Determine"


class EvidenceSnippet(BaseModel):
    field_name: str
    page_number: int | None = None
    section_heading: str | None = None
    exact_text: str
    is_interpretation: bool = False


class PolicyExtractionPayload(BaseModel):
    """Strict schema validated for every AI or fallback policy extraction."""

    payer_name: str | None = None
    policy_title: str | None = None
    policy_id: str | None = None
    policy_version: str | None = None
    publication_date: str | None = None
    effective_date: str | None = None
    last_updated_date: str | None = None
    medical_service_name: str | None = None
    # Note: Store code references only (e.g., "95810", "G47.33"); never licensed CPT descriptions.
    procedure_code_references: list[str] | None = None
    diagnosis_code_references: list[str] | None = None
    coverage_decision: CoverageDecision = CoverageDecision.UNABLE_TO_DETERMINE
    clinical_criteria: list[str] | None = None
    prior_authorization_required: str | None = None
    frequency_limitations: str | None = None
    age_restrictions: str | None = None
    exclusions: list[str] | None = None
    documentation_requirements: list[str] | None = None
    billing_rules: list[str] | None = None
    modifier_rules: list[str] | None = None
    reimbursement_statements: list[str] | None = None
    ai_interpretation: str | None = None
    evidence: list[EvidenceSnippet] = Field(default_factory=list)
    extraction_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    flagged_uncertain_fields: list[str] = Field(default_factory=list)


# ---- Request/Response DTOs ----

class PayerCreate(BaseModel):
    code: str = Field(..., min_length=2, max_length=40)
    name: str = Field(..., min_length=2, max_length=160)
    payer_type: str = Field(default="commercial", pattern="^(commercial|medicare)$")
    website_url: str | None = None
    description: str | None = None


class SourceCreate(BaseModel):
    payer_id: int
    name: str = Field(..., min_length=2, max_length=200)
    base_url: str = Field(..., min_length=8, max_length=1000)
    source_type: str = Field(default="html", pattern="^(pdf|html|index|cms_api)$")
    policy_category: str | None = None
    refresh_interval_hours: int = Field(default=168, ge=1, le=8760)
    respect_robots_txt: bool = True
    notes: str | None = None


class SourceUpdate(BaseModel):
    is_active: bool | None = None
    refresh_interval_hours: int | None = Field(default=None, ge=1, le=8760)
    notes: str | None = None


class UrlIngestRequest(BaseModel):
    url: str = Field(..., min_length=8, max_length=1000)
    payer_id: int
    source_id: int | None = None
    title: str | None = None
    policy_identifier: str | None = None
    policy_category: str | None = None
    run_extraction: bool = True
    is_sample: bool = False


class ExtractionReviewRequest(BaseModel):
    human_review_status: str = Field(..., pattern="^(pending_review|approved|needs_correction|rejected)$")
    reviewer: str = Field(default="local_analyst", min_length=1, max_length=120)
    comment: str | None = None
    field_updates: dict[str, Any] | None = None


class MappingReviewRequest(BaseModel):
    approval_status: str = Field(..., pattern="^(approved|rejected|suggested)$")
    reviewer: str = Field(default="local_analyst", min_length=1, max_length=120)
    comment: str | None = None


class FindingReviewRequest(BaseModel):
    human_review_status: str = Field(..., pattern="^(pending_review|approved|dismissed|needs_follow_up)$")
    reviewer: str = Field(default="local_analyst", min_length=1, max_length=120)
    comment: str | None = None


class ServiceCreate(BaseModel):
    code: str = Field(..., min_length=2, max_length=64)
    canonical_name: str = Field(..., min_length=2, max_length=200)
    category: str = Field(..., min_length=2, max_length=120)
    description: str | None = None
    synonyms: list[str] = Field(default_factory=list)
    reference_procedure_codes: list[str] = Field(default_factory=list)
    reference_diagnosis_codes: list[str] = Field(default_factory=list)


class AssistantQuestionRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=1200)
    service_id: int | None = None
    payer_ids: list[int] | None = None


class ValidationRecordCreate(BaseModel):
    extraction_id: int
    field_name: str = Field(..., min_length=2, max_length=120)
    ground_truth_value: str | None = None
    ai_value: str | None = None
    is_correct: bool
    citation_accurate: bool | None = None
    reviewer_name: str = Field(default="analyst", min_length=1, max_length=120)
    notes: str | None = None


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    ok: bool = True
    message: str
    timestamp: datetime | None = None
