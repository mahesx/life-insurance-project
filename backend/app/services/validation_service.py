from sqlalchemy.orm import Session

from app.models.entities import PolicyExtraction, PolicyServiceMapping, ValidationRecord


def compute_validation_metrics(db: Session) -> dict:
    """
    Compute transparent extraction quality metrics strictly from human-labelled validation_records.
    NEVER fabricates accuracy percentages! Returns status='Not yet validated' when insufficient.
    """
    records = db.query(ValidationRecord).all()
    unique_extractions = len({r.extraction_id for r in records})

    if len(records) == 0:
        return {
            "status": "Not yet validated",
            "validated_policies_count": 0,
            "total_labelled_fields": 0,
            "recommended_min_policies": 10,
            "extraction_precision": None,
            "extraction_recall": None,
            "field_level_f1": None,
            "citation_accuracy": None,
            "by_field": [],
            "note": (
                "No human-labelled ground-truth validation records exist yet. "
                "Add labelled records in the Validation Center (recommended: 10–15 policies) to compute real precision, recall, F1, and citation accuracy."
            ),
        }

    tp = fp = fn = 0
    citation_total = 0
    citation_ok = 0
    by_field_map: dict[str, dict] = {}

    for r in records:
        has_ai = bool(r.ai_value and str(r.ai_value).strip())
        has_gt = bool(r.ground_truth_value and str(r.ground_truth_value).strip())

        f_stats = by_field_map.setdefault(r.field_name, {"tp": 0, "fp": 0, "fn": 0, "total": 0})
        f_stats["total"] += 1

        if has_ai and has_gt and r.is_correct:
            tp += 1
            f_stats["tp"] += 1
        elif has_ai and (not has_gt or not r.is_correct):
            fp += 1
            f_stats["fp"] += 1
            if has_gt:
                fn += 1
                f_stats["fn"] += 1
        elif (not has_ai) and has_gt:
            fn += 1
            f_stats["fn"] += 1

        if r.citation_accurate is not None:
            citation_total += 1
            if r.citation_accurate:
                citation_ok += 1

    precision = round(tp / (tp + fp), 4) if (tp + fp) > 0 else None
    recall = round(tp / (tp + fn), 4) if (tp + fn) > 0 else None
    f1 = (
        round(2 * precision * recall / (precision + recall), 4)
        if precision is not None and recall is not None and (precision + recall) > 0
        else None
    )
    cit_acc = round(citation_ok / citation_total, 4) if citation_total > 0 else None

    by_field = []
    for fname, st in sorted(by_field_map.items()):
        p = st["tp"] / (st["tp"] + st["fp"]) if (st["tp"] + st["fp"]) > 0 else None
        rc = st["tp"] / (st["tp"] + st["fn"]) if (st["tp"] + st["fn"]) > 0 else None
        ff1 = (2 * p * rc / (p + rc)) if (p is not None and rc is not None and (p + rc) > 0) else None
        by_field.append(
            {
                "field_name": fname,
                "labelled_count": st["total"],
                "precision": round(p, 4) if p is not None else None,
                "recall": round(rc, 4) if rc is not None else None,
                "f1": round(ff1, 4) if ff1 is not None else None,
            }
        )

    # Human review & normalization progress
    total_ext = db.query(PolicyExtraction).count()
    approved_ext = db.query(PolicyExtraction).filter(PolicyExtraction.human_review_status == "approved").count()
    total_map = db.query(PolicyServiceMapping).count()
    approved_map = db.query(PolicyServiceMapping).filter(PolicyServiceMapping.approval_status == "approved").count()

    status = "Validated" if unique_extractions >= 10 else "Preliminary (below 10-policy target)"
    return {
        "status": status,
        "validated_policies_count": unique_extractions,
        "total_labelled_fields": len(records),
        "recommended_min_policies": 10,
        "extraction_precision": precision,
        "extraction_recall": recall,
        "field_level_f1": f1,
        "citation_accuracy": cit_acc,
        "human_review_progress": {
            "approved_extractions": approved_ext,
            "total_extractions": total_ext,
            "approved_mappings": approved_map,
            "total_mappings": total_map,
        },
        "by_field": by_field,
        "note": (
            f"Computed from {len(records)} human-labelled field record(s) across {unique_extractions} policy extraction(s)."
        ),
    }
