import csv
import io
import json
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import desc, or_
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import check_db_health, get_db
from app.models.entities import (
    Document,
    Evidence,
    IngestionLog,
    Notification,
    Payer,
    PolicyChange,
    PolicyExtraction,
    PolicyServiceMapping,
    PolicyVersion,
    ReviewAction,
    RiskFinding,
    Service,
    Source,
    ValidationRecord,
    Variation,
    utcnow,
)
from app.schemas.policy import (
    AssistantQuestionRequest,
    ExtractionReviewRequest,
    FindingReviewRequest,
    MappingReviewRequest,
    PayerCreate,
    ServiceCreate,
    SourceCreate,
    SourceUpdate,
    UrlIngestRequest,
    ValidationRecordCreate,
)
from app.services.assistant_service import ask_policy_assistant
from app.services.comparison_engine import build_service_comparison, detect_policy_variations
from app.services.extraction_engine import run_policy_extraction
from app.services.ingestion_service import fetch_and_ingest_url, ingest_bytes
from app.services.normalization_service import suggest_service_mappings
from app.services.pdf_processor import check_ocr_availability, load_extracted_json
from app.services.risk_detector import run_risk_and_ambiguity_detection
from app.services.validation_service import compute_validation_metrics

router = APIRouter(prefix="/api")


# ---------------------------------------------------------------------------
# System Health & Dashboard
# ---------------------------------------------------------------------------

