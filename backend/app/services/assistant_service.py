import json
import re
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import (
    Document,
    Evidence,
    Payer,
    PolicyExtraction,
    PolicyVersion,
    RiskFinding,
)


def _tokenize(text: str) -> set[str]:
    stop = {
        "the", "and", "for", "with", "what", "which", "this", "that", "from",
        "across", "show", "about", "does", "are", "how", "compare", "policies",
        "policy", "payers", "payer", "rule", "rules", "requirement", "requirements",
        "coverage", "decision", "differ", "differences", "latest", "version",
    }
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 2 and w not in stop}


def _retrieve_relevant_context(db: Session, question: str, payer_ids: list[int] | None = None) -> list[dict]:
    q_tokens = _tokenize(question)
    rows = (
        db.query(Evidence, PolicyExtraction, PolicyVersion, Document, Payer)
        .join(PolicyExtraction, Evidence.extraction_id == PolicyExtraction.id)
        .join(PolicyVersion, PolicyExtraction.policy_version_id == PolicyVersion.id)
        .join(Document, PolicyVersion.document_id == Document.id)
        .join(Payer, Document.payer_id == Payer.id)
        .filter(PolicyVersion.is_current.is_(True))
        .all()
    )
    low_q = question.lower()
    is_field_only_query = len(q_tokens - {"prior", "authorization", "auth", "modifier", "modifiers", "billing", "frequency", "medicare", "limit", "limits"}) == 0

    scored: list[tuple[float, dict]] = []
    for ev, ext, ver, doc, payer in rows:
        if payer_ids and payer.id not in payer_ids:
            continue
        blob = " ".join(
            filter(
                None,
                [
                    payer.name,
                    doc.title,
                    ext.medical_service_name,
                    ev.field_name,
                    ev.section_heading,
                    ev.exact_text,
                    ext.coverage_decision,
                    ext.prior_authorization_required,
                ],
            )
        )
        b_tokens = _tokenize(blob)
        overlap = len(q_tokens & b_tokens)
        # Prevent hallucinated/irrelevant matches when topic terms don't match ANY policy
        if overlap == 0 and not (is_field_only_query or payer.name.lower() in low_q):
            continue

        boost = 0.0
        if payer.name.lower() in low_q:
            boost += 2.0
        if "prior auth" in low_q and ev.field_name == "prior_authorization_required":
            boost += 2.5
        if "modifier" in low_q and ev.field_name == "modifier_rules":
            boost += 2.5
        if "billing" in low_q and ev.field_name == "billing_rules":
            boost += 2.0
        if "medicare" in low_q and payer.payer_type == "medicare":
            boost += 2.0
        if "frequency" in low_q and ev.field_name == "frequency_limitations":
            boost += 2.5
        if "coverage" in low_q and ev.field_name == "coverage_decision" and (overlap > 0 or is_field_only_query):
            boost += 2.0

        score = overlap + boost
        if score > 0:
            scored.append(
                (
                    score,
                    {
                        "evidence_id": ev.id,
                        "document_id": doc.id,
                        "extraction_id": ext.id,
                        "payer_name": payer.name,
                        "payer_type": payer.payer_type,
                        "policy_title": ext.policy_title or doc.title,
                        "policy_id": ext.policy_id or doc.policy_identifier,
                        "version_label": ver.version_label or f"v{ver.version_number}",
                        "source_url": doc.source_url,
                        "field_name": ev.field_name,
                        "page_number": ev.page_number,
                        "section_heading": ev.section_heading,
                        "exact_text": ev.exact_text,
                        "coverage_decision": ext.coverage_decision,
                        "prior_authorization_required": ext.prior_authorization_required,
                        "confidence": ext.extraction_confidence,
                        "human_review_status": ext.human_review_status,
                        "is_verified_in_source": ev.is_verified_in_source,
                        "score": score,
                    },
                )
            )
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [item for _, item in scored[:12]]


