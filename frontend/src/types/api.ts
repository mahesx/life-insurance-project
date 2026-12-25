export interface HealthStatus {
  status: string
  app: string
  environment: string
  database: { connected: boolean; dialect: string; mode: string; error?: string }
  llm_provider: string
  gemini_configured: boolean
  openai_configured: boolean
  ocr: { available: boolean; binary_path: string | null; python_binding: boolean }
  timestamp: string
}

export interface DashboardSummary {
  counts: {
    registered_payers: number
    registered_sources: number
    ingested_documents: number
    processed_policies: number
    pending_human_reviews: number
    detected_variations: number
    payment_integrity_risk_indicators: number
    ambiguity_findings: number
    unread_notifications: number
  }
  coverage_distribution: { name: string; value: number }[]
  risk_severity_distribution: { name: string; value: number }[]
  validation_status: string
  recent_updates: {
    document_id: number
    title: string
    payer_name: string
    payer_type: string
    policy_identifier: string | null
    version_number: number
    status: string
    is_sample: boolean
    updated_at: string
  }[]
  recent_ingestion_logs: {
    id: number
    action_type: string
    target: string
    status: string
    bytes_processed: number
    error_message: string | null
    created_at: string
  }[]
  data_integrity_note: string
}

export interface Payer {
  id: number
  code: string
  name: string
  payer_type: 'commercial' | 'medicare'
  website_url: string | null
  description: string | null
  is_active: boolean
  document_count: number
  source_count: number
}

export interface SourceRecord {
  id: number
  payer_id: number
  payer_name: string
  payer_type: string
  name: string
  base_url: string
  source_type: string
  policy_category: string | null
  refresh_interval_hours: number
  respect_robots_txt: boolean
  is_active: boolean
  last_checked_at: string | null
  last_status: string | null
  notes: string | null
}

export interface DocumentListItem {
  id: number
  title: string
  payer_id: number
  payer_name: string
  payer_code: string
  payer_type: string
  policy_identifier: string | null
  policy_category: string | null
  source_url: string | null
  content_type: string
  is_sample: boolean
  current_version_number: number
  version_label: string | null
  effective_date: string | null
  page_count: number
  sha256_hash: string | null
  status: string
  coverage_decision: string
  prior_authorization_required: string | null
  extraction_id: number | null
  extraction_method: string | null
  extraction_confidence: number | null
  human_review_status: string
  updated_at: string
}

export interface EvidenceItem {
  id: number
  field_name: string
  page_number: number | null
  section_heading: string | null
  exact_text: string
  source_url: string | null
  is_verified_in_source: boolean
  is_interpretation: boolean
  review_status: string
}

export interface ServiceMapping {
  id: number
  service_id: number
  service_name: string
  service_code: string
  original_payer_terminology: string | null
  matching_reason: string
  match_confidence: number
  matched_codes: string[]
  approval_status: string
}

export interface DocumentDetail {
  document: {
    id: number
    title: string
    payer_id: number
    payer_name: string
    payer_type: string
    policy_identifier: string | null
    policy_category: string | null
    source_url: string | null
    content_type: string
    is_sample: boolean
    status: string
    created_at: string
    updated_at: string
  }
  versions: {
    id: number
    version_number: number
    version_label: string | null
    sha256_hash: string
    original_filename: string
    file_size_bytes: number
    page_count: number
    table_count: number
    ocr_used: boolean
    ocr_status: string
    effective_date: string | null
    publication_date: string | null
    retrieved_at: string
    is_current: boolean
  }[]
  selected_version_id: number | null
  pages: {
    page_number: number
    section_headings: string[]
    text: string
    tables: string[][][]
    ocr_applied: boolean
  }[]
  extraction: {
    id: number
    payer_name: string | null
    policy_title: string | null
    policy_id: string | null
    policy_version_label: string | null
    publication_date: string | null
    effective_date: string | null
    last_updated_date: string | null
    medical_service_name: string | null
    procedure_code_references: string[]
    diagnosis_code_references: string[]
    coverage_decision: string
    clinical_criteria: string[]
    prior_authorization_required: string | null
    frequency_limitations: string | null
    age_restrictions: string | null
    exclusions: string[]
    documentation_requirements: string[]
    billing_rules: string[]
    modifier_rules: string[]
    reimbursement_statements: string[]
    ai_interpretation: string | null
    extraction_method: string
    schema_valid: boolean
    extraction_confidence: number
    human_review_status: string
    flagged_uncertain_fields: string[]
    evidence: EvidenceItem[]
    service_mappings: ServiceMapping[]
  } | null
  changes: PolicyChange[]
  review_history: { id: number; action: string; reviewer: string; comment: string | null; created_at: string }[]
}

