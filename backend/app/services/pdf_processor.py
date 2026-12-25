import hashlib
import json
import logging
import re
import shutil
from pathlib import Path

from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

# Try importing PDF libraries cleanly
try:
    import fitz  # PyMuPDF
except Exception:  # pragma: no cover
    fitz = None

try:
    import pdfplumber
except Exception:  # pragma: no cover
    pdfplumber = None

try:
    import pytesseract
    from PIL import Image
except Exception:  # pragma: no cover
    pytesseract = None
    Image = None


def check_ocr_availability() -> dict:
    binary = shutil.which("tesseract")
    return {
        "available": bool(binary and pytesseract is not None),
        "binary_path": binary,
        "python_binding": pytesseract is not None,
    }


def compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _detect_section_headings(text: str) -> list[str]:
    headings: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or len(line) > 100 or len(line) < 3:
            continue
        if re.match(r"^(\d+(\.\d+)*\.?\s+)?[A-Z][A-Za-z0-9\s/&,()\-:]{2,70}$", line):
            if (
                line.isupper()
                or line.endswith(":")
                or re.match(r"^\d+\.\s+", line)
                or any(
                    kw in line.lower()
                    for kw in [
                        "coverage",
                        "criteria",
                        "indication",
                        "exclusion",
                        "prior auth",
                        "billing",
                        "modifier",
                        "reimbursement",
                        "documentation",
                        "frequency",
                        "age",
                        "policy",
                        "code",
                        "reference",
                        "summary",
                        "effective",
                        "revision",
                        "history",
                        "limitation",
                        "definitions",
                    ]
                )
            ):
                headings.append(line.rstrip(":"))
    # Preserve order while deduplicating
    seen = set()
    unique = []
    for h in headings:
        if h not in seen:
            seen.add(h)
            unique.append(h)
    return unique[:20]


def _extract_tables_from_pdf(file_path: Path) -> dict[int, list[list[list[str | None]]]]:
    tables_by_page: dict[int, list[list[list[str | None]]]] = {}
    if pdfplumber is None:
        return tables_by_page
    try:
        with pdfplumber.open(str(file_path)) as pdf:
            for idx, page in enumerate(pdf.pages, start=1):
                raw_tables = page.extract_tables() or []
                cleaned = []
                for tbl in raw_tables:
                    rows = [[(cell or "").strip() for cell in row] for row in tbl if row]
                    if rows:
                        cleaned.append(rows)
                if cleaned:
                    tables_by_page[idx] = cleaned
    except Exception as exc:
        logger.warning("pdfplumber table extraction warning for %s: %s", file_path.name, exc)
    return tables_by_page


def process_pdf(file_path: Path) -> dict:
    if fitz is None:
        raise RuntimeError("PyMuPDF (fitz) is not installed.")

    tables_by_page = _extract_tables_from_pdf(file_path)
    ocr_info = check_ocr_availability()
    ocr_used = False
    ocr_status = "not_needed"
    pages_output = []
    total_tables = 0

    with fitz.open(str(file_path)) as doc:
        for i, page in enumerate(doc, start=1):
            text = (page.get_text("text") or "").strip()
            page_ocr = False
            # If page has very little embedded text, attempt Tesseract OCR if available
            if len(text) < 40:
                if ocr_info["available"] and Image is not None:
                    try:
                        pix = page.get_pixmap(dpi=200)
                        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                        ocr_text = (pytesseract.image_to_string(img) or "").strip()
                        if len(ocr_text) > len(text):
                            text = ocr_text
                            ocr_used = True
                            page_ocr = True
                            ocr_status = "applied"
                    except Exception as exc:
                        logger.warning("OCR failed on page %s of %s: %s", i, file_path.name, exc)
                        ocr_status = "failed"
                else:
                    ocr_status = "needed_but_tesseract_unavailable"

            page_tables = tables_by_page.get(i, [])
            total_tables += len(page_tables)
            pages_output.append(
                {
                    "page_number": i,
                    "section_headings": _detect_section_headings(text),
                    "text": text,
                    "tables": page_tables,
                    "ocr_applied": page_ocr,
                }
            )

    return {
        "content_type": "application/pdf",
        "page_count": len(pages_output),
        "table_count": total_tables,
        "ocr_used": ocr_used,
        "ocr_status": ocr_status,
        "pages": pages_output,
        "full_text": "\n\n".join(f"--- PAGE {p['page_number']} ---\n{p['text']}" for p in pages_output),
    }


def process_html(file_path: Path) -> dict:
    raw_html = file_path.read_text(encoding="utf-8", errors="replace")
    soup = BeautifulSoup(raw_html, "lxml")

    for tag in soup(["script", "style", "noscript", "nav", "footer"]):
        tag.decompose()

    title = soup.title.get_text(strip=True) if soup.title else None
    headings = [h.get_text(" ", strip=True) for h in soup.find_all(["h1", "h2", "h3"]) if h.get_text(strip=True)]

    tables = []
    for tbl in soup.find_all("table"):
        rows = []
        for tr in tbl.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if any(cells):
                rows.append(cells)
        if rows:
            tables.append(rows)

    text_chunks = []
    for el in soup.find_all(["h1", "h2", "h3", "h4", "p", "li"]):
        txt = el.get_text(" ", strip=True)
        if txt:
            text_chunks.append(txt)
    full_text = "\n".join(text_chunks) if text_chunks else soup.get_text("\n", strip=True)

    return {
        "content_type": "text/html",
        "title": title,
        "page_count": 1,
        "table_count": len(tables),
        "ocr_used": False,
        "ocr_status": "not_needed",
        "pages": [
            {
                "page_number": 1,
                "section_headings": headings[:30],
                "text": full_text,
                "tables": tables,
                "ocr_applied": False,
            }
        ],
        "full_text": full_text,
    }


def process_document_file(file_path: Path, content_type: str) -> dict:
    suffix = file_path.suffix.lower()
    if content_type == "text/html" or suffix in {".html", ".htm"}:
        return process_html(file_path)
    return process_pdf(file_path)


def save_extracted_json(extracted: dict, out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(extracted, ensure_ascii=False, indent=2), encoding="utf-8")


def load_extracted_json(path_str: str | None) -> dict | None:
    if not path_str:
        return None
    p = Path(path_str)
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))
