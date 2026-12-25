import re
from sqlalchemy.orm import Session

from app.models.entities import PolicyExtraction, PolicyServiceMapping, Service


def _tokenize(text: str | None) -> set[str]:
    if not text:
        return set()
    words = re.findall(r"[a-z0-9]+", text.lower())
    stop = {"the", "and", "for", "with", "policy", "medical", "coverage", "clinical", "of", "in", "to", "a", "or", "on"}
    return {w for w in words if len(w) > 2 and w not in stop}


def suggest_service_mappings(db: Session, extraction_id: int | None = None) -> list[dict]:
    """
    Suggest normalized medical service mappings using procedure/diagnosis code overlap,
    medical terminology synonyms, and lexical Jaccard similarity.
    NEVER auto-approves uncertain mappings — sets approval_status='suggested'.
    """
    services = db.query(Service).all()
    if not services:
        return []

    query = db.query(PolicyExtraction)
    if extraction_id is not None:
        query = query.filter(PolicyExtraction.id == extraction_id)
    extractions = query.all()

    results = []
    for ext in extractions:
        ext_text = " ".join(filter(None, [ext.medical_service_name, ext.policy_title]))
        ext_tokens = _tokenize(ext_text)
        ext_proc = {str(c).upper() for c in (ext.procedure_code_references or [])}
        ext_dx = {str(c).upper() for c in (ext.diagnosis_code_references or [])}

        best_match = None
        for svc in services:
            reasons = []
            score = 0.0

            svc_proc = {str(c).upper() for c in (svc.reference_procedure_codes or [])}
            svc_dx = {str(c).upper() for c in (svc.reference_diagnosis_codes or [])}
            matched_proc = sorted(ext_proc & svc_proc)
            matched_dx = sorted(ext_dx & svc_dx)

            if matched_proc:
                score += min(0.55, 0.25 + 0.1 * len(matched_proc))
                reasons.append(f"Procedure code reference overlap: {', '.join(matched_proc)}")
            if matched_dx:
                score += min(0.25, 0.1 + 0.05 * len(matched_dx))
                reasons.append(f"Diagnosis code reference overlap: {', '.join(matched_dx)}")

            low_ext = ext_text.lower()
            syn_hits = [s for s in (svc.synonyms or []) + [svc.canonical_name] if s.lower() in low_ext]
            if syn_hits:
                score += 0.35
                reasons.append(f"Terminology match: {', '.join(syn_hits[:3])}")

            svc_tokens = _tokenize(" ".join([svc.canonical_name] + (svc.synonyms or [])))
            if ext_tokens and svc_tokens:
                jaccard = len(ext_tokens & svc_tokens) / len(ext_tokens | svc_tokens)
                if jaccard > 0.12:
                    score += min(0.3, jaccard * 0.6)
                    reasons.append(f"Token similarity ({round(jaccard, 2)})")

            confidence = round(min(0.98, score), 2)
            if confidence >= 0.28 and reasons:
                if best_match is None or confidence > best_match["confidence"]:
                    best_match = {
                        "service": svc,
                        "confidence": confidence,
                        "reason": "; ".join(reasons),
                        "matched_codes": matched_proc + matched_dx,
                    }

        if best_match:
            svc = best_match["service"]
            existing = (
                db.query(PolicyServiceMapping)
                .filter(
                    PolicyServiceMapping.extraction_id == ext.id,
                    PolicyServiceMapping.service_id == svc.id,
                )
                .first()
            )
            if not existing:
                mapping = PolicyServiceMapping(
                    extraction_id=ext.id,
                    service_id=svc.id,
                    original_payer_terminology=ext.medical_service_name or ext.policy_title,
                    matching_reason=best_match["reason"],
                    match_confidence=best_match["confidence"],
                    matched_codes=best_match["matched_codes"],
                    approval_status="suggested",
                )
                db.add(mapping)
                db.flush()
                results.append(
                    {
                        "mapping_id": mapping.id,
                        "extraction_id": ext.id,
                        "service_id": svc.id,
                        "service_name": svc.canonical_name,
                        "confidence": mapping.match_confidence,
                        "reason": mapping.matching_reason,
                        "approval_status": mapping.approval_status,
                    }
                )
    db.commit()
    return results