@router.get("/health", tags=["System"])
def health_check():
    settings = get_settings()
    db_health = check_db_health()
    ocr = check_ocr_availability()
    return {
        "status": "ok" if db_health["connected"] else "degraded",
        "app": settings.app_name,
        "environment": settings.app_env,
        "database": db_health,
        "llm_provider": settings.active_llm_provider,
        "gemini_configured": bool(settings.gemini_api_key),
        "openai_configured": bool(settings.openai_api_key),
        "ocr": ocr,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/dashboard/summary", tags=["Dashboard"])
def dashboard_summary(db: Session = Depends(get_db)):
    payers_count = db.query(Payer).filter(Payer.is_active.is_(True)).count()
    sources_count = db.query(Source).filter(Source.is_active.is_(True)).count()
    documents_count = db.query(Document).count()
    processed_count = db.query(PolicyExtraction).count()
    pending_reviews = (
        db.query(PolicyExtraction).filter(PolicyExtraction.human_review_status == "pending_review").count()
    )
    variations_count = db.query(Variation).count()
    risks_count = db.query(RiskFinding).filter(RiskFinding.finding_type == "payment_integrity").count()
    ambiguities_count = db.query(RiskFinding).filter(RiskFinding.finding_type == "ambiguity").count()
    unread_notifications = db.query(Notification).filter(Notification.is_read.is_(False)).count()

    # Coverage distribution from real extractions
    cov_counts: dict[str, int] = {}
    for (cov,) in db.query(PolicyExtraction.coverage_decision).all():
        cov_counts[cov] = cov_counts.get(cov, 0) + 1

    # Risk severity distribution
    sev_counts: dict[str, int] = {}
    for (sev,) in (
        db.query(RiskFinding.severity)
        .filter(RiskFinding.finding_type == "payment_integrity")
        .all()
    ):
        sev_counts[sev] = sev_counts.get(sev, 0) + 1

    # Recent documents / updates
    recent_docs = (
        db.query(Document, Payer)
        .join(Payer, Document.payer_id == Payer.id)
        .order_by(desc(Document.updated_at))
        .limit(8)
        .all()
    )
    recent_updates = [
        {
            "document_id": d.id,
            "title": d.title,
            "payer_name": p.name,
            "payer_type": p.payer_type,
            "policy_identifier": d.policy_identifier,
            "version_number": d.current_version_number,
            "status": d.status,
            "is_sample": d.is_sample,
            "updated_at": d.updated_at.isoformat(),
        }
        for d, p in recent_docs
    ]

    # Latest ingestion logs
    logs = db.query(IngestionLog).order_by(desc(IngestionLog.created_at)).limit(8).all()
    recent_logs = [
        {
            "id": l.id,
            "action_type": l.action_type,
            "target": l.target_url_or_file,
            "status": l.status,
            "bytes_processed": l.bytes_processed,
            "error_message": l.error_message,
            "created_at": l.created_at.isoformat(),
        }
        for l in logs
    ]

    # Validation status (never fabricated)
    val_metrics = compute_validation_metrics(db)

    return {
        "counts": {
            "registered_payers": payers_count,
            "registered_sources": sources_count,
            "ingested_documents": documents_count,
            "processed_policies": processed_count,
            "pending_human_reviews": pending_reviews,
            "detected_variations": variations_count,
            "payment_integrity_risk_indicators": risks_count,
            "ambiguity_findings": ambiguities_count,
            "unread_notifications": unread_notifications,
        },
        "coverage_distribution": [{"name": k, "value": v} for k, v in cov_counts.items()],
        "risk_severity_distribution": [{"name": k, "value": v} for k, v in sev_counts.items()],
        "validation_status": val_metrics["status"],
        "recent_updates": recent_updates,
        "recent_ingestion_logs": recent_logs,
        "data_integrity_note": "All counts reflect live records stored in the active database. No fabricated metrics are displayed.",
    }


# ---------------------------------------------------------------------------
# Payers & Sources
# ---------------------------------------------------------------------------

@router.get("/payers", tags=["Payers & Sources"])
def list_payers(db: Session = Depends(get_db)):
    payers = db.query(Payer).order_by(Payer.payer_type.desc(), Payer.name).all()
    return [
        {
            "id": p.id,
            "code": p.code,
            "name": p.name,
            "payer_type": p.payer_type,
            "website_url": p.website_url,
            "description": p.description,
            "is_active": p.is_active,
            "document_count": db.query(Document).filter(Document.payer_id == p.id).count(),
            "source_count": db.query(Source).filter(Source.payer_id == p.id).count(),
        }
        for p in payers
    ]


@router.post("/payers", status_code=201, tags=["Payers & Sources"])
def create_payer(body: PayerCreate, db: Session = Depends(get_db)):
    if db.query(Payer).filter(Payer.code == body.code.upper()).first():
        raise HTTPException(status_code=409, detail=f"Payer code '{body.code.upper()}' already exists.")
    payer = Payer(
        code=body.code.upper(),
        name=body.name,
        payer_type=body.payer_type,
        website_url=body.website_url,
        description=body.description,
    )
    db.add(payer)
    db.commit()
    db.refresh(payer)
    return {"id": payer.id, "code": payer.code, "name": payer.name, "payer_type": payer.payer_type}


@router.get("/sources", tags=["Payers & Sources"])
def list_sources(db: Session = Depends(get_db)):
    rows = db.query(Source, Payer).join(Payer, Source.payer_id == Payer.id).order_by(Payer.name, Source.name).all()
    return [
        {
            "id": s.id,
            "payer_id": s.payer_id,
            "payer_name": p.name,
            "payer_type": p.payer_type,
            "name": s.name,
            "base_url": s.base_url,
            "source_type": s.source_type,
            "policy_category": s.policy_category,
            "refresh_interval_hours": s.refresh_interval_hours,
            "respect_robots_txt": s.respect_robots_txt,
            "is_active": s.is_active,
            "last_checked_at": s.last_checked_at.isoformat() if s.last_checked_at else None,
            "last_status": s.last_status,
            "notes": s.notes,
        }
        for s, p in rows
    ]


@router.post("/sources", status_code=201, tags=["Payers & Sources"])
def create_source(body: SourceCreate, db: Session = Depends(get_db)):
    if not db.get(Payer, body.payer_id):
        raise HTTPException(status_code=404, detail="Payer not found.")
    src = Source(**body.model_dump())
    db.add(src)
    db.commit()
    db.refresh(src)
    return {"id": src.id, "name": src.name, "base_url": src.base_url, "is_active": src.is_active}


@router.patch("/sources/{source_id}", tags=["Payers & Sources"])
def update_source(source_id: int, body: SourceUpdate, db: Session = Depends(get_db)):
    src = db.get(Source, source_id)
    if not src:
        raise HTTPException(status_code=404, detail="Source not found.")
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(src, k, v)
    db.commit()
    return {"id": src.id, "is_active": src.is_active, "refresh_interval_hours": src.refresh_interval_hours}


# ---------------------------------------------------------------------------
# Ingestion & Documents
# ---------------------------------------------------------------------------

@router.post("/documents/upload", status_code=201, tags=["Ingestion & Documents"])
async def upload_document(
    file: UploadFile = File(...),
    payer_id: int = Form(...),
    title: str | None = Form(None),
    policy_identifier: str | None = Form(None),
    policy_category: str | None = Form(None),
    source_url: str | None = Form(None),
    is_sample: bool = Form(False),
    run_extraction: bool = Form(True),
    prefer_deterministic: bool = Form(False),
    db: Session = Depends(get_db),
):
    content = await file.read()
    ctype = file.content_type or "application/pdf"
    try:
        result = ingest_bytes(
            db,
            content=content,
            filename=file.filename or "policy.pdf",
            payer_id=payer_id,
            content_type=ctype,
            source_url=source_url,
            title=title,
            policy_identifier=policy_identifier,
            policy_category=policy_category,
            action_type="upload",
            is_sample=is_sample,
            run_extraction=run_extraction,
            prefer_deterministic=prefer_deterministic,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    # Automatically run normalization suggestions + variation/risk detection when extracted
    if result.get("extraction_id"):
        suggest_service_mappings(db, extraction_id=result["extraction_id"])
        detect_policy_variations(db)
        run_risk_and_ambiguity_detection(db)

    return result


@router.post("/documents/ingest-url", tags=["Ingestion & Documents"])
def ingest_from_url(body: UrlIngestRequest, db: Session = Depends(get_db)):
    try:
        result = fetch_and_ingest_url(
            db,
            url=body.url,
            payer_id=body.payer_id,
            source_id=body.source_id,
            title=body.title,
            policy_identifier=body.policy_identifier,
            policy_category=body.policy_category,
            run_extraction=body.run_extraction,
            is_sample=body.is_sample,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if result.get("extraction_id"):
        suggest_service_mappings(db, extraction_id=result["extraction_id"])
        detect_policy_variations(db)
        run_risk_and_ambiguity_detection(db)
    return result


@router.get("/documents", tags=["Ingestion & Documents"])
def list_documents(
    q: str | None = Query(None),
    payer_id: int | None = Query(None),
    category: str | None = Query(None),
    coverage_decision: str | None = Query(None),
    status: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    db: Session = Depends(get_db),
):
    query = db.query(Document, Payer).join(Payer, Document.payer_id == Payer.id)
    if payer_id:
        query = query.filter(Document.payer_id == payer_id)
    if category:
        query = query.filter(Document.policy_category == category)
    if status:
        query = query.filter(Document.status == status)
    if q:
        like = f"%{q}%"
        query = query.filter(
            or_(
                Document.title.ilike(like),
                Document.policy_identifier.ilike(like),
                Payer.name.ilike(like),
            )
        )

    total = query.count()
    rows = (
        query.order_by(desc(Document.updated_at))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    items = []
    for doc, payer in rows:
        cur_ver = (
            db.query(PolicyVersion)
            .filter(PolicyVersion.document_id == doc.id, PolicyVersion.is_current.is_(True))
            .first()
        )
        ext = None
        if cur_ver:
            ext = (
                db.query(PolicyExtraction)
                .filter(PolicyExtraction.policy_version_id == cur_ver.id)
                .order_by(desc(PolicyExtraction.id))
                .first()
            )
        if coverage_decision and (not ext or ext.coverage_decision != coverage_decision):
            continue
        items.append(
            {
                "id": doc.id,
                "title": doc.title,
                "payer_id": payer.id,
                "payer_name": payer.name,
                "payer_code": payer.code,
                "payer_type": payer.payer_type,
                "policy_identifier": doc.policy_identifier,
                "policy_category": doc.policy_category,
                "source_url": doc.source_url,
                "content_type": doc.content_type,
                "is_sample": doc.is_sample,
                "current_version_number": doc.current_version_number,
                "version_label": cur_ver.version_label if cur_ver else None,
                "effective_date": (ext.effective_date if ext else None) or (cur_ver.effective_date if cur_ver else None),
                "page_count": cur_ver.page_count if cur_ver else 0,
                "sha256_hash": cur_ver.sha256_hash if cur_ver else None,
                "status": doc.status,
                "coverage_decision": ext.coverage_decision if ext else "Unable to Determine",
                "prior_authorization_required": ext.prior_authorization_required if ext else None,
                "extraction_id": ext.id if ext else None,
                "extraction_method": ext.extraction_method if ext else None,
                "extraction_confidence": ext.extraction_confidence if ext else None,
                "human_review_status": ext.human_review_status if ext else "not_extracted",
                "updated_at": doc.updated_at.isoformat(),
            }
        )

    return {"total": total, "page": page, "page_size": page_size, "items": items}


@router.get("/documents/{document_id}", tags=["Ingestion & Documents"])
def get_document_detail(document_id: int, version_id: int | None = Query(None), db: Session = Depends(get_db)):
    doc = db.get(Document, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    payer = db.get(Payer, doc.payer_id)

    versions = (
        db.query(PolicyVersion)
        .filter(PolicyVersion.document_id == doc.id)
        .order_by(desc(PolicyVersion.version_number))
        .all()
    )
    selected_ver = (
        next((v for v in versions if v.id == version_id), None)
        if version_id
        else next((v for v in versions if v.is_current), versions[0] if versions else None)
    )

    extraction_data = None
    extracted_pages = []
    if selected_ver:
        parsed = load_extracted_json(selected_ver.extracted_text_path)
        if parsed:
            extracted_pages = parsed.get("pages", [])

        ext = (
            db.query(PolicyExtraction)
            .filter(PolicyExtraction.policy_version_id == selected_ver.id)
            .order_by(desc(PolicyExtraction.id))
            .first()
        )
        if ext:
            mappings = (
                db.query(PolicyServiceMapping, Service)
                .join(Service, PolicyServiceMapping.service_id == Service.id)
                .filter(PolicyServiceMapping.extraction_id == ext.id)
                .all()
            )
            extraction_data = {
                "id": ext.id,
                "payer_name": ext.payer_name,
                "policy_title": ext.policy_title,
                "policy_id": ext.policy_id,
                "policy_version_label": ext.policy_version_label,
                "publication_date": ext.publication_date,
                "effective_date": ext.effective_date,
                "last_updated_date": ext.last_updated_date,
                "medical_service_name": ext.medical_service_name,
                "procedure_code_references": ext.procedure_code_references or [],
                "diagnosis_code_references": ext.diagnosis_code_references or [],
                "coverage_decision": ext.coverage_decision,
                "clinical_criteria": ext.clinical_criteria or [],
                "prior_authorization_required": ext.prior_authorization_required,
                "frequency_limitations": ext.frequency_limitations,
                "age_restrictions": ext.age_restrictions,
                "exclusions": ext.exclusions or [],
                "documentation_requirements": ext.documentation_requirements or [],
                "billing_rules": ext.billing_rules or [],
                "modifier_rules": ext.modifier_rules or [],
                "reimbursement_statements": ext.reimbursement_statements or [],
                "ai_interpretation": ext.ai_interpretation,
                "extraction_method": ext.extraction_method,
                "schema_valid": ext.schema_valid,
                "extraction_confidence": ext.extraction_confidence,
                "human_review_status": ext.human_review_status,
                "flagged_uncertain_fields": ext.flagged_uncertain_fields or [],
                "evidence": [
                    {
                        "id": ev.id,
                        "field_name": ev.field_name,
                        "page_number": ev.page_number,
                        "section_heading": ev.section_heading,
                        "exact_text": ev.exact_text,
                        "source_url": ev.source_url,
                        "is_verified_in_source": ev.is_verified_in_source,
                        "is_interpretation": ev.is_interpretation,
                        "review_status": ev.review_status,
                    }
                    for ev in ext.evidence_items
                ],
                "service_mappings": [
                    {
                        "id": m.id,
                        "service_id": s.id,
                        "service_name": s.canonical_name,
                        "service_code": s.code,
                        "original_payer_terminology": m.original_payer_terminology,
                        "matching_reason": m.matching_reason,
                        "match_confidence": m.match_confidence,
                        "matched_codes": m.matched_codes or [],
                        "approval_status": m.approval_status,
                    }
                    for m, s in mappings
                ],
            }

    changes = (
        db.query(PolicyChange)
        .filter(PolicyChange.document_id == doc.id)
        .order_by(desc(PolicyChange.created_at))
        .all()
    )

    reviews = []
    if extraction_data:
        reviews = (
            db.query(ReviewAction)
            .filter(ReviewAction.entity_type == "extraction", ReviewAction.entity_id == extraction_data["id"])
            .order_by(desc(ReviewAction.created_at))
            .all()
        )

    return {
        "document": {
            "id": doc.id,
            "title": doc.title,
            "payer_id": doc.payer_id,
            "payer_name": payer.name if payer else "Unknown",
            "payer_type": payer.payer_type if payer else "commercial",
            "policy_identifier": doc.policy_identifier,
            "policy_category": doc.policy_category,
            "source_url": doc.source_url,
            "content_type": doc.content_type,
            "is_sample": doc.is_sample,
            "status": doc.status,
            "created_at": doc.created_at.isoformat(),
            "updated_at": doc.updated_at.isoformat(),
        },
        "versions": [
            {
                "id": v.id,
                "version_number": v.version_number,
                "version_label": v.version_label,
                "sha256_hash": v.sha256_hash,
                "original_filename": v.original_filename,
                "file_size_bytes": v.file_size_bytes,
                "page_count": v.page_count,
                "table_count": v.table_count,
                "ocr_used": v.ocr_used,
                "ocr_status": v.ocr_status,
                "effective_date": v.effective_date,
                "publication_date": v.publication_date,
                "retrieved_at": v.retrieved_at.isoformat(),
                "is_current": v.is_current,
            }
            for v in versions
        ],
        "selected_version_id": selected_ver.id if selected_ver else None,
        "pages": extracted_pages,
        "extraction": extraction_data,
        "changes": [
            {
                "id": c.id,
                "change_category": c.change_category,
                "field_name": c.field_name,
                "previous_rule": c.previous_rule,
                "updated_rule": c.updated_rule,
                "old_evidence": c.old_evidence,
                "new_evidence": c.new_evidence,
                "effective_date": c.effective_date,
                "potential_impact": c.potential_impact,
                "created_at": c.created_at.isoformat(),
            }
            for c in changes
        ],
        "review_history": [
            {
                "id": r.id,
                "action": r.action,
                "reviewer": r.reviewer,
                "comment": r.comment,
                "created_at": r.created_at.isoformat(),
            }
            for r in reviews
        ],
    }


@router.get("/documents/{document_id}/download", tags=["Ingestion & Documents"])
def download_original_document(document_id: int, version_id: int | None = Query(None), db: Session = Depends(get_db)):
    doc = db.get(Document, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    q = db.query(PolicyVersion).filter(PolicyVersion.document_id == document_id)
    ver = q.filter(PolicyVersion.id == version_id).first() if version_id else q.filter(PolicyVersion.is_current.is_(True)).first()
    if not ver or not Path(ver.storage_path).exists():
        raise HTTPException(status_code=404, detail="Original file not found on storage.")
    return FileResponse(path=ver.storage_path, filename=ver.original_filename, media_type=doc.content_type)


@router.post("/documents/{document_id}/re-extract", tags=["Extractions & Review"])
def re_extract_document(document_id: int, prefer_deterministic: bool = Query(False), db: Session = Depends(get_db)):
    doc = db.get(Document, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    ver = db.query(PolicyVersion).filter(PolicyVersion.document_id == document_id, PolicyVersion.is_current.is_(True)).first()
    if not ver:
        raise HTTPException(status_code=404, detail="No current version found.")
    extracted_doc = load_extracted_json(ver.extracted_text_path)
    if not extracted_doc:
        raise HTTPException(status_code=404, detail="Extracted text not found.")
    payer = db.get(Payer, doc.payer_id)

    res = run_policy_extraction(
        extracted_doc,
        fallback_payer_name=payer.name if payer else None,
        fallback_title=doc.title,
        prefer_deterministic=prefer_deterministic,
    )
    payload = res["payload"]
    ext = PolicyExtraction(
        policy_version_id=ver.id,
        payer_name=payload.payer_name,
        policy_title=payload.policy_title or doc.title,
        policy_id=payload.policy_id,
        policy_version_label=payload.policy_version,
        publication_date=payload.publication_date,
        effective_date=payload.effective_date,
        last_updated_date=payload.last_updated_date,
        medical_service_name=payload.medical_service_name,
        procedure_code_references=payload.procedure_code_references,
        diagnosis_code_references=payload.diagnosis_code_references,
        coverage_decision=payload.coverage_decision.value,
        clinical_criteria=payload.clinical_criteria,
        prior_authorization_required=payload.prior_authorization_required,
        frequency_limitations=payload.frequency_limitations,
        age_restrictions=payload.age_restrictions,
        exclusions=payload.exclusions,
        documentation_requirements=payload.documentation_requirements,
        billing_rules=payload.billing_rules,
        modifier_rules=payload.modifier_rules,
        reimbursement_statements=payload.reimbursement_statements,
        ai_interpretation=payload.ai_interpretation,
        raw_structured_json=payload.model_dump(mode="json"),
        extraction_method=res["extraction_method"],
        schema_valid=res["schema_valid"],
        extraction_confidence=payload.extraction_confidence,
        human_review_status="pending_review",
        flagged_uncertain_fields=payload.flagged_uncertain_fields,
    )
    db.add(ext)
    db.flush()
    for ev in res["verified_evidence"]:
        db.add(
            Evidence(
                extraction_id=ext.id,
                field_name=ev["field_name"],
                page_number=ev["page_number"],
                section_heading=ev["section_heading"],
                exact_text=ev["exact_text"],
                source_url=doc.source_url,
                is_verified_in_source=ev["is_verified_in_source"],
                is_interpretation=ev["is_interpretation"],
                review_status="pending",
            )
        )
    db.commit()
    suggest_service_mappings(db, extraction_id=ext.id)
    detect_policy_variations(db)
    run_risk_and_ambiguity_detection(db)
    return {
        "extraction_id": ext.id,
        "extraction_method": ext.extraction_method,
        "fallback_reason": res["fallback_reason"],
        "citation_verification_ratio": res["citation_verification_ratio"],
    }


@router.post("/extractions/{extraction_id}/review", tags=["Extractions & Review"])
def review_extraction(extraction_id: int, body: ExtractionReviewRequest, db: Session = Depends(get_db)):
    ext = db.get(PolicyExtraction, extraction_id)
    if not ext:
        raise HTTPException(status_code=404, detail="Extraction not found.")

    editable = {
        "coverage_decision",
        "prior_authorization_required",
        "frequency_limitations",
        "age_restrictions",
        "effective_date",
        "medical_service_name",
    }
    prev = {"human_review_status": ext.human_review_status}
    new_vals = {"human_review_status": body.human_review_status}

    if body.field_updates:
        for k, v in body.field_updates.items():
            if k in editable:
                prev[k] = getattr(ext, k)
                setattr(ext, k, v)
                new_vals[k] = v

    ext.human_review_status = body.human_review_status
    ext.updated_at = utcnow()

    ver = db.get(PolicyVersion, ext.policy_version_id)
    if ver:
        doc = db.get(Document, ver.document_id)
        if doc:
            doc.status = "processed" if body.human_review_status == "approved" else "review_pending"

    db.add(
        ReviewAction(
            entity_type="extraction",
            entity_id=ext.id,
            action=body.human_review_status,
            reviewer=body.reviewer,
            previous_value=prev,
            new_value=new_vals,
            comment=body.comment,
        )
    )
    db.commit()
    return {"id": ext.id, "human_review_status": ext.human_review_status}


# ---------------------------------------------------------------------------
# Services & Normalization
# ---------------------------------------------------------------------------

@router.get("/services", tags=["Normalization & Services"])
def list_services(db: Session = Depends(get_db)):
    services = db.query(Service).order_by(Service.canonical_name).all()
    return [
        {
            "id": s.id,
            "code": s.code,
            "canonical_name": s.canonical_name,
            "category": s.category,
            "description": s.description,
            "synonyms": s.synonyms or [],
            "reference_procedure_codes": s.reference_procedure_codes or [],
            "reference_diagnosis_codes": s.reference_diagnosis_codes or [],
            "mapped_policy_count": db.query(PolicyServiceMapping).filter(PolicyServiceMapping.service_id == s.id).count(),
        }
        for s in services
    ]


@router.post("/services", status_code=201, tags=["Normalization & Services"])
def create_service(body: ServiceCreate, db: Session = Depends(get_db)):
    if db.query(Service).filter(Service.code == body.code.upper()).first():
        raise HTTPException(status_code=409, detail="Service code already exists.")
    svc = Service(**body.model_dump())
    svc.code = body.code.upper()
    db.add(svc)
    db.commit()
    db.refresh(svc)
    return {"id": svc.id, "code": svc.code, "canonical_name": svc.canonical_name}


@router.post("/mappings/{mapping_id}/review", tags=["Normalization & Services"])
def review_mapping(mapping_id: int, body: MappingReviewRequest, db: Session = Depends(get_db)):
    m = db.get(PolicyServiceMapping, mapping_id)
    if not m:
        raise HTTPException(status_code=404, detail="Mapping not found.")
    prev = m.approval_status
    m.approval_status = body.approval_status
    m.reviewed_by = body.reviewer
    m.reviewed_at = utcnow()
    db.add(
        ReviewAction(
            entity_type="service_mapping",
            entity_id=m.id,
            action=body.approval_status,
            reviewer=body.reviewer,
            previous_value={"approval_status": prev},
            new_value={"approval_status": body.approval_status},
            comment=body.comment,
        )
    )
    db.commit()
    return {"id": m.id, "approval_status": m.approval_status}


# ---------------------------------------------------------------------------
# Comparison, Medicare Benchmark, Variations, Risks, Ambiguities, Changes
# ---------------------------------------------------------------------------

@router.get("/comparison/{service_id}", tags=["Comparison & Medicare"])
def compare_service(
    service_id: int,
    payer_ids: str | None = Query(None, description="Comma-separated payer IDs"),
    approved_only: bool = Query(False),
    db: Session = Depends(get_db),
):
    parsed_ids = [int(x) for x in payer_ids.split(",") if x.strip().isdigit()] if payer_ids else None
    try:
        return build_service_comparison(db, service_id, payer_ids=parsed_ids, include_suggested=not approved_only)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/medicare/benchmark", tags=["Comparison & Medicare"])
def medicare_benchmark(service_id: int | None = Query(None), db: Session = Depends(get_db)):
    services = [db.get(Service, service_id)] if service_id else db.query(Service).all()
    results = []
    for svc in services:
        if not svc:
            continue
        comp = build_service_comparison(db, svc.id, include_suggested=True)
        if not comp["policies"]:
            continue
        has_med = any(p["payer_type"] == "medicare" for p in comp["policies"])
        results.append(
            {
                "service": comp["service"],
                "has_medicare_baseline": has_med,
                "medicare_policies": [p for p in comp["policies"] if p["payer_type"] == "medicare"],
                "commercial_policies": [p for p in comp["policies"] if p["payer_type"] == "commercial"],
                "difference_count": comp["difference_count"],
                "matrix": comp["matrix"],
            }
        )
    return {
        "disclaimer": "Medicare NCD/LCD rules are presented strictly as a reference benchmark, not a universal commercial coverage mandate.",
        "benchmarks": results,
    }


@router.post("/intelligence/run", tags=["Intelligence"])
def run_all_intelligence(db: Session = Depends(get_db)):
    new_maps = suggest_service_mappings(db)
    new_vars = detect_policy_variations(db)
    risks_res = run_risk_and_ambiguity_detection(db)
    return {
        "new_service_mappings": len(new_maps),
        "new_variations": len(new_vars),
        **risks_res,
    }


@router.get("/variations", tags=["Intelligence"])
def list_variations(category: str | None = Query(None), status: str | None = Query(None), db: Session = Depends(get_db)):
    q = db.query(Variation)
    if category:
        q = q.filter(Variation.difference_category == category)
    if status:
        q = q.filter(Variation.human_review_status == status)
    rows = q.order_by(desc(Variation.created_at)).all()
    return [
        {
            "id": v.id,
            "service_id": v.service_id,
            "title": v.title,
            "payers_involved": v.payers_involved,
            "difference_category": v.difference_category,
            "description": v.description,
            "evidence_refs": v.evidence_refs,
            "confidence": v.confidence,
            "operational_significance": v.operational_significance,
            "is_medicare_divergence": v.is_medicare_divergence,
            "human_review_status": v.human_review_status,
            "created_at": v.created_at.isoformat(),
        }
        for v in rows
    ]


@router.post("/variations/{variation_id}/review", tags=["Intelligence"])
def review_variation(variation_id: int, body: FindingReviewRequest, db: Session = Depends(get_db)):
    v = db.get(Variation, variation_id)
    if not v:
        raise HTTPException(status_code=404, detail="Variation not found.")
    v.human_review_status = body.human_review_status
    db.add(
        ReviewAction(
            entity_type="variation",
            entity_id=v.id,
            action=body.human_review_status,
            reviewer=body.reviewer,
            comment=body.comment,
        )
    )
    db.commit()
    return {"id": v.id, "human_review_status": v.human_review_status}


@router.get("/risks", tags=["Intelligence"])
def list_risks(
    finding_type: str = Query("payment_integrity", pattern="^(payment_integrity|ambiguity|all)$"),
    severity: str | None = Query(None),
    db: Session = Depends(get_db),
):
    q = db.query(RiskFinding)
    if finding_type != "all":
        q = q.filter(RiskFinding.finding_type == finding_type)
    if severity:
        q = q.filter(RiskFinding.severity == severity)
    rows = q.order_by(desc(RiskFinding.created_at)).all()
    items = []
    for r in rows:
        payer = db.get(Payer, r.payer_id) if r.payer_id else None
        svc = db.get(Service, r.service_id) if r.service_id else None
        items.append(
            {
                "id": r.id,
                "finding_type": r.finding_type,
                "risk_category": r.risk_category,
                "severity": r.severity,
                "title": r.title,
                "description": r.description,
                "payer_name": payer.name if payer else None,
                "service_name": svc.canonical_name if svc else None,
                "extraction_id": r.extraction_id,
                "relevant_rules": r.relevant_rules,
                "exact_evidence": r.exact_evidence,
                "potential_impact": r.potential_impact,
                "confidence": r.confidence,
                "recommended_review_action": r.recommended_review_action,
                "disclaimer": r.disclaimer,
                "human_review_status": r.human_review_status,
                "created_at": r.created_at.isoformat(),
            }
        )
    return items


@router.post("/risks/{risk_id}/review", tags=["Intelligence"])
def review_risk(risk_id: int, body: FindingReviewRequest, db: Session = Depends(get_db)):
    r = db.get(RiskFinding, risk_id)
    if not r:
        raise HTTPException(status_code=404, detail="Risk finding not found.")
    r.human_review_status = body.human_review_status
    db.add(
        ReviewAction(
            entity_type="risk_finding",
            entity_id=r.id,
            action=body.human_review_status,
            reviewer=body.reviewer,
            comment=body.comment,
        )
    )
    db.commit()
    return {"id": r.id, "human_review_status": r.human_review_status}


@router.get("/changes", tags=["Intelligence"])
def list_policy_changes(document_id: int | None = Query(None), db: Session = Depends(get_db)):
    q = db.query(PolicyChange, Document, Payer).join(Document, PolicyChange.document_id == Document.id).join(Payer, Document.payer_id == Payer.id)
    if document_id:
        q = q.filter(PolicyChange.document_id == document_id)
    rows = q.order_by(desc(PolicyChange.created_at)).all()
    items = []
    for c, doc, payer in rows:
        fv = db.get(PolicyVersion, c.from_version_id)
        tv = db.get(PolicyVersion, c.to_version_id)
        items.append(
            {
                "id": c.id,
                "document_id": doc.id,
                "document_title": doc.title,
                "payer_name": payer.name,
                "from_version": fv.version_label if fv else str(c.from_version_id),
                "to_version": tv.version_label if tv else str(c.to_version_id),
                "change_category": c.change_category,
                "field_name": c.field_name,
                "previous_rule": c.previous_rule,
                "updated_rule": c.updated_rule,
                "old_evidence": c.old_evidence,
                "new_evidence": c.new_evidence,
                "effective_date": c.effective_date,
                "potential_impact": c.potential_impact,
                "created_at": c.created_at.isoformat(),
            }
        )
    return items


# ---------------------------------------------------------------------------
# AI Assistant
# ---------------------------------------------------------------------------

@router.post("/assistant/ask", tags=["AI Assistant"])
def assistant_ask(body: AssistantQuestionRequest, db: Session = Depends(get_db)):
    return ask_policy_assistant(db, body.question, service_id=body.service_id, payer_ids=body.payer_ids)


# ---------------------------------------------------------------------------
# Validation Center
# ---------------------------------------------------------------------------

@router.get("/validation/metrics", tags=["Validation"])
def get_validation_metrics(db: Session = Depends(get_db)):
    return compute_validation_metrics(db)


@router.get("/validation/records", tags=["Validation"])
def list_validation_records(db: Session = Depends(get_db)):
    rows = db.query(ValidationRecord).order_by(desc(ValidationRecord.created_at)).limit(200).all()
    return [
        {
            "id": r.id,
            "extraction_id": r.extraction_id,
            "field_name": r.field_name,
            "ai_value": r.ai_value,
            "ground_truth_value": r.ground_truth_value,
            "is_correct": r.is_correct,
            "citation_accurate": r.citation_accurate,
            "reviewer_name": r.reviewer_name,
            "notes": r.notes,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.post("/validation/records", status_code=201, tags=["Validation"])
def create_validation_record(body: ValidationRecordCreate, db: Session = Depends(get_db)):
    ext = db.get(PolicyExtraction, body.extraction_id)
    if not ext:
        raise HTTPException(status_code=404, detail="Extraction not found.")
    ai_val = body.ai_value
    if ai_val is None and hasattr(ext, body.field_name):
        raw = getattr(ext, body.field_name)
        ai_val = json.dumps(raw) if isinstance(raw, (list, dict)) else (str(raw) if raw is not None else None)
    rec = ValidationRecord(
        extraction_id=body.extraction_id,
        field_name=body.field_name,
        ai_value=ai_val,
        ground_truth_value=body.ground_truth_value,
        is_correct=body.is_correct,
        citation_accurate=body.citation_accurate,
        reviewer_name=body.reviewer_name,
        notes=body.notes,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return {"id": rec.id, "metrics": compute_validation_metrics(db)}


# ---------------------------------------------------------------------------
# Reports & Notifications & Logs
# ---------------------------------------------------------------------------

def _csv_response(filename: str, headers: list[str], rows: list[list]):
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    for r in rows:
        writer.writerow(["" if x is None else str(x) for x in r])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/reports/export/{report_type}", tags=["Reports"])
def export_report(report_type: str, service_id: int | None = Query(None), db: Session = Depends(get_db)):
    if report_type == "policies":
        rows = (
            db.query(Document, Payer, PolicyVersion, PolicyExtraction)
            .join(Payer, Document.payer_id == Payer.id)
            .join(PolicyVersion, PolicyVersion.document_id == Document.id)
            .outerjoin(PolicyExtraction, PolicyExtraction.policy_version_id == PolicyVersion.id)
            .filter(PolicyVersion.is_current.is_(True))
            .all()
        )
        return _csv_response(
            "payer_policies_report.csv",
            ["Document ID", "Payer", "Payer Type", "Title", "Policy ID", "Version", "Coverage", "Prior Auth", "Effective Date", "Extraction Method", "Review Status", "Sample?"],
            [
                [
                    d.id, p.name, p.payer_type, d.title, d.policy_identifier,
                    v.version_label, e.coverage_decision if e else "", e.prior_authorization_required if e else "",
                    e.effective_date if e else "", e.extraction_method if e else "",
                    e.human_review_status if e else "", d.is_sample,
                ]
                for d, p, v, e in rows
            ],
        )

    if report_type == "risks":
        risks = db.query(RiskFinding).filter(RiskFinding.finding_type == "payment_integrity").all()
        return _csv_response(
            "payment_integrity_risk_indicators.csv",
            ["ID", "Severity", "Category", "Title", "Description", "Potential Impact", "Recommended Action", "Status", "Disclaimer"],
            [[r.id, r.severity, r.risk_category, r.title, r.description, r.potential_impact, r.recommended_review_action, r.human_review_status, r.disclaimer] for r in risks],
        )

    if report_type == "variations":
        vars_ = db.query(Variation).all()
        return _csv_response(
            "policy_variations_report.csv",
            ["ID", "Category", "Significance", "Medicare Divergence", "Title", "Payers", "Description", "Review Status"],
            [[v.id, v.difference_category, v.operational_significance, v.is_medicare_divergence, v.title, ", ".join(v.payers_involved), v.description, v.human_review_status] for v in vars_],
        )

    if report_type == "changes":
        changes = db.query(PolicyChange).all()
        return _csv_response(
            "policy_changes_report.csv",
            ["ID", "Document ID", "Category", "Field", "Previous Rule", "Updated Rule", "Effective Date", "Impact"],
            [[c.id, c.document_id, c.change_category, c.field_name, c.previous_rule, c.updated_rule, c.effective_date, c.potential_impact] for c in changes],
        )

    if report_type == "validation":
        recs = db.query(ValidationRecord).all()
        return _csv_response(
            "validation_report.csv",
            ["ID", "Extraction ID", "Field", "AI Value", "Ground Truth", "Is Correct", "Citation Accurate", "Reviewer"],
            [[r.id, r.extraction_id, r.field_name, r.ai_value, r.ground_truth_value, r.is_correct, r.citation_accurate, r.reviewer_name] for r in recs],
        )

    if report_type == "comparison":
        if not service_id:
            first_svc = db.query(Service).first()
            service_id = first_svc.id if first_svc else None
        if not service_id:
            raise HTTPException(status_code=404, detail="No service available for comparison.")
        comp = build_service_comparison(db, service_id)
        headers = ["Attribute", "Difference?"] + [f"{p['payer_name']} ({p['version_label']})" for p in comp["policies"]]
        rows = []
        for row in comp["matrix"]:
            vals = []
            for p in comp["policies"]:
                val = row["values"].get(str(p["extraction_id"]))
                vals.append("; ".join(val) if isinstance(val, list) else (val or ""))
            rows.append([row["label"], "YES" if row["has_difference"] else "NO"] + vals)
        return _csv_response(f"comparison_{comp['service']['code'].lower()}.csv", headers, rows)

    raise HTTPException(status_code=400, detail=f"Unknown report_type '{report_type}'.")


@router.get("/notifications", tags=["Notifications & Logs"])
def list_notifications(db: Session = Depends(get_db)):
    rows = db.query(Notification).order_by(desc(Notification.created_at)).limit(50).all()
    return [
        {
            "id": n.id,
            "category": n.category,
            "severity": n.severity,
            "title": n.title,
            "message": n.message,
            "entity_type": n.entity_type,
            "entity_id": n.entity_id,
            "is_read": n.is_read,
            "created_at": n.created_at.isoformat(),
        }
        for n in rows
    ]


@router.post("/notifications/{notif_id}/read", tags=["Notifications & Logs"])
def mark_notification_read(notif_id: int, db: Session = Depends(get_db)):
    n = db.get(Notification, notif_id)
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found.")
    n.is_read = True
    db.commit()
    return {"id": n.id, "is_read": True}


@router.get("/logs", tags=["Notifications & Logs"])
def list_ingestion_logs(limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db)):
    logs = db.query(IngestionLog).order_by(desc(IngestionLog.created_at)).limit(limit).all()
    return [
        {
            "id": l.id,
            "source_id": l.source_id,
            "document_id": l.document_id,
            "action_type": l.action_type,
            "target_url_or_file": l.target_url_or_file,
            "status": l.status,
            "http_status": l.http_status,
            "retry_count": l.retry_count,
            "bytes_processed": l.bytes_processed,
            "sha256_hash": l.sha256_hash,
            "error_message": l.error_message,
            "created_at": l.created_at.isoformat(),
        }
        for l in logs
    ]
