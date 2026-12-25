"""Initial schema — all 16 normalized Payer Intelligence AI tables.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-25
"""
from alembic import op
import sqlalchemy as sa


revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "payers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(40), nullable=False, unique=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("payer_type", sa.String(32), nullable=False, server_default="commercial"),
        sa.Column("website_url", sa.String(500), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_payers_code", "payers", ["code"])

    op.create_table(
        "services",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(64), nullable=False, unique=True),
        sa.Column("canonical_name", sa.String(200), nullable=False),
        sa.Column("category", sa.String(120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("synonyms", sa.JSON(), nullable=True),
        sa.Column("reference_procedure_codes", sa.JSON(), nullable=True),
        sa.Column("reference_diagnosis_codes", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_services_code", "services", ["code"])
    op.create_index("ix_services_category", "services", ["category"])

    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email", sa.String(200), nullable=False, unique=True),
        sa.Column("full_name", sa.String(160), nullable=False),
        sa.Column("role", sa.String(32), nullable=False, server_default="analyst"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "sources",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("payer_id", sa.Integer(), sa.ForeignKey("payers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("base_url", sa.String(1000), nullable=False),
        sa.Column("source_type", sa.String(32), nullable=False, server_default="html"),
        sa.Column("policy_category", sa.String(120), nullable=True),
        sa.Column("refresh_interval_hours", sa.Integer(), nullable=False, server_default="168"),
        sa.Column("respect_robots_txt", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_status", sa.String(64), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_sources_payer_id", "sources", ["payer_id"])

    op.create_table(
        "documents",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("payer_id", sa.Integer(), sa.ForeignKey("payers.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("source_id", sa.Integer(), sa.ForeignKey("sources.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("policy_identifier", sa.String(120), nullable=True),
        sa.Column("policy_category", sa.String(120), nullable=True),
        sa.Column("source_url", sa.String(1000), nullable=True),
        sa.Column("content_type", sa.String(64), nullable=False, server_default="application/pdf"),
        sa.Column("is_sample", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("current_version_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(40), nullable=False, server_default="ingested"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_documents_payer_id", "documents", ["payer_id"])
    op.create_index("ix_documents_policy_identifier", "documents", ["policy_identifier"])
    op.create_index("ix_documents_policy_category", "documents", ["policy_category"])

    op.create_table(
        "policy_versions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("document_id", sa.Integer(), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("version_label", sa.String(64), nullable=True),
        sa.Column("sha256_hash", sa.String(64), nullable=False),
        sa.Column("original_filename", sa.String(300), nullable=False),
        sa.Column("storage_path", sa.String(600), nullable=False),
        sa.Column("extracted_text_path", sa.String(600), nullable=True),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("page_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("table_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("ocr_used", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("ocr_status", sa.String(64), nullable=False, server_default="not_needed"),
        sa.Column("publication_date", sa.String(32), nullable=True),
        sa.Column("effective_date", sa.String(32), nullable=True),
        sa.Column("last_updated_date", sa.String(32), nullable=True),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_current", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.UniqueConstraint("document_id", "version_number", name="uq_document_version_number"),
    )
    op.create_index("ix_policy_versions_document_id", "policy_versions", ["document_id"])
    op.create_index("ix_policy_versions_sha256", "policy_versions", ["sha256_hash"])
    op.create_index("ix_policy_versions_effective_date", "policy_versions", ["effective_date"])

    op.create_table(
        "policy_extractions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("policy_version_id", sa.Integer(), sa.ForeignKey("policy_versions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("payer_name", sa.String(160), nullable=True),
        sa.Column("policy_title", sa.String(300), nullable=True),
        sa.Column("policy_id", sa.String(120), nullable=True),
        sa.Column("policy_version_label", sa.String(80), nullable=True),
        sa.Column("publication_date", sa.String(32), nullable=True),
        sa.Column("effective_date", sa.String(32), nullable=True),
        sa.Column("last_updated_date", sa.String(32), nullable=True),
        sa.Column("medical_service_name", sa.String(240), nullable=True),
        sa.Column("procedure_code_references", sa.JSON(), nullable=True),
        sa.Column("diagnosis_code_references", sa.JSON(), nullable=True),
        sa.Column("coverage_decision", sa.String(64), nullable=False, server_default="Unable to Determine"),
        sa.Column("clinical_criteria", sa.JSON(), nullable=True),
        sa.Column("prior_authorization_required", sa.String(64), nullable=True),
        sa.Column("frequency_limitations", sa.Text(), nullable=True),
        sa.Column("age_restrictions", sa.Text(), nullable=True),
        sa.Column("exclusions", sa.JSON(), nullable=True),
        sa.Column("documentation_requirements", sa.JSON(), nullable=True),
        sa.Column("billing_rules", sa.JSON(), nullable=True),
        sa.Column("modifier_rules", sa.JSON(), nullable=True),
        sa.Column("reimbursement_statements", sa.JSON(), nullable=True),
        sa.Column("ai_interpretation", sa.Text(), nullable=True),
        sa.Column("raw_structured_json", sa.JSON(), nullable=False),
        sa.Column("extraction_method", sa.String(64), nullable=False, server_default="deterministic_fallback"),
        sa.Column("schema_valid", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("extraction_confidence", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("human_review_status", sa.String(40), nullable=False, server_default="pending_review"),
        sa.Column("flagged_uncertain_fields", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_policy_extractions_version_id", "policy_extractions", ["policy_version_id"])
    op.create_index("ix_policy_extractions_coverage", "policy_extractions", ["coverage_decision"])
    op.create_index("ix_policy_extractions_review", "policy_extractions", ["human_review_status"])

    op.create_table(
        "policy_service_mappings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("extraction_id", sa.Integer(), sa.ForeignKey("policy_extractions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("service_id", sa.Integer(), sa.ForeignKey("services.id", ondelete="CASCADE"), nullable=False),
        sa.Column("original_payer_terminology", sa.String(300), nullable=True),
        sa.Column("matching_reason", sa.Text(), nullable=False),
        sa.Column("match_confidence", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("matched_codes", sa.JSON(), nullable=True),
        sa.Column("approval_status", sa.String(32), nullable=False, server_default="suggested"),
        sa.Column("reviewed_by", sa.String(120), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("extraction_id", "service_id", name="uq_extraction_service_mapping"),
    )

    op.create_table(
        "evidence",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("extraction_id", sa.Integer(), sa.ForeignKey("policy_extractions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("field_name", sa.String(120), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=True),
        sa.Column("section_heading", sa.String(300), nullable=True),
        sa.Column("exact_text", sa.Text(), nullable=False),
        sa.Column("source_url", sa.String(1000), nullable=True),
        sa.Column("is_verified_in_source", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_interpretation", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("review_status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_evidence_extraction_id", "evidence", ["extraction_id"])
    op.create_index("ix_evidence_field_name", "evidence", ["field_name"])

    op.create_table(
        "variations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("service_id", sa.Integer(), sa.ForeignKey("services.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("payers_involved", sa.JSON(), nullable=False),
        sa.Column("difference_category", sa.String(80), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("evidence_refs", sa.JSON(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("operational_significance", sa.String(32), nullable=False, server_default="medium"),
        sa.Column("is_medicare_divergence", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("human_review_status", sa.String(32), nullable=False, server_default="pending_review"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "risk_findings",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("finding_type", sa.String(40), nullable=False, server_default="payment_integrity"),
        sa.Column("risk_category", sa.String(100), nullable=False),
        sa.Column("severity", sa.String(24), nullable=False, server_default="Medium"),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("payer_id", sa.Integer(), sa.ForeignKey("payers.id", ondelete="SET NULL"), nullable=True),
        sa.Column("service_id", sa.Integer(), sa.ForeignKey("services.id", ondelete="SET NULL"), nullable=True),
        sa.Column("extraction_id", sa.Integer(), sa.ForeignKey("policy_extractions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("relevant_rules", sa.JSON(), nullable=False),
        sa.Column("exact_evidence", sa.JSON(), nullable=False),
        sa.Column("potential_impact", sa.Text(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("recommended_review_action", sa.Text(), nullable=False),
        sa.Column("disclaimer", sa.Text(), nullable=False),
        sa.Column("human_review_status", sa.String(32), nullable=False, server_default="pending_review"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_risk_findings_type", "risk_findings", ["finding_type"])
    op.create_index("ix_risk_findings_severity", "risk_findings", ["severity"])

    op.create_table(
        "policy_changes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("document_id", sa.Integer(), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("from_version_id", sa.Integer(), sa.ForeignKey("policy_versions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("to_version_id", sa.Integer(), sa.ForeignKey("policy_versions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("change_category", sa.String(80), nullable=False),
        sa.Column("field_name", sa.String(120), nullable=False),
        sa.Column("previous_rule", sa.Text(), nullable=True),
        sa.Column("updated_rule", sa.Text(), nullable=True),
        sa.Column("old_evidence", sa.Text(), nullable=True),
        sa.Column("new_evidence", sa.Text(), nullable=True),
        sa.Column("effective_date", sa.String(32), nullable=True),
        sa.Column("potential_impact", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "validation_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("extraction_id", sa.Integer(), sa.ForeignKey("policy_extractions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("field_name", sa.String(120), nullable=False),
        sa.Column("ai_value", sa.Text(), nullable=True),
        sa.Column("ground_truth_value", sa.Text(), nullable=True),
        sa.Column("is_correct", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("citation_accurate", sa.Boolean(), nullable=True),
        sa.Column("reviewer_name", sa.String(120), nullable=False, server_default="analyst"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "review_actions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("entity_type", sa.String(64), nullable=False),
        sa.Column("entity_id", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column("reviewer", sa.String(120), nullable=False, server_default="local_analyst"),
        sa.Column("previous_value", sa.JSON(), nullable=True),
        sa.Column("new_value", sa.JSON(), nullable=True),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_review_actions_entity", "review_actions", ["entity_type", "entity_id"])

    op.create_table(
        "ingestion_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source_id", sa.Integer(), sa.ForeignKey("sources.id", ondelete="SET NULL"), nullable=True),
        sa.Column("document_id", sa.Integer(), sa.ForeignKey("documents.id", ondelete="SET NULL"), nullable=True),
        sa.Column("action_type", sa.String(40), nullable=False),
        sa.Column("target_url_or_file", sa.String(1000), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("http_status", sa.Integer(), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("bytes_processed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("sha256_hash", sa.String(64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("category", sa.String(48), nullable=False),
        sa.Column("severity", sa.String(24), nullable=False, server_default="info"),
        sa.Column("title", sa.String(240), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("entity_type", sa.String(64), nullable=True),
        sa.Column("entity_id", sa.Integer(), nullable=True),
        sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    for tbl in [
        "notifications",
        "ingestion_logs",
        "review_actions",
        "validation_records",
        "policy_changes",
        "risk_findings",
        "variations",
        "evidence",
        "policy_service_mappings",
        "policy_extractions",
        "policy_versions",
        "documents",
        "sources",
        "users",
        "services",
        "payers",
    ]:
        op.drop_table(tbl)
