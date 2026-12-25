from sqlalchemy.orm import Session

from app.models.entities import (
    Document,
    Evidence,
    Notification,
    Payer,
    PolicyExtraction,
    PolicyServiceMapping,
    PolicyVersion,
    Service,
    Variation,
)


def _current_extractions_for_service(
    db: Session,
    service_id: int,
    payer_ids: list[int] | None = None,
    include_suggested: bool = True,
) -> list[dict]:
    allowed_statuses = ["approved", "suggested"] if include_suggested else ["approved"]
    rows = (
        db.query(PolicyServiceMapping, PolicyExtraction, PolicyVersion, Document, Payer)
        .join(PolicyExtraction, PolicyServiceMapping.extraction_id == PolicyExtraction.id)
        .join(PolicyVersion, PolicyExtraction.policy_version_id == PolicyVersion.id)
        .join(Document, PolicyVersion.document_id == Document.id)
        .join(Payer, Document.payer_id == Payer.id)
        .filter(
            PolicyServiceMapping.service_id == service_id,
            PolicyServiceMapping.approval_status.in_(allowed_statuses),
            PolicyVersion.is_current.is_(True),
        )
        .all()
    )
    items = []
    seen_doc = set()
    for mapping, ext, ver, doc, payer in rows:
        if payer_ids and payer.id not in payer_ids:
            continue
        if doc.id in seen_doc:
            continue
        seen_doc.add(doc.id)
        ev_by_field: dict[str, list[dict]] = {}
        for ev in ext.evidence_items:
            ev_by_field.setdefault(ev.field_name, []).append(
                {
                    "id": ev.id,
                    "page_number": ev.page_number,
                    "section_heading": ev.section_heading,
                    "exact_text": ev.exact_text,
                    "is_verified_in_source": ev.is_verified_in_source,
                }
            )
        items.append(
            {
                "extraction_id": ext.id,
                "document_id": doc.id,
                "version_id": ver.id,
                "version_label": ver.version_label or f"v{ver.version_number}",
                "payer_id": payer.id,
                "payer_code": payer.code,
                "payer_name": payer.name,
                "payer_type": payer.payer_type,
                "policy_title": ext.policy_title or doc.title,
                "policy_id": ext.policy_id or doc.policy_identifier,
                "source_url": doc.source_url,
                "effective_date": ext.effective_date,
                "is_sample": doc.is_sample,
                "mapping_status": mapping.approval_status,
                "match_confidence": mapping.match_confidence,
                "original_payer_terminology": mapping.original_payer_terminology,
                "coverage_decision": ext.coverage_decision,
                "prior_authorization_required": ext.prior_authorization_required,
                "frequency_limitations": ext.frequency_limitations,
                "age_restrictions": ext.age_restrictions,
                "clinical_criteria": ext.clinical_criteria or [],
                "diagnosis_code_references": ext.diagnosis_code_references or [],
                "procedure_code_references": ext.procedure_code_references or [],
                "exclusions": ext.exclusions or [],
                "documentation_requirements": ext.documentation_requirements or [],
                "billing_rules": ext.billing_rules or [],
                "modifier_rules": ext.modifier_rules or [],
                "reimbursement_statements": ext.reimbursement_statements or [],
                "extraction_method": ext.extraction_method,
                "extraction_confidence": ext.extraction_confidence,
                "human_review_status": ext.human_review_status,
                "evidence_by_field": ev_by_field,
            }
        )
    # Sort Medicare baseline first for easy benchmarking
    items.sort(key=lambda x: (0 if x["payer_type"] == "medicare" else 1, x["payer_name"]))
    return items


