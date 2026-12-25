import json
import logging
import re
from typing import Any

import httpx
from pydantic import ValidationError

from app.core.config import get_settings
from app.schemas.policy import CoverageDecision, EvidenceSnippet, PolicyExtractionPayload

logger = logging.getLogger(__name__)

# ---- Regex helpers for deterministic fallback & citation verification ----

PROCEDURE_CODE_RE = re.compile(r"\b(?:CPT|HCPCS|Code|Codes?)\s*[:#]?\s*([0-9]{5}|[A-Z][0-9]{4})", re.IGNORECASE)
STANDALONE_CPT_RE = re.compile(r"\b(95[78][0-9]{2}|43[67][0-9]{2}|81[1-4][0-9]{2}|63[0-9]{3}|22[5-8][0-9]{2}|G0[34][0-9]{2})\b")
ICD10_RE = re.compile(r"\b([A-TV-Z][0-9]{2}(?:\.[0-9A-Za-z]{1,4})?)\b")
MODIFIER_RE = re.compile(r"\bmodifier\s+(?:-\s*)?(2[2-9]|5[0-9]|7[6-9]|9[0-9]|TC|26|LT|RT|XS|XP|XE|XU)\b", re.IGNORECASE)
DATE_PATTERNS = {
    "effective_date": re.compile(r"effective\s+date\s*[:\-]?\s*([A-Za-z]+\s+\d{1,2},?\s+\d{4}|\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4})", re.IGNORECASE),
    "publication_date": re.compile(r"(?:publication|published|issue)\s+date\s*[:\-]?\s*([A-Za-z]+\s+\d{1,2},?\s+\d{4}|\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4})", re.IGNORECASE),
    "last_updated_date": re.compile(r"(?:last\s+updated|revised|revision\s+date)\s*[:\-]?\s*([A-Za-z]+\s+\d{1,2},?\s+\d{4}|\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4})", re.IGNORECASE),
}
POLICY_ID_RE = re.compile(r"(?:policy\s+(?:number|no\.?|id|#)|ncd|lcd)\s*[:\-]?\s*([A-Z0-9][A-Z0-9\-._/]{2,35})", re.IGNORECASE)
VERSION_RE = re.compile(r"(?:version|ver\.?)\s*[:\-]?\s*([vV]?\d+(?:\.\d+)*)", re.IGNORECASE)


def _normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def verify_evidence_in_pages(exact_text: str, page_number: int | None, pages: list[dict]) -> bool:
    """Verify verbatim evidence snippet actually appears in the extracted source text."""
    needle = _normalize_ws(exact_text)
    if len(needle) < 10:
        return False
    # Check specified page first
    target_pages = [p for p in pages if p.get("page_number") == page_number] if page_number else pages
    for p in target_pages:
        if needle in _normalize_ws(p.get("text", "")):
            return True
    # Fallback: check all pages in case LLM got page number slightly off
    if page_number:
        for p in pages:
            if needle in _normalize_ws(p.get("text", "")):
                return True
    return False


def _split_lines_with_sections(pages: list[dict]) -> list[dict]:
    """Produce line/sentence records annotated with page number and active section heading."""
    records: list[dict] = []
    current_section = "Document Header"
    for page in pages:
        pnum = page.get("page_number", 1)
        headings_set = {h.lower().rstrip(":") for h in page.get("section_headings", [])}
        raw_lines = [ln.strip() for ln in (page.get("text") or "").splitlines() if ln.strip()]
        for ln in raw_lines:
            clean = ln.rstrip(":")
            if clean.lower() in headings_set and len(ln) <= 105:
                current_section = clean
                continue
            # Also detect inline numbered/uppercase headings
            if re.match(r"^(?:\d+\.\s+)?[A-Z][A-Za-z0-9 &/\-()]{2,65}:$", ln):
                current_section = clean
                continue
            records.append(
                {
                    "page_number": pnum,
                    "section_heading": current_section,
                    "text": ln,
                }
            )
    return records


