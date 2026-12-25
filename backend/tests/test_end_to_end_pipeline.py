import os
import sys
from pathlib import Path

# Use isolated temporary SQLite DB for tests
TEST_DIR = Path(__file__).resolve().parent / "_tmp"
TEST_DIR.mkdir(parents=True, exist_ok=True)
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DIR / 'test_payer_intel.db'}"
os.environ["STORAGE_DIR"] = str(TEST_DIR / "storage")
os.environ["LLM_PROVIDER"] = "deterministic"  # deterministic, reproducible test runs

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402
from scripts.generate_sample_pdfs import main as generate_samples, OUT_DIR as SAMPLE_DIR  # noqa: E402
from app.core.database import Base, engine, SessionLocal  # noqa: E402
from app.services.seed_service import seed_reference_registry  # noqa: E402
from app.main import app  # noqa: E402


def setup_module(_module):
    generate_samples()
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_reference_registry(db)
    finally:
        db.close()


def test_health_and_empty_validation():
    with TestClient(app) as client:
        r = client.get("/api/health")
        assert r.status_code == 200
        data = r.json()
        assert data["database"]["connected"] is True
        assert data["status"] == "ok"

        v = client.get("/api/validation/metrics")
        assert v.status_code == 200
        assert v.json()["status"] == "Not yet validated"
        assert v.json()["extraction_precision"] is None


def test_end_to_end_pdf_workflow():
    with TestClient(app) as client:
        payers = {p["code"]: p["id"] for p in client.get("/api/payers").json()}
        assert "UHC" in payers and "AETNA" in payers and "CMS_MEDICARE" in payers

        # 1. Upload UHC v1 PDF
        uhc_v1 = SAMPLE_DIR / "synthetic_uhc_sleep_studies_v1.pdf"
        with open(uhc_v1, "rb") as f:
            r1 = client.post(
                "/api/documents/upload",
                files={"file": (uhc_v1.name, f, "application/pdf")},
                data={
                    "payer_id": str(payers["UHC"]),
                    "policy_identifier": "SYN-UHC-SLEEP-001",
                    "policy_category": "Sleep Medicine",
                    "is_sample": "true",
                    "prefer_deterministic": "true",
                },
            )
        assert r1.status_code == 201, r1.text
        d1 = r1.json()
        assert d1["status"] == "ingested"
        assert d1["page_count"] >= 1
        assert d1["table_count"] >= 1
        assert d1["extraction_id"] is not None

        # 2. Verify duplicate SHA-256 detection
        with open(uhc_v1, "rb") as f:
            dup = client.post(
                "/api/documents/upload",
                files={"file": (uhc_v1.name, f, "application/pdf")},
                data={"payer_id": str(payers["UHC"]), "policy_identifier": "SYN-UHC-SLEEP-001"},
            )
        assert dup.status_code == 201
        assert dup.json()["status"] == "duplicate"

        # 3. Verify document detail has grounded evidence
        detail = client.get(f"/api/documents/{d1['document_id']}").json()
        assert detail["extraction"]["coverage_decision"] == "Conditionally Covered"
        assert "95810" in (detail["extraction"]["procedure_code_references"] or [])
        assert len(detail["extraction"]["evidence"]) > 0
        assert any(ev["is_verified_in_source"] for ev in detail["extraction"]["evidence"])

        # 4. Upload UHC v2 PDF -> should preserve v1 & create PolicyChange rows
        uhc_v2 = SAMPLE_DIR / "synthetic_uhc_sleep_studies_v2.pdf"
        with open(uhc_v2, "rb") as f:
            r2 = client.post(
                "/api/documents/upload",
                files={"file": (uhc_v2.name, f, "application/pdf")},
                data={
                    "payer_id": str(payers["UHC"]),
                    "policy_identifier": "SYN-UHC-SLEEP-001",
                    "policy_category": "Sleep Medicine",
                    "is_sample": "true",
                    "prefer_deterministic": "true",
                },
            )
        assert r2.status_code == 201
        assert r2.json()["status"] == "new_version"
        assert r2.json()["version_number"] == 2
        assert r2.json()["changes_detected"] >= 1

        # 5. Upload Aetna & Medicare synthetic PDFs
        for fname, code, pid in [
            ("synthetic_aetna_sleep_studies_v1.pdf", "AETNA", "SYN-AETNA-CPB-004"),
            ("synthetic_cms_medicare_sleep_benchmark.pdf", "CMS_MEDICARE", "SYN-CMS-NCD-240.4"),
        ]:
            fp = SAMPLE_DIR / fname
            with open(fp, "rb") as f:
                resp = client.post(
                    "/api/documents/upload",
                    files={"file": (fp.name, f, "application/pdf")},
                    data={
                        "payer_id": str(payers[code]),
                        "policy_identifier": pid,
                        "policy_category": "Sleep Medicine",
                        "is_sample": "true",
                        "prefer_deterministic": "true",
                    },
                )
            assert resp.status_code == 201, resp.text

        # 6. Check multi-payer comparison & variations & risks & ambiguities
        services = client.get("/api/services").json()
        sleep_svc = next(s for s in services if s["code"] == "SLEEP_STUDIES")
        comp = client.get(f"/api/comparison/{sleep_svc['id']}").json()
        assert len(comp["policies"]) >= 3
        assert comp["difference_count"] >= 1

        variations = client.get("/api/variations").json()
        assert len(variations) >= 1

        risks = client.get("/api/risks?finding_type=payment_integrity").json()
        assert len(risks) >= 1
        assert "claim-level data" in risks[0]["disclaimer"].lower()

        ambiguities = client.get("/api/risks?finding_type=ambiguity").json()
        assert len(ambiguities) >= 1

        changes = client.get("/api/changes").json()
        assert len(changes) >= 1

        # 7. Check grounded AI assistant (supported + unsupported guard)
        ans = client.post("/api/assistant/ask", json={"question": "Which payers require prior authorization for sleep studies?"}).json()
        assert ans["sufficient_evidence"] is True
        assert len(ans["citations"]) >= 1

        unsup = client.post("/api/assistant/ask", json={"question": "What is the coverage rule for quantum teleportation surgery?"}).json()
        assert unsup["sufficient_evidence"] is False
        assert "Insufficient evidence" in unsup["direct_answer"]

        # 8. Check CSV export
        csv_resp = client.get("/api/reports/export/policies")
        assert csv_resp.status_code == 200
        assert "text/csv" in csv_resp.headers["content-type"]
        assert "SYN-UHC-SLEEP-001" in csv_resp.text

        # 9. Human review audit trail + validation record real math
        ext_id = detail["extraction"]["id"]
        rev = client.post(
            f"/api/extractions/{ext_id}/review",
            json={"human_review_status": "approved", "reviewer": "qa_analyst", "comment": "Verified against page 1"},
        )
        assert rev.status_code == 200

        vr = client.post(
            "/api/validation/records",
            json={
                "extraction_id": ext_id,
                "field_name": "coverage_decision",
                "ground_truth_value": "Conditionally Covered",
                "is_correct": True,
                "citation_accurate": True,
                "reviewer_name": "qa_analyst",
            },
        )
        assert vr.status_code == 201
        metrics = vr.json()["metrics"]
        assert metrics["extraction_precision"] == 1.0
        assert metrics["citation_accuracy"] == 1.0
        assert metrics["status"].startswith("Preliminary")