export interface NormalizedService {
  id: number
  code: string
  canonical_name: string
  category: string
  description: string | null
  synonyms: string[]
  reference_procedure_codes: string[]
  reference_diagnosis_codes: string[]
  mapped_policy_count: number
}

export interface VariationItem {
  id: number
  service_id: number | null
  title: string
  payers_involved: string[]
  difference_category: string
  description: string
  evidence_refs: {
    payer_name?: string
    document_id?: number
    policy_id?: string | null
    page_number?: number | null
    section_heading?: string | null
    exact_text?: string | null
  }[]
  confidence: number
  operational_significance: string
  is_medicare_divergence: boolean
  human_review_status: string
  created_at: string
}

export interface RiskItem {
  id: number
  finding_type: string
  risk_category: string
  severity: string
  title: string
  description: string
  payer_name: string | null
  service_name: string | null
  extraction_id: number | null
  relevant_rules: string[]
  exact_evidence: { field_name?: string; page_number?: number | null; section_heading?: string | null; exact_text?: string }[]
  potential_impact: string
  confidence: number
  recommended_review_action: string
  disclaimer: string
  human_review_status: string
  created_at: string
}

export interface PolicyChange {
  id: number
  document_id?: number
  document_title?: string
  payer_name?: string
  from_version?: string
  to_version?: string
  change_category: string
  field_name: string
  previous_rule: string | null
  updated_rule: string | null
  old_evidence: string | null
  new_evidence: string | null
  effective_date: string | null
  potential_impact: string | null
  created_at: string
}

export interface AssistantResponse {
  sufficient_evidence: boolean
  direct_answer: string
  payer_comparison: {
    payer_name: string
    payer_type: string
    policy_title: string
    coverage_decision: string
    prior_authorization_required: string | null
    review_status: string
    document_id: number
  }[]
  explanation: string
  exact_evidence: {
    evidence_id: number
    payer_name: string
    field_name: string
    exact_text: string
    page_number: number | null
    section_heading: string | null
    is_verified_in_source: boolean
  }[]
  citations: {
    document_id: number
    policy_title: string
    policy_id: string | null
    version_label: string
    page_number: number | null
    section_heading: string | null
    source_url: string | null
  }[]
  confidence: number
  review_status: string
  facts_vs_interpretation: { facts: string[]; ai_interpretation: string }
  assistant_mode: string
}

export interface ValidationMetrics {
  status: string
  validated_policies_count: number
  total_labelled_fields: number
  recommended_min_policies: number
  extraction_precision: number | null
  extraction_recall: number | null
  field_level_f1: number | null
  citation_accuracy: number | null
  by_field: {
    field_name: string
    labelled_count: number
    precision: number | null
    recall: number | null
    f1: number | null
  }[]
  note: string
}

export interface NotificationItem {
  id: number
  category: string
  severity: string
  title: string
  message: string
  entity_type: string | null
  entity_id: number | null
  is_read: boolean
  created_at: string
}

export interface IngestionLogItem {
  id: number
  source_id: number | null
  document_id: number | null
  action_type: string
  target_url_or_file: string
  status: string
  http_status: number | null
  retry_count: number
  bytes_processed: number
  sha256_hash: string | null
  error_message: string | null
  created_at: string
}