def build_service_comparison(
    db: Session,
    service_id: int,
    payer_ids: list[int] | None = None,
    include_suggested: bool = True,
) -> dict:
    service = db.get(Service, service_id)
    if not service:
        raise ValueError(f"Service {service_id} not found.")

    policies = _current_extractions_for_service(db, service_id, payer_ids, include_suggested)

    def _diff_flag(values: list[str | None]) -> bool:
        norm = {str(v).strip().lower() for v in values if v is not None and str(v).strip() != ""}
        return len(norm) > 1

    fields = [
        ("coverage_decision", "Coverage Decision"),
        ("prior_authorization_required", "Prior Authorization"),
        ("frequency_limitations", "Frequency Limitations"),
        ("age_restrictions", "Age Restrictions"),
        ("clinical_criteria", "Clinical Criteria"),
        ("diagnosis_code_references", "Diagnosis Code References"),
        ("procedure_code_references", "Procedure Code References"),
        ("exclusions", "Exclusions"),
        ("documentation_requirements", "Documentation Requirements"),
        ("billing_rules", "Billing Rules"),
        ("modifier_rules", "Modifier Rules"),
    ]

    matrix = []
    diffs = 0
    for key, label in fields:
        vals = [p.get(key) for p in policies]
        serialized = [
            ", ".join(str(x) for x in v) if isinstance(v, list) else (str(v) if v is not None else None)
            for v in vals
        ]
        has_diff = _diff_flag(serialized)
        if has_diff:
            diffs += 1
        matrix.append(
            {
                "field": key,
                "label": label,
                "has_difference": has_diff,
                "values": {str(p["extraction_id"]): p.get(key) for p in policies},
            }
        )

    similarity = round(1.0 - (diffs / len(fields)), 2) if len(policies) >= 2 else None

    return {
        "service": {
            "id": service.id,
            "code": service.code,
            "canonical_name": service.canonical_name,
            "category": service.category,
        },
        "policies": policies,
        "matrix": matrix,
        "difference_count": diffs,
        "similarity_indicator": similarity,
        "medicare_benchmark_note": (
            "Medicare NCD/LCD policies are displayed strictly as a reference baseline. "
            "Medicare coverage rules do not automatically apply to commercial payers."
        ),
    }