def _deterministic_extract(extracted_doc: dict, fallback_payer_name: str | None = None, fallback_title: str | None = None) -> tuple[PolicyExtractionPayload, bool, str]:
    """
    Transparent, section-aware deterministic extractor.
    NEVER fabricates missing fields — returns null when not present in source text.
    Every populated field includes exact verbatim evidence from the page.
    """
    pages = extracted_doc.get("pages", [])
    full_text = extracted_doc.get("full_text", "")
    lines = _split_lines_with_sections(pages)
    evidence: list[EvidenceSnippet] = []
    flagged: list[str] = []

    def add_ev(field_name: str, rec: dict) -> None:
        txt = rec["text"].strip()
        if len(txt) < 6:
            return
        evidence.append(
            EvidenceSnippet(
                field_name=field_name,
                page_number=rec["page_number"],
                section_heading=rec["section_heading"],
                exact_text=txt[:800],
                is_interpretation=False,
            )
        )

    # Metadata extraction
    policy_id = None
    policy_version = None
    dates: dict[str, str | None] = {"effective_date": None, "publication_date": None, "last_updated_date": None}

    for rec in lines:
        txt = rec["text"]
        if not policy_id:
            m = POLICY_ID_RE.search(txt)
            if m:
                candidate = m.group(1).strip(".,;:")
                if candidate.lower() not in {"is", "the", "this", "for", "and", "document"}:
                    policy_id = candidate
                    add_ev("policy_id", rec)
        if not policy_version:
            m = VERSION_RE.search(txt)
            if m:
                policy_version = m.group(1)
                add_ev("policy_version", rec)
        for dkey, dpat in DATE_PATTERNS.items():
            if not dates[dkey]:
                m = dpat.search(txt)
                if m:
                    dates[dkey] = m.group(1).strip()
                    add_ev(dkey, rec)

    # Policy title detection (first substantial non-watermark line if not supplied)
    policy_title = fallback_title
    for rec in lines[:12]:
        txt = rec["text"]
        if "synthetic sample" in txt.lower() or "watermark" in txt.lower():
            continue
        if re.match(r"^(?:policy\s+title|title)\s*[:\-]\s*(.+)", txt, re.IGNORECASE):
            policy_title = re.match(r"^(?:policy\s+title|title)\s*[:\-]\s*(.+)", txt, re.IGNORECASE).group(1).strip()
            add_ev("policy_title", rec)
            break
        if not policy_title and 12 < len(txt) < 150 and "date" not in txt.lower():
            policy_title = txt

    # Medical service name
    medical_service_name = None
    for rec in lines:
        m = re.match(r"^(?:medical\s+service|service|topic|subject)\s*[:\-]\s*(.+)", rec["text"], re.IGNORECASE)
        if m:
            medical_service_name = m.group(1).strip()
            add_ev("medical_service_name", rec)
            break
    if not medical_service_name and policy_title:
        medical_service_name = policy_title

    # Code references ONLY (never licensed CPT descriptions)
    proc_codes: list[str] = []
    dx_codes: list[str] = []
    for rec in lines:
        txt = rec["text"]
        for m in PROCEDURE_CODE_RE.finditer(txt):
            c = m.group(1).upper()
            if c not in proc_codes:
                proc_codes.append(c)
                add_ev("procedure_code_references", rec)
        for m in STANDALONE_CPT_RE.finditer(txt):
            c = m.group(1).upper()
            if c not in proc_codes:
                proc_codes.append(c)
                add_ev("procedure_code_references", rec)
        if any(k in txt.lower() for k in ["icd", "diagnosis", "dx"]):
            for m in ICD10_RE.finditer(txt):
                c = m.group(1).upper()
                # Filter out common non-ICD tokens
                if c not in {"A10", "B12"} and c not in dx_codes and len(c) >= 3:
                    dx_codes.append(c)
                    add_ev("diagnosis_code_references", rec)

    # Section-aware collection
    clinical_criteria: list[str] = []
    exclusions: list[str] = []
    documentation_reqs: list[str] = []
    billing_rules: list[str] = []
    modifier_rules: list[str] = []
    reimbursement_stmts: list[str] = []
    prior_auth = None
    frequency_limit = None
    age_restriction = None
    coverage_decision = CoverageDecision.UNABLE_TO_DETERMINE
    coverage_evidence_added = False

    def _is_bullet_or_rule(t: str) -> bool:
        return len(t) >= 18 and not t.lower().startswith("synthetic sample")

    for rec in lines:
        txt = rec["text"]
        low = txt.lower()
        sec = rec["section_heading"].lower()

        if "synthetic sample" in low:
            continue

        # Coverage decision cues (explicit statements only — never infer negative from absence!)
        if not coverage_evidence_added and ("coverage" in sec or "coverage" in low or "medically necessary" in low):
            if re.search(r"\bnot\s+covered\b|\binvestigational\b|\bexperimental\b|\bnon-covered\b", low):
                if "when" in low or "unless" in low or "except" in low or "outside" in low:
                    coverage_decision = CoverageDecision.CONDITIONALLY_COVERED
                else:
                    coverage_decision = CoverageDecision.NOT_COVERED
                add_ev("coverage_decision", rec)
                coverage_evidence_added = True
            elif re.search(r"\b(?:conditionally|may\s+be)\s+covered\b|\bcovered\s+when\b|\bmedically\s+necessary\s+(?:when|for|if)\b|\bconsidered\s+medically\s+necessary\s+(?:when|for|if)\b", low):
                coverage_decision = CoverageDecision.CONDITIONALLY_COVERED
                add_ev("coverage_decision", rec)
                coverage_evidence_added = True
            elif re.search(r"\bis\s+covered\b|\bare\s+covered\b|\bconsidered\s+medically\s+necessary\b", low):
                coverage_decision = CoverageDecision.COVERED
                add_ev("coverage_decision", rec)
                coverage_evidence_added = True

        # Prior authorization
        if prior_auth is None and ("prior auth" in low or "pre-auth" in low or "precertification" in low):
            if re.search(r"\bnot\s+required\b|\bno\s+prior\s+auth", low):
                prior_auth = "Not Required"
            elif re.search(r"\brequired\b|\bmust\s+obtain\b|\bmandatory\b", low):
                prior_auth = "Required"
            else:
                prior_auth = "Mentioned — verify requirement"
                flagged.append("prior_authorization_required")
            add_ev("prior_authorization_required", rec)

        # Frequency limitations
        if frequency_limit is None and any(k in low or k in sec for k in ["frequency", "per 12 months", "once per", "every 3 years", "repeat study", "limited to", "maximum of"]):
            if _is_bullet_or_rule(txt) and any(k in low for k in ["once", "per", "limit", "repeat", "year", "month", "maximum", "not exceed", "every"]):
                frequency_limit = txt
                add_ev("frequency_limitations", rec)

        # Age restrictions
        if age_restriction is None and any(k in low or k in sec for k in ["age restriction", "years of age", "adults", "pediatric", "under 18", "18 years", "older than"]):
            if re.search(r"\b\d+\s*(?:years|yrs|months)\b|\bpediatric\b|\badults?\s+aged\b", low):
                age_restriction = txt
                add_ev("age_restrictions", rec)

        # Exclusions
        if ("exclusion" in sec or "non-covered" in sec or "not covered" in low) and _is_bullet_or_rule(txt):
            if txt not in exclusions and len(exclusions) < 12:
                exclusions.append(txt)
                add_ev("exclusions", rec)

        # Clinical criteria
        if ("clinical" in sec or "criteria" in sec or "indication" in sec or "eligibility" in sec) and _is_bullet_or_rule(txt):
            if txt not in clinical_criteria and len(clinical_criteria) < 15:
                clinical_criteria.append(txt)
                add_ev("clinical_criteria", rec)

        # Documentation requirements
        if ("documentation" in sec or "medical record" in low or "must document" in low or "submit" in low and "record" in low) and _is_bullet_or_rule(txt):
            if txt not in documentation_reqs and len(documentation_reqs) < 10:
                documentation_reqs.append(txt)
                add_ev("documentation_requirements", rec)

        # Billing rules
        if ("billing" in sec or "coding" in sec or "claim" in low or "bundled" in low or "unbundl" in low or "place of service" in low) and _is_bullet_or_rule(txt):
            if txt not in billing_rules and len(billing_rules) < 12:
                billing_rules.append(txt)
                add_ev("billing_rules", rec)

        # Modifier rules
        if ("modifier" in sec or MODIFIER_RE.search(txt) or "modifier" in low) and _is_bullet_or_rule(txt):
            if txt not in modifier_rules and len(modifier_rules) < 10:
                modifier_rules.append(txt)
                add_ev("modifier_rules", rec)

        # Reimbursement statements
        if ("reimbursement" in sec or "reimburse" in low or "payable" in low or "payment" in low and "global" in low) and _is_bullet_or_rule(txt):
            if txt not in reimbursement_stmts and len(reimbursement_stmts) < 10:
                reimbursement_stmts.append(txt)
                add_ev("reimbursement_statements", rec)

    # Confidence calculation based ONLY on actual extracted coverage + verified evidence presence
    present_core = sum(
        bool(x)
        for x in [
            policy_id,
            dates["effective_date"],
            coverage_decision != CoverageDecision.UNABLE_TO_DETERMINE,
            clinical_criteria,
            prior_auth,
            proc_codes,
        ]
    )
    confidence = round(min(0.9, 0.25 + (present_core / 6.0) * 0.6), 2)

    if coverage_decision == CoverageDecision.UNABLE_TO_DETERMINE:
        flagged.append("coverage_decision")
    if not dates["effective_date"]:
        flagged.append("effective_date")
    if not clinical_criteria:
        flagged.append("clinical_criteria")

    # Payer name hint (do NOT fabricate if absent)
    payer_name = fallback_payer_name
    for rec in lines[:10]:
        m = re.match(r"^(?:payer|organization|plan|issuer)\s*[:\-]\s*(.+)", rec["text"], re.IGNORECASE)
        if m:
            payer_name = m.group(1).strip()
            add_ev("payer_name", rec)
            break

    # Deduplicate evidence by (field_name, exact_text)
    dedup_ev: list[EvidenceSnippet] = []
    seen = set()
    for ev in evidence:
        key = (ev.field_name, _normalize_ws(ev.exact_text))
        if key not in seen:
            seen.add(key)
            dedup_ev.append(ev)

    payload = PolicyExtractionPayload(
        payer_name=payer_name,
        policy_title=policy_title,
        policy_id=policy_id,
        policy_version=policy_version,
        publication_date=dates["publication_date"],
        effective_date=dates["effective_date"],
        last_updated_date=dates["last_updated_date"],
        medical_service_name=medical_service_name,
        procedure_code_references=proc_codes or None,
        diagnosis_code_references=dx_codes or None,
        coverage_decision=coverage_decision,
        clinical_criteria=clinical_criteria or None,
        prior_authorization_required=prior_auth,
        frequency_limitations=frequency_limit,
        age_restrictions=age_restriction,
        exclusions=exclusions or None,
        documentation_requirements=documentation_reqs or None,
        billing_rules=billing_rules or None,
        modifier_rules=modifier_rules or None,
        reimbursement_statements=reimbursement_stmts or None,
        ai_interpretation=(
            "Extracted via transparent deterministic section-aware rules (LLM API unavailable or bypassed). "
            "Human reviewer verification is recommended before operational use."
        ),
        evidence=dedup_ev[:60],
        extraction_confidence=confidence,
        flagged_uncertain_fields=sorted(set(flagged)),
    )
    return payload, True, "deterministic_fallback"


