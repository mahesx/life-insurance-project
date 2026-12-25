"""
Generates clearly watermarked SYNTHETIC sample payer policy PDFs for end-to-end testing.
These are NOT official payer documents and contain NO copyrighted CPT descriptions or InterQual/MCG criteria.
"""
from pathlib import Path
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

OUT_DIR = Path(__file__).resolve().parents[2] / "sample_data"


def _build_pdf(filename: str, sections: list[tuple[str, list[str]]], header_meta: list[tuple[str, str]], table_rows: list[list[str]] | None = None):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / filename
    doc = SimpleDocTemplate(str(path), pagesize=letter, topMargin=48, bottomMargin=48, leftMargin=50, rightMargin=50)
    styles = getSampleStyleSheet()
    wm_style = ParagraphStyle("wm", parent=styles["Normal"], textColor=colors.HexColor("#B45309"), fontSize=8, spaceAfter=8)
    title_style = ParagraphStyle("t", parent=styles["Heading1"], textColor=colors.HexColor("#0F172A"), fontSize=15, spaceAfter=8)
    h_style = ParagraphStyle("h", parent=styles["Heading2"], textColor=colors.HexColor("#0F4C5C"), fontSize=11, spaceBefore=12, spaceAfter=4)
    b_style = ParagraphStyle("b", parent=styles["Normal"], textColor=colors.HexColor("#1E293B"), fontSize=9.5, leading=13, spaceAfter=4)

    story = [
        Paragraph("SYNTHETIC SAMPLE POLICY FOR TESTING ONLY — NOT AN OFFICIAL PAYER DOCUMENT", wm_style),
        Paragraph(header_meta[0][1], title_style),
    ]
    for k, v in header_meta[1:]:
        story.append(Paragraph(f"{k}: {v}", b_style))
    story.append(Spacer(1, 8))

    for heading, lines in sections:
        story.append(Paragraph(heading, h_style))
        for ln in lines:
            story.append(Paragraph(ln, b_style))

    if table_rows:
        story.append(Spacer(1, 10))
        story.append(Paragraph("Reference Code Table (Codes Only — No Licensed CPT Descriptions):", h_style))
        t = Table(table_rows, colWidths=[110, 140, 230])
        t.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E2E8F0")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                    ("PADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(t)

    doc.build(story)
    return path


