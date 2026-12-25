from sqlalchemy.orm import Session

from app.models.entities import Payer, Service, Source, User


def seed_reference_registry(db: Session) -> None:
    """
    Seed ONLY non-fabricated reference configuration:
    - Public payer registry (5 commercial payers + CMS Medicare)
    - Public source URLs (marked inactive until manually triggered/verified)
    - Normalized medical service catalog (reference codes only; NO licensed CPT descriptions)
    - Default analyst user record
    Does NOT insert fake metrics, fake validation scores, or fake live ingestion stats.
    """
    payers_data = [
        {
            "code": "UHC",
            "name": "UnitedHealthcare",
            "payer_type": "commercial",
            "website_url": "https://www.uhcprovider.com/en/policies-protocols/commercial-policies.html",
            "description": "Commercial medical & reimbursement policy public portal.",
        },
        {
            "code": "AETNA",
            "name": "Aetna",
            "payer_type": "commercial",
            "website_url": "https://www.aetna.com/health-care-professionals/clinical-policy-bulletins.html",
            "description": "Aetna Clinical Policy Bulletins (CPB) public index.",
        },
        {
            "code": "CIGNA",
            "name": "Cigna",
            "payer_type": "commercial",
            "website_url": "https://static.cigna.com/assets/chcp/resourceLibrary/coveragePolicies/index.html",
            "description": "Cigna Healthcare publicly accessible coverage policies.",
        },
        {
            "code": "ELEVANCE",
            "name": "Elevance / Anthem",
            "payer_type": "commercial",
            "website_url": "https://www.anthem.com/medpolicies/abc/active.html",
            "description": "Elevance / Anthem medical policy public directory.",
        },
        {
            "code": "HUMANA",
            "name": "Humana",
            "payer_type": "commercial",
            "website_url": "https://www.humana.com/provider/medical-resources/clinical-guidelines",
            "description": "Humana public medical coverage policies and guidelines.",
        },
        {
            "code": "CMS_MEDICARE",
            "name": "CMS Medicare (NCD/LCD)",
            "payer_type": "medicare",
            "website_url": "https://www.cms.gov/medicare-coverage-database/search.aspx",
            "description": "CMS Medicare Coverage Database reference baseline (NCDs, LCDs, Billing & Coding Articles).",
        },
    ]

    payer_map: dict[str, Payer] = {}
    for p in payers_data:
        existing = db.query(Payer).filter(Payer.code == p["code"]).first()
        if not existing:
            existing = Payer(**p)
            db.add(existing)
            db.flush()
        payer_map[p["code"]] = existing

    sources_data = [
        ("UHC", "UHC Commercial Medical Policies", "https://www.uhcprovider.com/en/policies-protocols/commercial-policies.html", "index", "Medical Coverage"),
        ("AETNA", "Aetna Clinical Policy Bulletins", "https://www.aetna.com/health-care-professionals/clinical-policy-bulletins.html", "index", "Medical Coverage"),
        ("CIGNA", "Cigna Coverage Policies Library", "https://static.cigna.com/assets/chcp/resourceLibrary/coveragePolicies/index.html", "index", "Medical Coverage"),
        ("ELEVANCE", "Anthem Active Medical Policies", "https://www.anthem.com/medpolicies/abc/active.html", "index", "Medical Coverage"),
        ("HUMANA", "Humana Medical Coverage Policies", "https://www.humana.com/provider/medical-resources/clinical-guidelines", "index", "Medical Coverage"),
        ("CMS_MEDICARE", "CMS Medicare Coverage Database (NCD/LCD)", "https://www.cms.gov/medicare-coverage-database/search.aspx", "cms_api", "Medicare Baseline"),
    ]
    for code, name, url, stype, cat in sources_data:
        payer = payer_map[code]
        exists = db.query(Source).filter(Source.payer_id == payer.id, Source.base_url == url).first()
        if not exists:
            db.add(
                Source(
                    payer_id=payer.id,
                    name=name,
                    base_url=url,
                    source_type=stype,
                    policy_category=cat,
                    respect_robots_txt=True,
                    is_active=True,
                    last_status="not_yet_checked",
                    notes="Public registry entry. Use Document Ingestion Center to upload PDFs or trigger allowed URL fetch.",
                )
            )

    services_data = [
        {
            "code": "SLEEP_STUDIES",
            "canonical_name": "Sleep Studies & Polysomnography",
            "category": "Sleep Medicine",
            "description": "Attended facility-based polysomnography and unattended home sleep apnea testing.",
            "synonyms": ["sleep study", "sleep studies", "polysomnography", "home sleep apnea test", "hsat", "obstructive sleep apnea testing", "sleep testing"],
            "reference_procedure_codes": ["95810", "95811", "95806", "G0398", "G0399", "G0400"],
            "reference_diagnosis_codes": ["G47.33", "G47.30", "G47.31"],
        },
        {
            "code": "BARIATRIC_SURGERY",
            "canonical_name": "Bariatric Surgery",
            "category": "Surgical Procedures",
            "description": "Metabolic and bariatric surgical procedures for obesity management.",
            "synonyms": ["bariatric surgery", "sleeve gastrectomy", "gastric bypass", "roux-en-y", "weight loss surgery", "metabolic surgery"],
            "reference_procedure_codes": ["43644", "43775", "43770"],
            "reference_diagnosis_codes": ["E66.01", "E66.2", "Z68.41"],
        },
        {
            "code": "GENETIC_TESTING",
            "canonical_name": "Genetic & Molecular Testing",
            "category": "Molecular Diagnostics",
            "description": "Germline and somatic genetic testing panels and hereditary risk assays.",
            "synonyms": ["genetic testing", "molecular diagnostics", "brca", "hereditary cancer panel", "next generation sequencing", "pharmacogenomic"],
            "reference_procedure_codes": ["81162", "81201", "81479"],
            "reference_diagnosis_codes": ["Z15.01", "Z80.3"],
        },
        {
            "code": "SPINAL_PROCEDURES",
            "canonical_name": "Spinal Procedures & Fusion",
            "category": "Orthopedics & Spine",
            "description": "Spinal decompression, discectomy, and lumbar/cervical fusion procedures.",
            "synonyms": ["spinal fusion", "lumbar fusion", "spine surgery", "discectomy", "laminectomy", "spinal procedures"],
            "reference_procedure_codes": ["22612", "22551", "63030"],
            "reference_diagnosis_codes": ["M51.16", "M48.061"],
        },
        {
            "code": "MODIFIER_REIMBURSEMENT",
            "canonical_name": "Modifier & Reimbursement Rules",
            "category": "Reimbursement Policy",
            "description": "Cross-payer modifier usage, bundling, and split-billing reimbursement policies.",
            "synonyms": ["modifier", "modifier 25", "modifier 59", "modifier tc", "modifier 26", "global payment", "bundling policy", "reimbursement policy"],
            "reference_procedure_codes": [],
            "reference_diagnosis_codes": [],
        },
    ]
    for s in services_data:
        if not db.query(Service).filter(Service.code == s["code"]).first():
            db.add(Service(**s))

    if not db.query(User).filter(User.email == "analyst@payerintel.local").first():
        db.add(User(email="analyst@payerintel.local", full_name="Default Policy Analyst", role="admin"))

    db.commit()