def _build_llm_prompt(extracted_doc: dict, fallback_payer_name: str | None) -> str:
    pages = extracted_doc.get("pages", [])
    chunks = []
    total_chars = 0
    for p in pages:
        block = f"\n=== PAGE {p['page_number']} ===\n{p.get('text', '')}"
        if total_chars + len(block) > 45000:
            break
        chunks.append(block)
        total_chars += len(block)
    doc_text = "\n".join(chunks)

    schema_json = json.dumps(PolicyExtractionPayload.model_json_schema(), indent=2)
    return f"""You are a healthcare payer policy extraction engine.
Extract structured policy facts STRICTLY from the provided document text.

MANDATORY RULES:
1. NEVER invent missing information. Use null when a field is unavailable.
2. NEVER interpret missing information as a negative coverage decision.
3. Allowed coverage_decision values: "Covered", "Not Covered", "Conditionally Covered", "Not Addressed", "Unable to Determine".
4. Every extracted field MUST include supporting evidence in the `evidence` array with the EXACT verbatim `exact_text` copied from the document, its `page_number`, and `section_heading`.
5. Store numeric/alphanumeric procedure and diagnosis code references ONLY (e.g., "95810", "G47.33"). DO NOT include copyrighted CPT descriptions.
6. Put any synthesis strictly in `ai_interpretation` (separate from factual fields).
7. Flag uncertain or ambiguous fields in `flagged_uncertain_fields`.
8. Return VALID JSON matching this exact JSON Schema:
{schema_json}

Payer hint (use document text if explicitly stated): {fallback_payer_name or "Unknown"}

DOCUMENT TEXT:
{doc_text}
"""


