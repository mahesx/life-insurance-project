import logging
import re
import time
from pathlib import Path
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import (
    Document,
    Evidence,
    IngestionLog,
    Notification,
    Payer,
    PolicyChange,
    PolicyExtraction,
    PolicyVersion,
    Source,
)
from app.services.extraction_engine import run_policy_extraction
from app.services.pdf_processor import compute_sha256, process_document_file, save_extracted_json

logger = logging.getLogger(__name__)

# Simple in-memory per-domain rate limiter
_LAST_REQUEST_BY_DOMAIN: dict[str, float] = {}

ALLOWED_EXTENSIONS = {".pdf", ".html", ".htm"}


def _sanitize_filename(name: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9._\-]", "_", name)
    return clean[:120] or "policy_document.pdf"


def _check_robots_txt(url: str, user_agent: str) -> bool:
    parsed = urlparse(url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    rp = RobotFileParser()
    try:
        resp = httpx.get(robots_url, headers={"User-Agent": user_agent}, timeout=8.0, follow_redirects=True)
        if resp.status_code == 200:
            rp.parse(resp.text.splitlines())
            return rp.can_fetch(user_agent, url)
        return True
    except Exception:
        # If robots.txt cannot be reached, allow conservatively with rate limit logged
        return True


def _enforce_rate_limit(domain: str, min_interval: float) -> None:
    now = time.monotonic()
    last = _LAST_REQUEST_BY_DOMAIN.get(domain, 0.0)
    wait = min_interval - (now - last)
    if wait > 0:
        time.sleep(min(wait, 5.0))
    _LAST_REQUEST_BY_DOMAIN[domain] = time.monotonic()


def _create_notification(
    db: Session,
    category: str,
    title: str,
    message: str,
    severity: str = "info",
    entity_type: str | None = None,
    entity_id: int | None = None,
) -> None:
    db.add(
        Notification(
            category=category,
            severity=severity,
            title=title,
            message=message,
            entity_type=entity_type,
            entity_id=entity_id,
        )
    )


def _compute_version_changes(db: Session, document: Document, old_version: PolicyVersion, new_version: PolicyVersion) -> int:
    old_ext = (
        db.query(PolicyExtraction)
        .filter(PolicyExtraction.policy_version_id == old_version.id)
        .order_by(PolicyExtraction.id.desc())
        .first()
    )
    new_ext = (
        db.query(PolicyExtraction)
        .filter(PolicyExtraction.policy_version_id == new_version.id)
        .order_by(PolicyExtraction.id.desc())
        .first()
    )
    if not old_ext or not new_ext:
        return 0

    def _ev_text(ext: PolicyExtraction, field: str) -> str | None:
        ev = next((e for e in ext.evidence_items if e.field_name == field), None)
        return ev.exact_text if ev else None

    fields_to_compare = [
        ("coverage_decision", "Coverage Change", "Review impacted coverage rules and downstream determinations."),
        ("prior_authorization_required", "Prior Authorization Change", "Update prior authorization intake workflows."),
        ("frequency_limitations", "Frequency Limit Change", "Check claim frequency edit thresholds."),
        ("effective_date", "Effective Date Change", "Verify applicability window against effective date."),
        ("clinical_criteria", "Clinical Criteria Change", "Review eligibility checklist updates."),
        ("billing_rules", "Billing Rule Change", "Validate billing edit alignment."),
        ("modifier_rules", "Modifier Rule Change", "Audit modifier requirement alignment."),
        ("exclusions", "Exclusion Change", "Review newly added or removed policy exclusions."),
    ]

    count = 0
    for field_name, category, impact in fields_to_compare:
        old_val = getattr(old_ext, field_name)
        new_val = getattr(new_ext, field_name)
        if old_val != new_val:
            db.add(
                PolicyChange(
                    document_id=document.id,
                    from_version_id=old_version.id,
                    to_version_id=new_version.id,
                    change_category=category,
                    field_name=field_name,
                    previous_rule=str(old_val) if old_val is not None else None,
                    updated_rule=str(new_val) if new_val is not None else None,
                    old_evidence=_ev_text(old_ext, field_name),
                    new_evidence=_ev_text(new_ext, field_name),
                    effective_date=new_ext.effective_date,
                    potential_impact=impact,
                )
            )
            count += 1
    return count


def ingest_bytes(
    db: Session,
    *,
    content: bytes,
    filename: str,
    payer_id: int,
    content_type: str = "application/pdf",
    source_id: int | None = None,
    source_url: str | None = None,
    title: str | None = None,
    policy_identifier: str | None = None,
    policy_category: str | None = None,
    action_type: str = "upload",
    is_sample: bool = False,
    run_extraction: bool = True,
    prefer_deterministic: bool = False,
    http_status: int | None = None,
) -> dict:
    settings = get_settings()
    payer = db.get(Payer, payer_id)
    if not payer:
        raise ValueError(f"Payer id {payer_id} not found.")

    max_bytes = settings.max_upload_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise ValueError(f"File exceeds maximum allowed size of {settings.max_upload_mb} MB.")
    if len(content) == 0:
        raise ValueError("Uploaded file is empty.")

    safe_name = _sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        if content_type == "text/html":
            ext = ".html"
            safe_name += ".html"
        elif content_type == "application/pdf":
            ext = ".pdf"
            safe_name += ".pdf"
        else:
            raise ValueError(f"Unsupported file extension '{ext}'. Allowed: PDF, HTML.")

    sha256 = compute_sha256(content)

    # Check exact duplicate across all stored versions
    existing_ver = db.query(PolicyVersion).filter(PolicyVersion.sha256_hash == sha256).first()
    if existing_ver:
        log = IngestionLog(
            source_id=source_id,
            document_id=existing_ver.document_id,
            action_type=action_type,
            target_url_or_file=source_url or safe_name,
            status="duplicate",
            http_status=http_status,
            bytes_processed=len(content),
            sha256_hash=sha256,
            error_message=f"Exact SHA-256 duplicate of document #{existing_ver.document_id} v{existing_ver.version_number}.",
        )
        db.add(log)
        db.commit()
        return {
            "status": "duplicate",
            "document_id": existing_ver.document_id,
            "policy_version_id": existing_ver.id,
            "sha256_hash": sha256,
            "message": "Duplicate document detected via SHA-256 hash; existing historical record preserved.",
        }

    # Check if this is a NEW VERSION of an existing logical document (matching payer + policy_identifier OR payer + source_url)
    document = None
    previous_current_version = None
    if policy_identifier:
        document = (
            db.query(Document)
            .filter(Document.payer_id == payer_id, Document.policy_identifier == policy_identifier)
            .first()
        )
    if not document and source_url:
        document = (
            db.query(Document)
            .filter(Document.payer_id == payer_id, Document.source_url == source_url)
            .first()
        )

    if document:
        previous_current_version = (
            db.query(PolicyVersion)
            .filter(PolicyVersion.document_id == document.id, PolicyVersion.is_current.is_(True))
            .first()
        )
        if previous_current_version:
            previous_current_version.is_current = False
        new_version_num = document.current_version_number + 1
        document.current_version_number = new_version_num
        is_new_version = True
    else:
        new_version_num = 1
        document = Document(
            payer_id=payer_id,
            source_id=source_id,
            title=title or Path(safe_name).stem.replace("_", " ").replace("-", " ").title(),
            policy_identifier=policy_identifier,
            policy_category=policy_category,
            source_url=source_url,
            content_type="text/html" if ext in {".html", ".htm"} else "application/pdf",
            is_sample=is_sample,
            current_version_number=1,
            status="ingested",
        )
        db.add(document)
        db.flush()
        is_new_version = False

    # Persist original file separately from extracted JSON
    orig_dir = settings.storage_path / "originals" / str(document.id)
    orig_dir.mkdir(parents=True, exist_ok=True)
    orig_path = orig_dir / f"v{new_version_num}_{sha256[:10]}_{safe_name}"
    orig_path.write_bytes(content)

    # Extract text, headings, page numbers, tables, optional OCR
    extracted_doc = process_document_file(orig_path, document.content_type)
    ext_dir = settings.storage_path / "extracted" / str(document.id)
    ext_dir.mkdir(parents=True, exist_ok=True)
    ext_path = ext_dir / f"v{new_version_num}_{sha256[:10]}.json"
    save_extracted_json(extracted_doc, ext_path)

    version = PolicyVersion(
        document_id=document.id,
        version_number=new_version_num,
        version_label=f"v{new_version_num}",
        sha256_hash=sha256,
        original_filename=safe_name,
        storage_path=str(orig_path),
        extracted_text_path=str(ext_path),
        file_size_bytes=len(content),
        page_count=extracted_doc.get("page_count", 0),
        table_count=extracted_doc.get("table_count", 0),
        ocr_used=bool(extracted_doc.get("ocr_used", False)),
        ocr_status=extracted_doc.get("ocr_status", "not_needed"),
        is_current=True,
    )
    db.add(version)
    db.flush()

    extraction_id = None
    changes_detected = 0

    if run_extraction:
        extraction_result = run_policy_extraction(
            extracted_doc,
            fallback_payer_name=payer.name,
            fallback_title=title,
            prefer_deterministic=prefer_deterministic,
        )
        payload = extraction_result["payload"]

        # Update version metadata from extracted dates (never overwriting original files)
        version.publication_date = payload.publication_date
        version.effective_date = payload.effective_date
        version.last_updated_date = payload.last_updated_date
        if payload.policy_version:
            version.version_label = payload.policy_version
        if payload.policy_title and not title:
            document.title = payload.policy_title[:300]
        if payload.policy_id and not document.policy_identifier:
            document.policy_identifier = payload.policy_id[:120]

        ext_record = PolicyExtraction(
            policy_version_id=version.id,
            payer_name=payload.payer_name or payer.name,
            policy_title=payload.policy_title or document.title,
            policy_id=payload.policy_id or document.policy_identifier,
            policy_version_label=payload.policy_version or version.version_label,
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
            extraction_method=extraction_result["extraction_method"],
            schema_valid=extraction_result["schema_valid"],
            extraction_confidence=payload.extraction_confidence,
            human_review_status="pending_review",
            flagged_uncertain_fields=payload.flagged_uncertain_fields,
        )
        db.add(ext_record)
        db.flush()
        extraction_id = ext_record.id

        for ev in extraction_result["verified_evidence"]:
            db.add(
                Evidence(
                    extraction_id=ext_record.id,
                    field_name=ev["field_name"],
                    page_number=ev["page_number"],
                    section_heading=ev["section_heading"],
                    exact_text=ev["exact_text"],
                    source_url=source_url,
                    is_verified_in_source=ev["is_verified_in_source"],
                    is_interpretation=ev["is_interpretation"],
                    review_status="pending",
                )
            )
        db.flush()
        document.status = "review_pending"

        if is_new_version and previous_current_version:
            changes_detected = _compute_version_changes(db, document, previous_current_version, version)

    db.add(
        IngestionLog(
            source_id=source_id,
            document_id=document.id,
            action_type=action_type,
            target_url_or_file=source_url or safe_name,
            status="success",
            http_status=http_status,
            bytes_processed=len(content),
            sha256_hash=sha256,
        )
    )

    if is_new_version:
        _create_notification(
            db,
            category="policy_updated",
            severity="warning" if changes_detected else "info",
            title=f"Policy updated: {document.title}",
            message=f"Ingested v{new_version_num} for {payer.name}. Detected {changes_detected} structured change(s).",
            entity_type="document",
            entity_id=document.id,
        )
    else:
        _create_notification(
            db,
            category="new_policy",
            severity="info",
            title=f"New policy ingested: {document.title}",
            message=f"Ingested document for {payer.name} ({version.page_count} page(s), pending human review).",
            entity_type="document",
            entity_id=document.id,
        )

    db.commit()

    return {
        "status": "new_version" if is_new_version else "ingested",
        "document_id": document.id,
        "policy_version_id": version.id,
        "version_number": new_version_num,
        "extraction_id": extraction_id,
        "sha256_hash": sha256,
        "page_count": version.page_count,
        "table_count": version.table_count,
        "ocr_used": version.ocr_used,
        "ocr_status": version.ocr_status,
        "changes_detected": changes_detected,
    }


def fetch_and_ingest_url(
    db: Session,
    *,
    url: str,
    payer_id: int,
    source_id: int | None = None,
    title: str | None = None,
    policy_identifier: str | None = None,
    policy_category: str | None = None,
    run_extraction: bool = True,
    is_sample: bool = False,
) -> dict:
    settings = get_settings()
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise ValueError("Only public http:// and https:// URLs are allowed.")

    respect_robots = True
    if source_id:
        src = db.get(Source, source_id)
        if src:
            respect_robots = src.respect_robots_txt

    if respect_robots and not _check_robots_txt(url, settings.ingestion_user_agent):
        db.add(
            IngestionLog(
                source_id=source_id,
                action_type="url_fetch",
                target_url_or_file=url,
                status="skipped_robots",
                error_message="Disallowed by target site robots.txt policy.",
            )
        )
        db.commit()
        return {"status": "skipped_robots", "message": "URL disallowed by robots.txt."}

    _enforce_rate_limit(parsed.netloc, settings.ingestion_rate_limit_seconds)

    last_err = None
    for attempt in range(settings.ingestion_max_retries + 1):
        try:
            with httpx.Client(
                follow_redirects=True,
                timeout=settings.ingestion_timeout_seconds,
                headers={"User-Agent": settings.ingestion_user_agent},
            ) as client:
                resp = client.get(url)
                if resp.status_code in {401, 403}:
                    raise ValueError(f"Access denied (HTTP {resp.status_code}). Login-protected portals are never bypassed.")
                resp.raise_for_status()
                ctype = (resp.headers.get("content-type") or "").split(";")[0].strip().lower()
                if "pdf" in ctype or url.lower().endswith(".pdf"):
                    norm_ctype = "application/pdf"
                    fname = Path(parsed.path).name or "policy.pdf"
                    if not fname.lower().endswith(".pdf"):
                        fname += ".pdf"
                else:
                    norm_ctype = "text/html"
                    fname = Path(parsed.path).name or "policy.html"
                    if not fname.lower().endswith((".html", ".htm")):
                        fname += ".html"

                result = ingest_bytes(
                    db,
                    content=resp.content,
                    filename=fname,
                    payer_id=payer_id,
                    content_type=norm_ctype,
                    source_id=source_id,
                    source_url=url,
                    title=title,
                    policy_identifier=policy_identifier,
                    policy_category=policy_category,
                    action_type="url_fetch",
                    is_sample=is_sample,
                    run_extraction=run_extraction,
                    http_status=resp.status_code,
                )
                if source_id:
                    src = db.get(Source, source_id)
                    if src:
                        from app.models.entities import utcnow
                        src.last_checked_at = utcnow()
                        src.last_status = result["status"]
                        db.commit()
                return result
        except Exception as exc:
            last_err = exc
            if isinstance(exc, ValueError):
                break
            time.sleep(1.0 * (attempt + 1))

    db.add(
        IngestionLog(
            source_id=source_id,
            action_type="url_fetch",
            target_url_or_file=url,
            status="failed",
            retry_count=settings.ingestion_max_retries,
            error_message=str(last_err),
        )
    )
    _create_notification(
        db,
        category="ingestion_failure",
        severity="critical",
        title="Policy URL ingestion failed",
        message=f"Could not fetch {url}: {last_err}",
    )
    db.commit()
    return {"status": "failed", "error": str(last_err)}