def main():
    files = [
        _build_pdf(
            "synthetic_uhc_sleep_studies_v1.pdf",
            header_meta=[
                ("Policy Title", "Sleep Studies and Polysomnography — Commercial Policy (Synthetic v1)"),
                ("Payer", "UnitedHealthcare"),
                ("Policy ID", "SYN-UHC-SLEEP-001"),
                ("Version", "1.0"),
                ("Medical Service", "Sleep Studies and Polysomnography"),
                ("Publication Date", "2026-01-10"),
                ("Effective Date", "2026-02-01"),
            ],
            sections=[
                ("Coverage Decision:", [
                    "Attended facility-based polysomnography is conditionally covered when criteria for suspected obstructive sleep apnea are met.",
                ]),
                ("Prior Authorization:", [
                    "Prior authorization is required for attended facility-based polysomnography (Codes: 95810, 95811).",
                    "Unattended home sleep apnea testing (Code: 95806) does not require prior authorization for uncomplicated adult patients.",
                ]),
                ("Clinical Criteria:", [
                    "Patient is 18 years of age or older with documented symptoms of obstructive sleep apnea.",
                    "Diagnosis code reference must include G47.33 or G47.30 supported by clinical evaluation notes.",
                    "Home sleep apnea testing is preferred first-line unless significant cardiopulmonary comorbidity is present.",
                ]),
                ("Frequency Limitations:", [
                    "Repeat diagnostic sleep study is limited to once per 12 months unless a clinically significant change occurs.",
                ]),
                ("Exclusions:", [
                    "Routine screening sleep studies in asymptomatic individuals are not covered.",
                    "Unattended sleep testing for pediatric patients under 18 years of age is not covered under this policy.",
                ]),
                ("Documentation Requirements:", [
                    "Submit physician sleep evaluation record documenting daytime sleepiness score and physical exam.",
                ]),
                ("Billing and Modifier Rules:", [
                    "Technical and professional components billed separately must append modifier TC or modifier 26.",
                    "Split-night evaluation and titration are bundled as a single payable session per night.",
                ]),
            ],
            table_rows=[
                ["Code Reference", "Code System", "Internal Category Label"],
                ["95810", "Procedure Code Ref", "Facility sleep study"],
                ["95811", "Procedure Code Ref", "Split-night sleep study"],
                ["95806", "Procedure Code Ref", "Home sleep apnea test"],
                ["G47.33", "ICD-10 Ref", "OSA diagnosis ref"],
            ],
        ),
        _build_pdf(
            "synthetic_uhc_sleep_studies_v2.pdf",
            header_meta=[
                ("Policy Title", "Sleep Studies and Polysomnography — Commercial Policy (Synthetic v2)"),
                ("Payer", "UnitedHealthcare"),
                ("Policy ID", "SYN-UHC-SLEEP-001"),
                ("Version", "2.0"),
                ("Medical Service", "Sleep Studies and Polysomnography"),
                ("Publication Date", "2026-08-01"),
                ("Effective Date", "2026-09-01"),
                ("Last Updated", "2026-08-01"),
            ],
            sections=[
                ("Coverage Decision:", [
                    "Attended facility-based polysomnography is conditionally covered when criteria for suspected obstructive sleep apnea are met.",
                ]),
                ("Prior Authorization:", [
                    "Prior authorization is required for both attended polysomnography and unattended home sleep apnea testing.",
                ]),
                ("Clinical Criteria:", [
                    "Patient is 18 years of age or older with documented symptoms of obstructive sleep apnea and adequate trial of conservative hygiene guidance.",
                    "Diagnosis code reference must include G47.33.",
                ]),
                ("Frequency Limitations:", [
                    "Repeat diagnostic sleep study is limited to once per 24 months unless documented weight change exceeding 10 percent occurs.",
                ]),
                ("Exclusions:", [
                    "Routine screening sleep studies in asymptomatic individuals are not covered.",
                ]),
                ("Billing and Modifier Rules:", [
                    "Technical and professional components billed separately must append modifier TC or modifier 26.",
                    "Modifier 59 is required only when distinct separate procedural services are documented.",
                ]),
            ],
        ),
        _build_pdf(
            "synthetic_aetna_sleep_studies_v1.pdf",
            header_meta=[
                ("Policy Title", "Obstructive Sleep Apnea Testing Bulletin (Synthetic)"),
                ("Payer", "Aetna"),
                ("Policy ID", "SYN-AETNA-CPB-004"),
                ("Version", "1.0"),
                ("Medical Service", "Home Sleep Apnea Test and Polysomnography"),
                ("Publication Date", "2026-03-01"),
                ("Effective Date", "2026-04-01"),
            ],
            sections=[
                ("Coverage Decision:", [
                    "Home sleep apnea testing is covered for adults with high pretest probability of obstructive sleep apnea.",
                ]),
                ("Prior Authorization:", [
                    "Prior authorization is not required for home sleep apnea test codes 95806 or G0399.",
                ]),
                ("Clinical Criteria:", [
                    "Adults aged 18 years and older with witnessed apnea or habitual snoring.",
                    "Diagnosis code references: G47.33, G47.31.",
                    "Coverage is evaluated on a case-by-case basis for complex neuromuscular disorders.",
                ]),
                ("Frequency Limitations:", [
                    "Repeat study is limited to once every 3 years unless therapy failure is documented.",
                ]),
                ("Billing and Modifier Rules:", [
                    "Global billing is expected when one entity provides both equipment and interpretation.",
                    "Use modifier 26 only for professional interpretation when equipment is owned by another entity.",
                ]),
            ],
        ),
        _build_pdf(
            "synthetic_cms_medicare_sleep_benchmark.pdf",
            header_meta=[
                ("Policy Title", "Medicare Reference Benchmark — Sleep Testing (Synthetic NCD Style)"),
                ("Payer", "CMS Medicare (NCD/LCD)"),
                ("Policy ID", "SYN-CMS-NCD-240.4"),
                ("Version", "1.0"),
                ("Medical Service", "Sleep Studies and Polysomnography"),
                ("Publication Date", "2025-11-15"),
                ("Effective Date", "2026-01-01"),
            ],
            sections=[
                ("Coverage Decision:", [
                    "Diagnostic sleep testing is conditionally covered when reasonable and necessary to diagnose obstructive sleep apnea.",
                ]),
                ("Prior Authorization:", [
                    "Prior authorization is not required under the Medicare fee-for-service reference baseline.",
                ]),
                ("Clinical Criteria:", [
                    "Applicable ICD-10 diagnosis code reference: G47.33.",
                    "Testing may be ordered by the treating practitioner prior to PAP therapy initiation.",
                ]),
                ("Frequency Limitations:", [
                    "Repeat testing is covered only when clinical circumstances change substantially.",
                ]),
                ("Billing and Modifier Rules:", [
                    "Submit procedure codes 95810, 95811, G0398, G0399, or G0400 with appropriate site-of-service coding.",
                    "Do not unbundle scoring or technologist attendance from the global sleep study code.",
                ]),
            ],
        ),
    ]
    for f in files:
        print(f"Generated: {f}")


if __name__ == "__main__":
    main()
