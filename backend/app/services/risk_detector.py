import re
from sqlalchemy.orm import Session

from app.models.entities import (
    Document,
    Notification,
    Payer,
    PolicyExtraction,
    PolicyServiceMapping,
    PolicyVersion,
    RiskFinding,
    Service,
)

VAGUE_PHRASES = [
    ("reasonable and necessary", "Uses 'reasonable and necessary' without explicit objective thresholds in this clause."),
    ("at the discretion of", "Delegates coverage determination to discretionary review without measurable criteria."),
    ("case-by-case basis", "Case-by-case language may produce inconsistent determinations across reviewers."),
    ("adequate trial", "References an 'adequate trial' without defining required duration or failure criteria."),
    ("significant impairment", "References 'significant impairment' without a defined clinical scale or cutoff."),
    ("as appropriate", "Undefined 'as appropriate' wording requires human interpretation."),
]


def _upsert_finding(db: Session, *, title: str, finding_type: str, extraction_id: int | None, **kwargs) -> RiskFinding | None:
    existing = (
        db.query(RiskFinding)
        .filter(
            RiskFinding.title == title,
            RiskFinding.finding_type == finding_type,
            RiskFinding.extraction_id == extraction_id,
        )
        .first()
    )
    if existing:
        return None
    rf = RiskFinding(title=title, finding_type=finding_type, extraction_id=extraction_id, **kwargs)
    db.add(rf)
    db.flush()
    return rf