def ask_policy_assistant(db: Session, question: str, service_id: int | None = None, payer_ids: list[int] | None = None) -> dict[str, Any]:
    """
    Evidence-grounded AI Policy Assistant.
    Returns strict 8-part response format.
    Returns 'Insufficient evidence' when ingested policies do not support an answer.
    """
    contexts = _retrieve_relevant_context(db, question, payer_ids)

    if not contexts:
        return {
            "sufficient_evidence": False,
            "direct_answer": "Insufficient evidence in the currently ingested policy documents to answer this question.",
            "payer_comparison": [],
            "explanation": (
                "No ingested payer policies matched your query terms. Upload or ingest relevant public policy "
                "PDFs/HTML pages in the Document Ingestion Center, run extraction, and ask again."
            ),
            "exact_evidence": [],
            "citations": [],
            "confidence": 0.0,
            "review_status": "not_applicable",
            "facts_vs_interpretation": {
                "facts": [],
                "ai_interpretation": "Insufficient evidence — no assumptions generated.",
            },
            "assistant_mode": "evidence_retrieval_guard",
        }

    # Build payer comparison snapshot from retrieved extractions
    seen_ext = set()
    payer_comp = []
    for c in contexts:
        if c["extraction_id"] in seen_ext:
            continue
        seen_ext.add(c["extraction_id"])
        payer_comp.append(
            {
                "payer_name": c["payer_name"],
                "payer_type": c["payer_type"],
                "policy_title": c["policy_title"],
                "coverage_decision": c["coverage_decision"],
                "prior_authorization_required": c["prior_authorization_required"],
                "review_status": c["human_review_status"],
                "document_id": c["document_id"],
            }
        )

    settings = get_settings()
    top_ev = contexts[:6]
    avg_conf = round(sum(c["confidence"] for c in top_ev) / len(top_ev), 2)
    any_pending = any(c["human_review_status"] != "approved" for c in top_ev)

    # Optional LLM synthesis grounded strictly in retrieved evidence
    direct_answer = None
    explanation = None
    assistant_mode = "deterministic_evidence_synthesis"

    if settings.active_llm_provider == "llm_gemini":
        try:
            prompt = f"""Answer the healthcare policy question using ONLY the retrieved evidence below.
If the evidence does not answer the question, reply with "Insufficient evidence".
Do NOT invent payer rules or unsupported facts. Clearly separate policy facts from interpretation.

Question: {question}

Retrieved Evidence JSON:
{json.dumps(top_ev, indent=2)}

Return JSON with keys: "direct_answer" (string), "explanation" (string)."""
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_model}:generateContent"
            resp = httpx.post(
                url,
                params={"key": settings.gemini_api_key},
                json={
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"temperature": 0.0, "responseMimeType": "application/json"},
                },
                timeout=30.0,
            )
            resp.raise_for_status()
            parsed = json.loads(resp.json()["candidates"][0]["content"]["parts"][0]["text"])
            direct_answer = parsed.get("direct_answer")
            explanation = parsed.get("explanation")
            assistant_mode = "llm_gemini_grounded"
        except Exception:
            direct_answer = None

    if not direct_answer:
        low_q = question.lower()
        if "prior auth" in low_q:
            pa_lines = [
                f"{p['payer_name']}: {p['prior_authorization_required'] or 'Not specified in retrieved excerpt'}"
                for p in payer_comp
            ]
            direct_answer = "Based on retrieved policy evidence — " + "; ".join(pa_lines) + "."
        else:
            cov_lines = [f"{p['payer_name']}: {p['coverage_decision']}" for p in payer_comp]
            direct_answer = (
                f"Retrieved {len(top_ev)} relevant evidence excerpt(s) across {len(payer_comp)} policy record(s) — "
                + "; ".join(cov_lines)
                + "."
            )
        explanation = (
            "This response was synthesized directly from retrieved policy evidence rows without external LLM generation. "
            "Review the exact verbatim quotes and source page references below to verify context and exceptions."
        )

    return {
        "sufficient_evidence": True,
        "direct_answer": direct_answer,
        "payer_comparison": payer_comp,
        "explanation": explanation,
        "exact_evidence": [
            {
                "evidence_id": c["evidence_id"],
                "payer_name": c["payer_name"],
                "field_name": c["field_name"],
                "exact_text": c["exact_text"],
                "page_number": c["page_number"],
                "section_heading": c["section_heading"],
                "is_verified_in_source": c["is_verified_in_source"],
            }
            for c in top_ev
        ],
        "citations": [
            {
                "document_id": c["document_id"],
                "policy_title": c["policy_title"],
                "policy_id": c["policy_id"],
                "version_label": c["version_label"],
                "page_number": c["page_number"],
                "section_heading": c["section_heading"],
                "source_url": c["source_url"],
            }
            for c in top_ev
        ],
        "confidence": avg_conf,
        "review_status": "pending_human_review" if any_pending else "all_citations_reviewed",
        "facts_vs_interpretation": {
            "facts": [f"[{c['payer_name']}, p.{c['page_number'] or '?'}] {c['exact_text']}" for c in top_ev[:4]],
            "ai_interpretation": explanation,
        },
        "assistant_mode": assistant_mode,
    }