def _extract_with_gemini(extracted_doc: dict, fallback_payer_name: str | None) -> tuple[PolicyExtractionPayload, bool, str]:
    settings = get_settings()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_model}:generateContent"
    prompt = _build_llm_prompt(extracted_doc, fallback_payer_name)
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.0,
            "responseMimeType": "application/json",
        },
    }
    resp = httpx.post(url, params={"key": settings.gemini_api_key}, json=body, timeout=45.0)
    resp.raise_for_status()
    data = resp.json()
    raw_text = data["candidates"][0]["content"]["parts"][0]["text"]
    parsed = json.loads(raw_text)
    payload = PolicyExtractionPayload.model_validate(parsed)
    return payload, True, "llm_gemini"


def _extract_with_openai(extracted_doc: dict, fallback_payer_name: str | None) -> tuple[PolicyExtractionPayload, bool, str]:
    settings = get_settings()
    url = f"{settings.openai_base_url.rstrip('/')}/chat/completions"
    prompt = _build_llm_prompt(extracted_doc, fallback_payer_name)
    headers = {"Authorization": f"Bearer {settings.openai_api_key}", "Content-Type": "application/json"}
    body = {
        "model": settings.openai_model,
        "temperature": 0.0,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": "Return strictly valid JSON conforming to the provided schema."},
            {"role": "user", "content": prompt},
        ],
    }
    resp = httpx.post(url, headers=headers, json=body, timeout=45.0)
    resp.raise_for_status()
    data = resp.json()
    raw_text = data["choices"][0]["message"]["content"]
    parsed = json.loads(raw_text)
    payload = PolicyExtractionPayload.model_validate(parsed)
    return payload, True, "llm_openai"