def run_risk_and_ambiguity_detection(db: Session) -> dict:
    """
    Generate:
    1) Potential Payment Integrity Risk Indicators (NEVER claims actual overpayments/improper claims!)
    2) Policy Ambiguity Findings (vague criteria, missing effective date, contradictory language)
    """
    rows = (
        db.query(PolicyExtraction, PolicyVersion, Document, Payer)
        .join(PolicyVersion, PolicyExtraction.policy_version_id == PolicyVersion.id)
        .join(Document, PolicyVersion.document_id == Document.id)
        .join(Payer, Document.payer_id == Payer.id)
        .filter(PolicyVersion.is_current.is_(True))
        .all()
    )

    new_risks: list[RiskFinding] = []
    new_ambiguities: list[RiskFinding] = []

    # Map extraction_id -> service_id
    mappings = db.query(PolicyServiceMapping).all()
    svc_by_ext: dict[int, int] = {}
    for m in mappings:
        svc_by_ext.setdefault(m.extraction_id, m.service_id)

    # Index Medicare baselines by service_id
    medicare_by_svc: dict[int, PolicyExtraction] = {}
    for ext, ver, doc, payer in rows:
        if payer.payer_type == "medicare" and ext.id in svc_by_ext:
            medicare_by_svc[svc_by_ext[ext.id]] = ext

    def _ev_list(ext: PolicyExtraction, field_names: list[str]) -> list[dict]:
        return [
            {
                "field_name": ev.field_name,
                "page_number": ev.page_number,
                "section_heading": ev.section_heading,
                "exact_text": ev.exact_text,
            }
            for ev in ext.evidence_items
            if ev.field_name in field_names
        ][:4]

    for ext, ver, doc, payer in rows:
        svc_id = svc_by_ext.get(ext.id)
        svc = db.get(Service, svc_id) if svc_id else None
        svc_label = svc.canonical_name if svc else (ext.medical_service_name or doc.title)

        # ---- Payment Integrity Risk Indicators ----

        # A. Modifier requirement indicators
        if ext.modifier_rules:
            rf = _upsert_finding(
                db,
                finding_type="payment_integrity",
                risk_category="Modifier Requirement Variance",
                severity="High",
                title=f"Modifier rule review: {payer.name} — {svc_label}",
                description=(
                    f"{payer.name} specifies modifier rule(s) for {svc_label}. "
                    "Mismatched modifier billing rules across payers are a common source of potential policy-based payment integrity risk."
                ),
                payer_id=payer.id,
                service_id=svc_id,
                extraction_id=ext.id,
                relevant_rules=ext.modifier_rules[:5],
                exact_evidence=_ev_list(ext, ["modifier_rules"]),
                potential_impact="Potential claim edits, split-billing mismatches, or denial risk if modifiers differ across payers.",
                confidence=0.81,
                recommended_review_action="Compare modifier instructions against other commercial payers and Medicare baseline before configuring claim edits.",
            )
            if rf:
                new_risks.append(rf)

        # B. Bundling / unbundling billing rules
        bundling_rules = [r for r in (ext.billing_rules or []) if re.search(r"bundl|global|separate|inclusive|mutually exclusive", r, re.IGNORECASE)]
        if bundling_rules:
            rf = _upsert_finding(
                db,
                finding_type="payment_integrity",
                risk_category="Potential Bundling Rule Difference",
                severity="Medium",
                title=f"Bundling/global payment statement: {payer.name} — {svc_label}",
                description=f"Policy contains bundling or separate-billing statements that require cross-payer alignment review.",
                payer_id=payer.id,
                service_id=svc_id,
                extraction_id=ext.id,
                relevant_rules=bundling_rules[:5],
                exact_evidence=_ev_list(ext, ["billing_rules", "reimbursement_statements"]),
                potential_impact="Potential policy-based risk indicator if providers bill components separately under differing payer bundling rules.",
                confidence=0.77,
                recommended_review_action="Validate bundling statements against billing system logic and document-level evidence.",
            )
            if rf:
                new_risks.append(rf)

        # C. Missing billing requirements when procedure codes are referenced
        if ext.procedure_code_references and not ext.billing_rules and not ext.modifier_rules:
            rf = _upsert_finding(
                db,
                finding_type="payment_integrity",
                risk_category="Missing Billing Requirements",
                severity="Low",
                title=f"Codes listed without billing/modifier rules: {payer.name} — {svc_label}",
                description=(
                    f"Policy references procedure code(s) ({', '.join(ext.procedure_code_references[:6])}) "
                    "without extracted billing or modifier guidance in this document."
                ),
                payer_id=payer.id,
                service_id=svc_id,
                extraction_id=ext.id,
                relevant_rules=[],
                exact_evidence=_ev_list(ext, ["procedure_code_references"]),
                potential_impact="Billing instructions may live in a separate reimbursement policy; analysts should confirm before assuming completeness.",
                confidence=0.68,
                recommended_review_action="Check linked payer reimbursement policy or billing article for companion rules.",
            )
            if rf:
                new_risks.append(rf)

        # D. Commercial vs Medicare baseline divergence
        if payer.payer_type == "commercial" and svc_id and svc_id in medicare_by_svc:
            med = medicare_by_svc[svc_id]
            diffs = []
            if med.coverage_decision != ext.coverage_decision and ext.coverage_decision not in {"Unable to Determine", "Not Addressed"}:
                diffs.append(f"Coverage: Commercial '{ext.coverage_decision}' vs Medicare '{med.coverage_decision}'")
            if (med.prior_authorization_required or "").lower() != (ext.prior_authorization_required or "").lower():
                if med.prior_authorization_required or ext.prior_authorization_required:
                    diffs.append(
                        f"Prior Auth: Commercial '{ext.prior_authorization_required or 'Not specified'}' vs Medicare '{med.prior_authorization_required or 'Not specified'}'"
                    )
            if diffs:
                rf = _upsert_finding(
                    db,
                    finding_type="payment_integrity",
                    risk_category="Commercial vs Medicare Difference",
                    severity="Medium",
                    title=f"Commercial vs Medicare divergence: {payer.name} — {svc_label}",
                    description=(
                        f"{payer.name} differs from the Medicare benchmark ({'; '.join(diffs)}). "
                        "Note: Medicare rules are used strictly as a comparison benchmark and do not automatically govern commercial plans."
                    ),
                    payer_id=payer.id,
                    service_id=svc_id,
                    extraction_id=ext.id,
                    relevant_rules=diffs,
                    exact_evidence=_ev_list(ext, ["coverage_decision", "prior_authorization_required"]),
                    potential_impact="Operational divergence between Medicare and commercial expectations can trigger authorization or edit mismatches.",
                    confidence=0.82,
                    recommended_review_action="Document commercial-specific policy criteria separately from Medicare benchmarks.",
                )
                if rf:
                    new_risks.append(rf)

        # ---- Policy Ambiguity Findings ----

        # 1. Missing effective date
        if not ext.effective_date:
            amb = _upsert_finding(
                db,
                finding_type="ambiguity",
                risk_category="Missing Effective Date",
                severity="Medium",
                title=f"Missing effective date: {payer.name} — {doc.title}",
                description="No explicit effective date was extracted from the document text. Confirm applicability window manually.",
                payer_id=payer.id,
                service_id=svc_id,
                extraction_id=ext.id,
                relevant_rules=[],
                exact_evidence=[],
                potential_impact="Unable to reliably verify whether policy rules apply to a given date of service.",
                confidence=0.85,
                recommended_review_action="Inspect document header/revision table to supply verified effective date.",
            )
            if amb:
                new_ambiguities.append(amb)

        # 2. Vague clinical criteria phrases
        for ev in ext.evidence_items:
            low = ev.exact_text.lower()
            for phrase, reason in VAGUE_PHRASES:
                if phrase in low:
                    amb = _upsert_finding(
                        db,
                        finding_type="ambiguity",
                        risk_category="Vague Clinical Criteria",
                        severity="Informational",
                        title=f"Vague language ('{phrase}'): {payer.name} — {svc_label}",
                        description=reason,
                        payer_id=payer.id,
                        service_id=svc_id,
                        extraction_id=ext.id,
                        relevant_rules=[phrase],
                        exact_evidence=[
                            {
                                "field_name": ev.field_name,
                                "page_number": ev.page_number,
                                "section_heading": ev.section_heading,
                                "exact_text": ev.exact_text,
                            }
                        ],
                        potential_impact="May lead to inconsistent interpretation during coverage review or audit.",
                        confidence=0.72,
                        recommended_review_action="Review surrounding policy definitions or appendix to verify whether phrase is defined elsewhere.",
                    )
                    if amb:
                        new_ambiguities.append(amb)
                    break

        # 3. Uncertain coverage decision requiring review
        if ext.coverage_decision == "Unable to Determine":
            amb = _upsert_finding(
                db,
                finding_type="ambiguity",
                risk_category="Ambiguous Coverage Condition",
                severity="High",
                title=f"Coverage decision undetermined: {payer.name} — {doc.title}",
                description="Extraction could not identify an unambiguous coverage determination without guessing. Per platform rules, missing info is never interpreted as negative coverage.",
                payer_id=payer.id,
                service_id=svc_id,
                extraction_id=ext.id,
                relevant_rules=[],
                exact_evidence=_ev_list(ext, ["clinical_criteria", "policy_title"]),
                potential_impact="Downstream comparison cannot classify this policy as covered or non-covered until reviewed.",
                confidence=0.80,
                recommended_review_action="Open Evidence Viewer and manually classify coverage decision from source text.",
            )
            if amb:
                new_ambiguities.append(amb)

    if new_risks:
        db.add(
            Notification(
                category="risk_identified",
                severity="warning",
                title=f"{len(new_risks)} potential payment integrity risk indicator(s) identified",
                message="Policy-based risk indicators added for human review. No claim-level overpayment is asserted.",
                entity_type="risk_finding",
                entity_id=new_risks[0].id,
            )
        )
    db.commit()
    return {
        "new_risk_indicators": len(new_risks),
        "new_ambiguity_findings": len(new_ambiguities),
    }
