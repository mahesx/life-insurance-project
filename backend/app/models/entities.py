from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# 1. payers
class Payer(Base):
    __tablename__ = "payers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    payer_type: Mapped[str] = mapped_column(String(32), nullable=False, default="commercial")  # commercial | medicare
    website_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    sources: Mapped[list["Source"]] = relationship(back_populates="payer", cascade="all, delete-orphan")
    documents: Mapped[list["Document"]] = relationship(back_populates="payer")


# 2. sources
class Source(Base):
    __tablename__ = "sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    payer_id: Mapped[int] = mapped_column(ForeignKey("payers.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    base_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False, default="html")  # pdf | html | index | cms_api
    policy_category: Mapped[str | None] = mapped_column(String(120), nullable=True)
    refresh_interval_hours: Mapped[int] = mapped_column(Integer, default=168, nullable=False)
    respect_robots_txt: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_status: Mapped[str | None] = mapped_column(String(64), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    payer: Mapped["Payer"] = relationship(back_populates="sources")
    documents: Mapped[list["Document"]] = relationship(back_populates="source")
    ingestion_logs: Mapped[list["IngestionLog"]] = relationship(back_populates="source")


# 3. documents
class Document(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    payer_id: Mapped[int] = mapped_column(ForeignKey("payers.id", ondelete="RESTRICT"), nullable=False, index=True)
    source_id: Mapped[int | None] = mapped_column(ForeignKey("sources.id", ondelete="SET NULL"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    policy_identifier: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    policy_category: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    source_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    content_type: Mapped[str] = mapped_column(String(64), nullable=False, default="application/pdf")
    is_sample: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    current_version_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="ingested", nullable=False)  # ingested | processed | review_pending | archived | failed
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    payer: Mapped["Payer"] = relationship(back_populates="documents")
    source: Mapped["Source | None"] = relationship(back_populates="documents")
    versions: Mapped[list["PolicyVersion"]] = relationship(
        back_populates="document",
        order_by="PolicyVersion.version_number.desc()",
        cascade="all, delete-orphan",
    )


# 4. policy_versions (immutable historical snapshots)
class PolicyVersion(Base):
    __tablename__ = "policy_versions"
    __table_args__ = (
        UniqueConstraint("document_id", "version_number", name="uq_document_version_number"),
        Index("ix_policy_versions_sha256", "sha256_hash"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    version_label: Mapped[str | None] = mapped_column(String(64), nullable=True)
    sha256_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(300), nullable=False)
    storage_path: Mapped[str] = mapped_column(String(600), nullable=False)
    extracted_text_path: Mapped[str | None] = mapped_column(String(600), nullable=True)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    page_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    table_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ocr_used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    ocr_status: Mapped[str] = mapped_column(String(64), default="not_needed", nullable=False)
    publication_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    effective_date: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    last_updated_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    document: Mapped["Document"] = relationship(back_populates="versions")
    extractions: Mapped[list["PolicyExtraction"]] = relationship(
        back_populates="policy_version", cascade="all, delete-orphan"
    )


# 5. policy_extractions
class PolicyExtraction(Base):
    __tablename__ = "policy_extractions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    policy_version_id: Mapped[int] = mapped_column(
        ForeignKey("policy_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    payer_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    policy_title: Mapped[str | None] = mapped_column(String(300), nullable=True)
    policy_id: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    policy_version_label: Mapped[str | None] = mapped_column(String(80), nullable=True)
    publication_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    effective_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    last_updated_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    medical_service_name: Mapped[str | None] = mapped_column(String(240), nullable=True, index=True)
    procedure_code_references: Mapped[list | None] = mapped_column(JSON, nullable=True)
    diagnosis_code_references: Mapped[list | None] = mapped_column(JSON, nullable=True)
    coverage_decision: Mapped[str] = mapped_column(
        String(64), nullable=False, default="Unable to Determine", index=True
    )  # Covered | Not Covered | Conditionally Covered | Not Addressed | Unable to Determine
    clinical_criteria: Mapped[list | None] = mapped_column(JSON, nullable=True)
    prior_authorization_required: Mapped[str | None] = mapped_column(String(64), nullable=True)
    frequency_limitations: Mapped[str | None] = mapped_column(Text, nullable=True)
    age_restrictions: Mapped[str | None] = mapped_column(Text, nullable=True)
    exclusions: Mapped[list | None] = mapped_column(JSON, nullable=True)
    documentation_requirements: Mapped[list | None] = mapped_column(JSON, nullable=True)
    billing_rules: Mapped[list | None] = mapped_column(JSON, nullable=True)
    modifier_rules: Mapped[list | None] = mapped_column(JSON, nullable=True)
    reimbursement_statements: Mapped[list | None] = mapped_column(JSON, nullable=True)
    ai_interpretation: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_structured_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    extraction_method: Mapped[str] = mapped_column(
        String(64), nullable=False, default="deterministic_fallback"
    )  # llm_gemini | llm_openai | deterministic_fallback
    schema_valid: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    extraction_confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    human_review_status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="pending_review", index=True
    )  # pending_review | approved | needs_correction | rejected
    flagged_uncertain_fields: Mapped[list | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    policy_version: Mapped["PolicyVersion"] = relationship(back_populates="extractions")
    evidence_items: Mapped[list["Evidence"]] = relationship(
        back_populates="extraction", cascade="all, delete-orphan"
    )
    service_mappings: Mapped[list["PolicyServiceMapping"]] = relationship(
        back_populates="extraction", cascade="all, delete-orphan"
    )


# 6. services (normalized medical service catalog)
class Service(Base):
    __tablename__ = "services"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    canonical_name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    synonyms: Mapped[list | None] = mapped_column(JSON, nullable=True)
    reference_procedure_codes: Mapped[list | None] = mapped_column(JSON, nullable=True)
    reference_diagnosis_codes: Mapped[list | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    mappings: Mapped[list["PolicyServiceMapping"]] = relationship(back_populates="service")


# 7. policy_service_mappings
class PolicyServiceMapping(Base):
    __tablename__ = "policy_service_mappings"
    __table_args__ = (
        UniqueConstraint("extraction_id", "service_id", name="uq_extraction_service_mapping"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    extraction_id: Mapped[int] = mapped_column(
        ForeignKey("policy_extractions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    service_id: Mapped[int] = mapped_column(
        ForeignKey("services.id", ondelete="CASCADE"), nullable=False, index=True
    )
    original_payer_terminology: Mapped[str | None] = mapped_column(String(300), nullable=True)
    matching_reason: Mapped[str] = mapped_column(Text, nullable=False)
    match_confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    matched_codes: Mapped[list | None] = mapped_column(JSON, nullable=True)
    approval_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="suggested", index=True
    )  # suggested | approved | rejected
    reviewed_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    extraction: Mapped["PolicyExtraction"] = relationship(back_populates="service_mappings")
    service: Mapped["Service"] = relationship(back_populates="mappings")


# 8. evidence (exact source traceability)
class Evidence(Base):
    __tablename__ = "evidence"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    extraction_id: Mapped[int] = mapped_column(
        ForeignKey("policy_extractions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    field_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    section_heading: Mapped[str | None] = mapped_column(String(300), nullable=True)
    exact_text: Mapped[str] = mapped_column(Text, nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    is_verified_in_source: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_interpretation: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    review_status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)  # pending | approved | rejected
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    extraction: Mapped["PolicyExtraction"] = relationship(back_populates="evidence_items")


# 9. variations (policy conflicts & cross-payer differences)
class Variation(Base):
    __tablename__ = "variations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    service_id: Mapped[int | None] = mapped_column(ForeignKey("services.id", ondelete="SET NULL"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    payers_involved: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    difference_category: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_refs: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    operational_significance: Mapped[str] = mapped_column(String(32), nullable=False, default="medium")  # high | medium | low
    is_medicare_divergence: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    human_review_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending_review", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


# 10. risk_findings (potential payment integrity risk indicators & ambiguity findings)
class RiskFinding(Base):
    __tablename__ = "risk_findings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    finding_type: Mapped[str] = mapped_column(
        String(40), nullable=False, default="payment_integrity", index=True
    )  # payment_integrity | ambiguity
    risk_category: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(
        String(24), nullable=False, default="Medium", index=True
    )  # Critical | High | Medium | Low | Informational
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    payer_id: Mapped[int | None] = mapped_column(ForeignKey("payers.id", ondelete="SET NULL"), nullable=True, index=True)
    service_id: Mapped[int | None] = mapped_column(ForeignKey("services.id", ondelete="SET NULL"), nullable=True, index=True)
    extraction_id: Mapped[int | None] = mapped_column(
        ForeignKey("policy_extractions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    relevant_rules: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    exact_evidence: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    potential_impact: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    recommended_review_action: Mapped[str] = mapped_column(Text, nullable=False)
    disclaimer: Mapped[str] = mapped_column(
        Text,
        nullable=False,
        default="Potential policy-based risk indicator only; does not assert improper claims or overpayments without claim-level data.",
    )
    human_review_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending_review", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


# 11. policy_changes (version-to-version diffs)
class PolicyChange(Base):
    __tablename__ = "policy_changes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    from_version_id: Mapped[int] = mapped_column(
        ForeignKey("policy_versions.id", ondelete="CASCADE"), nullable=False
    )
    to_version_id: Mapped[int] = mapped_column(
        ForeignKey("policy_versions.id", ondelete="CASCADE"), nullable=False
    )
    change_category: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    field_name: Mapped[str] = mapped_column(String(120), nullable=False)
    previous_rule: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_rule: Mapped[str | None] = mapped_column(Text, nullable=True)
    old_evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    new_evidence: Mapped[str | None] = mapped_column(Text, nullable=True)
    effective_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    potential_impact: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


# 12. validation_records (human-labelled ground truth)
class ValidationRecord(Base):
    __tablename__ = "validation_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    extraction_id: Mapped[int] = mapped_column(
        ForeignKey("policy_extractions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    field_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    ai_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    ground_truth_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_correct: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    citation_accurate: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    reviewer_name: Mapped[str] = mapped_column(String(120), nullable=False, default="analyst")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


# 13. review_actions (append-only human review audit trail)
class ReviewAction(Base):
    __tablename__ = "review_actions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    entity_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(40), nullable=False)  # approved | rejected | edited | flagged
    reviewer: Mapped[str] = mapped_column(String(120), nullable=False, default="local_analyst")
    previous_value: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    new_value: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


# 14. ingestion_logs
class IngestionLog(Base):
    __tablename__ = "ingestion_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    source_id: Mapped[int | None] = mapped_column(ForeignKey("sources.id", ondelete="SET NULL"), nullable=True, index=True)
    document_id: Mapped[int | None] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"), nullable=True, index=True)
    action_type: Mapped[str] = mapped_column(String(40), nullable=False)  # upload | url_fetch | reprocess
    target_url_or_file: Mapped[str] = mapped_column(String(1000), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # success | duplicate | failed | skipped_robots
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    bytes_processed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sha256_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    source: Mapped["Source | None"] = relationship(back_populates="ingestion_logs")


# 15. notifications
class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    category: Mapped[str] = mapped_column(
        String(48), nullable=False, index=True
    )  # new_policy | policy_updated | variation_detected | risk_identified | review_pending | ingestion_failure
    severity: Mapped[str] = mapped_column(String(24), nullable=False, default="info")
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    entity_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


# 16. users
class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    email: Mapped[str] = mapped_column(String(200), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="analyst")  # analyst | reviewer | admin
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