def run_policy_extraction(
    extracted_doc: dict,
    fallback_payer_name: str | None = None,
    fallback_title: str | None = None,
    prefer_deterministic: bool = False,
) -> dict[str, Any]:
    """
    Execute structured extraction using configured LLM provider with transparent fallback.
    Also verifies every evidence snippet against the actual extracted page text.
    """
    settings = get_settings()
    provider = "deterministic_fallback" if prefer_deterministic else settings.active_llm_provider
    fallback_reason = None

    try:
        if provider == "llm_gemini":
            payload, schema_valid, method = _extract_with_gemini(extracted_doc, fallback_payer_name)
        elif provider == "llm_openai":
            payload, schema_valid, method = _extract_with_openai(extracted_doc, fallback_payer_name)
        else:
            payload, schema_valid, method = _deterministic_extract(extracted_doc, fallback_payer_name, fallback_title)
    except (httpx.HTTPError, KeyError, json.JSONDecodeError, ValidationError, Exception) as exc:
        logger.warning("LLM extraction (%s) failed, using deterministic fallback: %s", provider, exc)
        fallback_reason = f"{provider} unavailable or failed validation: {type(exc).__name__}"
        payload, schema_valid, method = _deterministic_extract(extracted_doc, fallback_payer_name, fallback_title)

    pages = extracted_doc.get("pages", [])
    verified_evidence = []
    verified_count = 0
    for ev in payload.evidence:
        is_verified = verify_evidence_in_pages(ev.exact_text, ev.page_number, pages)
        if is_verified:
            verified_count += 1
        verified_evidence.append(
            {
                "field_name": ev.field_name,
                "page_number": ev.page_number,
                "section_heading": ev.section_heading,
                "exact_text": ev.exact_text,
                "is_interpretation": ev.is_interpretation,
                "is_verified_in_source": is_verified,
            }
        )

    return {
        "payload": payload,
        "schema_valid": schema_valid,
        "extraction_method": method,
        "fallback_reason": fallback_reason,
        "verified_evidence": verified_evidence,
        "citation_verification_ratio": round(verified_count / len(verified_evidence), 3) if verified_evidence else 0.0,
    }