def detect_policy_variations(db: Session, service_id: int | None = None) -> list[Variation]:
    """
    Detect meaningful policy conflicts/variations across payers mapped to the same normalized service.
    Avoids flagging ordinary wording differences — compares structured rule attributes.
    """
    services = [db.get(Service, service_id)] if service_id else db.query(Service).all()
    created: list[Variation] = []

    for svc in services:
        if not svc:
            continue
        policies = _current_extractions_for_service(db, svc.id, include_suggested=True)
        if len(policies) < 2:
            continue

        def _ev_ref(p: dict, field: str) -> dict:
            evs = p["evidence_by_field"].get(field, [])
            first = evs[0] if evs else {}
            return {
                "payer_name": p["payer_name"],
                "document_id": p["document_id"],
                "policy_id": p["policy_id"],
                "extraction_id": p["extraction_id"],
                "page_number": first.get("page_number"),
                "section_heading": first.get("section_heading"),
                "exact_text": first.get("exact_text"),
            }

        def _upsert_variation(
            category: str,
            title: str,
            description: str,
            involved: list[dict],
            field_key: str,
            significance: str,
            confidence: float,
            is_medicare: bool,
        ) -> None:
            existing = (
                db.query(Variation)
                .filter(
                    Variation.service_id == svc.id,
                    Variation.difference_category == category,
                    Variation.title == title,
                )
                .first()
            )
            if existing:
                return
            var = Variation(
                service_id=svc.id,
                title=title,
                payers_involved=[p["payer_name"] for p in involved],
                difference_category=category,
                description=description,
                evidence_refs=[_ev_ref(p, field_key) for p in involved],
                confidence=confidence,
                operational_significance=significance,
                is_medicare_divergence=is_medicare,
                human_review_status="pending_review",
            )
            db.add(var)
            db.flush()
            created.append(var)

        # 1. Coverage decision conflict
        cov_values = {
            p["coverage_decision"]
            for p in policies
            if p["coverage_decision"] not in {"Not Addressed", "Unable to Determine"}
        }
        if len(cov_values) > 1:
            is_med = any(p["payer_type"] == "medicare" for p in policies)
            summary = "; ".join(f"{p['payer_name']}: {p['coverage_decision']}" for p in policies)
            _upsert_variation(
                category="Coverage Conflict",
                title=f"Coverage decision differs for {svc.canonical_name}",
                description=f"Payers state different coverage determinations — {summary}.",
                involved=policies,
                field_key="coverage_decision",
                significance="high",
                confidence=0.88,
                is_medicare=is_med,
            )

        # 2. Prior authorization difference
        pa_map = {
            p["payer_name"]: p["prior_authorization_required"]
            for p in policies
            if p["prior_authorization_required"]
        }
        norm_pa = {v.strip().lower() for v in pa_map.values()}
        if len(norm_pa) > 1:
            is_med = any(p["payer_type"] == "medicare" and p["prior_authorization_required"] for p in policies)
            summary = "; ".join(f"{k}: {v}" for k, v in pa_map.items())
            _upsert_variation(
                category="Prior Authorization Difference",
                title=f"Prior authorization requirements vary for {svc.canonical_name}",
                description=f"Different prior authorization requirements identified — {summary}.",
                involved=[p for p in policies if p["prior_authorization_required"]],
                field_key="prior_authorization_required",
                significance="high",
                confidence=0.85,
                is_medicare=is_med,
            )

        # 3. Frequency limitation difference
        freq_policies = [p for p in policies if p["frequency_limitations"]]
        if len({p["frequency_limitations"].strip().lower() for p in freq_policies}) > 1:
            is_med = any(p["payer_type"] == "medicare" for p in freq_policies)
            _upsert_variation(
                category="Frequency Limit Difference",
                title=f"Frequency limitations differ for {svc.canonical_name}",
                description="Policies specify distinct repeat/frequency limits. Verify exact phrasing and exceptions in source evidence.",
                involved=freq_policies,
                field_key="frequency_limitations",
                significance="medium",
                confidence=0.78,
                is_medicare=is_med,
            )

        # 4. Modifier rule difference
        mod_policies = [p for p in policies if p["modifier_rules"]]
        if len(mod_policies) >= 2:
            sets = {"|".join(sorted(m.lower() for m in p["modifier_rules"])) for p in mod_policies}
            if len(sets) > 1:
                is_med = any(p["payer_type"] == "medicare" for p in mod_policies)
                _upsert_variation(
                    category="Modifier Rule Difference",
                    title=f"Modifier requirements differ for {svc.canonical_name}",
                    description="Distinct modifier instructions appear across payer policies; review for billing workflow alignment.",
                    involved=mod_policies,
                    field_key="modifier_rules",
                    significance="high",
                    confidence=0.80,
                    is_medicare=is_med,
                )

        # 5. Diagnosis code eligibility difference
        dx_policies = [p for p in policies if p["diagnosis_code_references"]]
        if len(dx_policies) >= 2:
            dx_sets = [frozenset(c.upper() for c in p["diagnosis_code_references"]) for p in dx_policies]
            if len(set(dx_sets)) > 1:
                is_med = any(p["payer_type"] == "medicare" for p in dx_policies)
                _upsert_variation(
                    category="Diagnosis Eligibility Difference",
                    title=f"Referenced diagnosis codes differ for {svc.canonical_name}",
                    description="Payer policies reference different diagnosis code sets for eligibility. Review exact ICD-10 references.",
                    involved=dx_policies,
                    field_key="diagnosis_code_references",
                    significance="medium",
                    confidence=0.76,
                    is_medicare=is_med,
                )

        # 6. Billing rule difference
        bill_policies = [p for p in policies if p["billing_rules"]]
        if len(bill_policies) >= 2:
            sets = {"|".join(sorted(b.lower() for b in p["billing_rules"])) for p in bill_policies}
            if len(sets) > 1:
                is_med = any(p["payer_type"] == "medicare" for p in bill_policies)
                _upsert_variation(
                    category="Billing Rule Difference",
                    title=f"Billing rules diverge for {svc.canonical_name}",
                    description="Billing/bundling guidance differs across policies. Compare exact text before updating claim edits.",
                    involved=bill_policies,
                    field_key="billing_rules",
                    significance="medium",
                    confidence=0.74,
                    is_medicare=is_med,
                )

    if created:
        db.add(
            Notification(
                category="variation_detected",
                severity="warning",
                title=f"{len(created)} policy variation(s) detected",
                message="Cross-payer comparison identified new policy variations requiring analyst review.",
                entity_type="variation",
                entity_id=created[0].id,
            )
        )
    db.commit()
    return created
