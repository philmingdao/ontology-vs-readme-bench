"""Deterministic builder for the 180-file opaque DMS corpus (75 PDF + 75 DOCX + 30 PNG)."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from docx import Document
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from v2bench.world_model import (
    CERTIFICATES,
    CONTRACTS,
    DMS_MANIFEST,
    INVOICE_DOCS,
    ORGS,
    PO_REQUESTS,
    PRODUCTS,
    QUARTERLY_METRICS,
    dms_path,
)

HELVETICA = "/System/Library/Fonts/Helvetica.ttc"
MENLO = "/System/Library/Fonts/Menlo.ttc"


def _font(path: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default()


# ---------------------------------------------------------------------------
# PDF Helpers (75 PDFs total)
# ---------------------------------------------------------------------------

def _write_pdf(path: Path, title: str, subtitle: str, paragraphs: Iterable[str], table_rows: list[list[str]] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(path), pagesize=LETTER, leftMargin=54, rightMargin=54, topMargin=50, bottomMargin=50)
    styles = getSampleStyleSheet()
    story = [
        Paragraph(f"<b>{title}</b>", styles["Title"]),
        Paragraph(subtitle, styles["Italic"]),
        Spacer(1, 12),
    ]
    for p in paragraphs:
        story.append(Paragraph(p, styles["BodyText"]))
        story.append(Spacer(1, 8))
    if table_rows:
        story.append(Spacer(1, 6))
        tbl = Table(table_rows, repeatRows=1)
        tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#164E63")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.whitesmoke, colors.white]),
                    ("PADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        story.append(tbl)
    doc.build(story)


def _build_pdfs(corpus_dir: Path) -> list[Path]:
    created: list[Path] = []

    # 1-8: Active Master Agreements (with governance / arbitration & force-majeure clauses)
    arbitration_cities = {
        "CTR-01": "Hong Kong",
        "CTR-02": "Singapore",
        "CTR-03": "Geneva",
        "CTR-04": "Chicago",
        "CTR-05": "Toronto",
        "CTR-06": "Singapore",
        "CTR-07": "Vienna",
        "CTR-08": "Chicago",
    }
    for ctr in CONTRACTS.values():
        org = ORGS[ctr.entity_id]
        out = corpus_dir / ctr.pdf_file
        fm_days = 30
        arb_city = arbitration_cities[ctr.contract_id]
        _write_pdf(
            out,
            f"MASTER AGREEMENT {ctr.contract_id} (DMS: {out.stem})",
            f"Counterparty: {org.legal_name} ({org.role.upper()}) | Effective Date: {ctr.effective_date}",
            [
                f"This Master Commercial Agreement ({ctr.contract_id}) is entered into between Meridian Industrial & MedTech Corp. and {org.legal_name} (Country: {org.country}).",
                f"1. Payment Terms: Net {ctr.payment_terms_days} days from verified invoice receipt date.",
                f"2. Annual Spend / Credit Cap: USD {ctr.annual_cap:,.2f} per calendar year unless modified by an executed bilateral Amendment.",
                f"3. Volume Rebate / Discount: Standard {ctr.discount_pct:.1f}% rebate applied on eligible settled volume.",
                f"4. Governing Law & Appendix B Arbitration Seat: Any unresolved commercial dispute shall be submitted to binding arbitration seated in {arb_city}.",
                f"5. Force Majeure Notice Clause: Affected party must deliver written notice within {fm_days} calendar days unless shortened or extended by executed Amendment.",
                "6. Precedence: Fully executed bilateral Amendments referencing this Agreement ID supersede conflicting commercial clauses; unsigned discussion drafts have zero legal effect.",
            ],
            [
                ["Clause", "Master Value", "Effective Date"],
                ["Payment Terms", f"Net {ctr.payment_terms_days} Days", ctr.effective_date],
                ["Annual Cap (USD)", f"${ctr.annual_cap:,.2f}", ctr.effective_date],
                ["Discount Rate", f"{ctr.discount_pct:.1f}%", ctr.effective_date],
                ["Arbitration Seat", arb_city, ctr.effective_date],
                ["Force Majeure Notice", f"{fm_days} Days", ctr.effective_date],
            ],
        )
        created.append(out)

    # 9-13: 5 Executed Bilateral Amendments (includes 2-stage CTR-06 chain & AMD-01A FM notice 14 days)
    exec_amendments = [
        ("AMD-01A", "AMD_01A", "CTR-01", "2026-03-01", 45, 60, 300000.0, 220000.0, 4.0, 6.5, "Force Majeure notice window shortened from 30 days to 14 calendar days."),
        ("AMD-02", "AMD_02", "CTR-03", "2026-04-15", 30, 45, 400000.0, 450000.0, 5.0, 8.0, "Volume discount tier upgraded to 8.0% alongside annual cap increase."),
        ("AMD-03A", "AMD_03A", "CTR-06", "2026-02-10", 30, 45, 600000.0, 680000.0, 5.0, 6.0, "First interim bilateral amendment to CTR-06 (later superseded by executed AMD-03B dated 2026-05-01)."),
        ("AMD-03B", "AMD_03B", "CTR-06", "2026-05-01", 45, 60, 680000.0, 750000.0, 6.0, 7.0, "Second and latest executed bilateral amendment to CTR-06, superseding both Master CTR-06 and interim AMD-03A."),
        ("AMD-04", "AMD_04", "CTR-08", "2026-02-15", 30, 30, 480000.0, 540000.0, 4.0, 6.0, "Expanded Summit Foundry annual scope cap effective February 15, 2026."),
    ]
    for amd_id, key, cid, eff_dt, old_d, new_d, old_c, new_c, old_disc, new_disc, note in exec_amendments:
        ctr = CONTRACTS[cid]
        org = ORGS[ctr.entity_id]
        out = corpus_dir / dms_path(key)
        extra_paras = [note]
        if amd_id == "AMD-01A":
            extra_paras.append("Superseding Clause D (Force Majeure Written Notice): Written notice deadline is strictly reduced from 30 calendar days to 14 calendar days.")
        _write_pdf(
            out,
            f"EXECUTED AMENDMENT {amd_id} TO {cid} (DMS: {out.stem})",
            f"Status: EXECUTED & COUNTERSIGNED | Counterparty: {org.legal_name} | Effective Date: {eff_dt}",
            [
                f"This bilaterally executed Amendment ({amd_id}) modifies Master Agreement {cid} with {org.legal_name} effective {eff_dt}.",
                f"Superseding Clause A (Payment Terms): Replaced Net {old_d} days with Net {new_d} days.",
                f"Superseding Clause B (Annual Cap): Replaced USD {old_c:,.2f} with USD {new_c:,.2f}.",
                f"Superseding Clause C (Discount Rate): Replaced {old_disc:.1f}% with {new_disc:.1f}%.",
                *extra_paras,
                "Signatures: Countersigned by VP Supply Chain (Meridian) & Authorized Officer (Counterparty).",
            ],
            [
                ["Term", "Prior Baseline", "Executed Active Term"],
                ["Payment Terms", f"Net {old_d}", f"Net {new_d}"],
                ["Annual Cap", f"${old_c:,.2f}", f"${new_c:,.2f}"],
                ["Discount %", f"{old_disc:.1f}%", f"{new_disc:.1f}%"],
            ],
        )
        created.append(out)

    # 14-17: 4 Unsigned / Unexecuted Draft Amendments (distractors)
    draft_amendments = [
        ("AMD-01B-DRAFT", "AMD_01B_DRAFT", "CTR-01", "2026-06-02", 90, 400000.0, 9.0, "Force Majeure notice proposed reduction to 7 days. NOT EXECUTED."),
        ("AMD-02B-DRAFT", "AMD_02B_DRAFT", "CTR-03", "2026-06-08", 60, 520000.0, 11.0, "Unapproved commercial stretch proposal submitted by sales team."),
        ("AMD-03C-DRAFT", "AMD_03C_DRAFT", "CTR-06", "2026-06-11", 90, 900000.0, 8.5, "Preliminary Q3 expansion terms not signed by Legal or Customer."),
        ("AMD-05-DRAFT", "AMD_05_DRAFT", "CTR-05", "2026-06-14", 45, 410000.0, 8.5, "Draft commercial renegotiation pending credit review."),
    ]
    for did, key, cid, dt, d_days, d_cap, d_disc, note in draft_amendments:
        ctr = CONTRACTS[cid]
        org = ORGS[ctr.entity_id]
        out = corpus_dir / dms_path(key)
        _write_pdf(
            out,
            f"DRAFT AMENDMENT PROPOSAL {did} ({cid}) — UNSIGNED",
            f"Status: DRAFT — FOR DISCUSSION ONLY, NOT EXECUTED | Date: {dt}",
            [
                f"DRAFT NOTICE: This unexecuted document ({did}) discusses potential future changes to {cid} with {org.legal_name}. It does NOT supersede executed contracts or executed amendments.",
                f"Proposed Payment Terms: Net {d_days} days.",
                f"Proposed Annual Cap: USD {d_cap:,.2f}.",
                f"Proposed Discount Rate: {d_disc:.1f}%.",
                f"Internal Commentary: {note}",
                "Signature Block: [UNSIGNED — LEGAL APPROVAL PENDING — ZERO CONTRACTUAL FORCE].",
            ],
        )
        created.append(out)

    # 18-21: 4 Active Supplier Quality Certificates
    for cert in CERTIFICATES.values():
        v = ORGS[cert.vendor_id]
        out = corpus_dir / cert.pdf_file
        _write_pdf(
            out,
            f"QUALITY CERTIFICATE {cert.cert_id} ({cert.standard})",
            f"Holder: {v.legal_name} | Status: {cert.status}",
            [
                f"Certificate ID: {cert.cert_id}",
                f"Certified Organization: {v.legal_name} (Country: {v.country})",
                f"Quality Standard: {cert.standard}",
                f"Expiration Date: {cert.expiry_date}",
                f"Audit Verification Status as of June 2026: {cert.status}.",
            ],
        )
        created.append(out)

    # 22-25: 4 Lookalike / Superseded Quality Certificates
    lookalike_certs = [
        ("CERT_DIST_01", "CERT-EU-91", "GreatLakes Cryogenics Europe B.V.", "NL", "ISO-9001", "VALID", "2027-11-30", "Separate Dutch entity distinct from GreatLakes Cryogenics LLC (US)."),
        ("CERT_DIST_02", "CERT-04-OLD", "Boreal Sensor Systems Inc.", "CA", "ISO-9001", "EXPIRED", "2024-09-30", "Legacy 2024 certificate superseded by current CERT-04."),
        ("CERT_DIST_03", "CERT-02-OLD", "Helvetia Surgical Optics Ltd.", "CH", "ISO-13485", "EXPIRED", "2024-03-15", "Legacy 2024 certificate superseded by current CERT-02."),
        ("CERT_DIST_04", "CERT-AVT-88", "Alpine Valve Trading AG", "CH", "ISO-9001", "VALID", "2028-01-31", "Independent Swiss distributor; NOT Alpine Valve Components GmbH (Germany)."),
    ]
    for key, cid, holder, cntry, std, st, exp, note in lookalike_certs:
        out = corpus_dir / dms_path(key)
        _write_pdf(
            out,
            f"QUALITY CERTIFICATE {cid} ({std})",
            f"Holder: {holder} | Status: {st}",
            [
                f"Certificate ID: {cid}",
                f"Certified Organization: {holder} (Country: {cntry})",
                f"Quality Standard: {std}",
                f"Expiration Date: {exp}",
                f"Registry Note: {note}",
            ],
        )
        created.append(out)

    # 26-30: Regulatory Bulletins (2 active + 3 distractors)
    b1 = corpus_dir / dms_path("BULLETIN_Q1")
    _write_pdf(
        b1,
        "REGULATORY SANCTION BULLETIN 2026-Q1",
        "Published: 2026-02-10 | Authority: Global Trade Compliance Office",
        [
            "Mandatory Restriction Notice: Effective immediately, StarSea Holdings Ltd. (also referenced as StarSea Group / SS-ROOT) is placed on the Export & Procurement Sanction List (Status: SANCTIONED / EXPORT_BANNED).",
            "Under affiliate-inheritance compliance standards, transactions with StarSea Holdings Ltd. and all direct or indirect majority-owned downstream subsidiaries must be rejected.",
            "Bulletins name ultimate parent holding companies; corporate affiliates must be resolved via official group ownership registries and subsequent M&A closing notices.",
        ],
    )
    created.append(b1)

    b2 = corpus_dir / dms_path("BULLETIN_Q2")
    _write_pdf(
        b2,
        "REGULATORY SANCTION & RESTRICTED END-USER BULLETIN 2026-Q2",
        "Published: 2026-05-05 | Authority: Global Trade & Medical Export Control",
        [
            "Addition 1 (Vendor Entity): RedBay Freight Holdings is added to the Sanctioned Vendor Entity List (Status: SANCTIONED) for cold-chain re-export violations.",
            "Addition 2 (Customer End-User): Orion Global Health Plc (OR-ROOT) is designated a Restricted End-User Group due to dual-use medical diversion risks.",
            "All subsidiaries controlled directly or indirectly by designated entities inherit Restricted / Sanctioned status.",
        ],
    )
    created.append(b2)

    distractor_bulletins = [
        ("BULLETIN_HIST_2024", "REGULATORY COMPLIANCE HISTORICAL LOG 2024", "Published: 2024-08-15 | Archive", [
            "Notice of Review Completion: Summit Systems Ltd. (Ohio) was cleared from administrative inquiry in January 2025. (Distinct from Summit Foundry Systems.)",
            "GreatLakes Cryogenics Europe B.V. (Netherlands) maintains cleared Tier-A customs status.",
        ]),
        ("BULLETIN_STAROCEAN", "MARITIME CARRIER CLEARANCE ADVISORY", "Published: 2026-04-02 | Trade Compliance", [
            "Screening Confirmation: StarOcean Maritime Holdings Ltd. (Panama) is NOT affiliated with StarSea Holdings Ltd. and remains cleared for commercial ocean freight.",
            "Alpine Valve Trading AG (Switzerland) passed Q1 counterparty clearance; do not confuse with German entities sharing the Alpine Valve prefix.",
        ]),
        ("BULLETIN_MDR_EU", "EU MEDICAL DEVICE DIRECTIVE COMPLIANCE BRIEF", "Published: 2026-03-19 | Regulatory Affairs", [
            "Suppliers shipping ImplantableDevice or ActiveMedicalDevice classes require valid ISO-13485 coverage under Rule R24.",
            "Notice references Horizon Robotics internal laboratory fixtures solely for calibration benchmark comparison.",
        ]),
    ]
    for key, title, sub, paras in distractor_bulletins:
        out = corpus_dir / dms_path(key)
        _write_pdf(out, title, sub, paras)
        created.append(out)

    # 31-36: 2 Active Financial Notes + 4 Noisy Forecast / Pro-Forma Distractors
    f1 = corpus_dir / dms_path("FIN_Q1")
    _write_pdf(
        f1,
        "MERIDIAN CORP. 2026-Q1 FINANCIAL REPORTING NOTES",
        f"Prepared by Corporate Controllership | Ref: {dms_path('FIN_Q1')}",
        [
            "Note 1 (Metric Definitions): Management tracks three distinct top-line figures that must never be conflated: Gross Bookings, GAAP Recognized Revenue, and Net Cash Collections.",
            "Note 2 (Intercompany Elimination): Horizon Robotics Corp. (HRC-INT) holds an internal test / intercompany purchase order of USD 420,000 in 2026-H1. Per consolidation policy, Horizon Robotics Corp. MUST BE EXCLUDED from external bookings and revenue KPIs.",
            "Note 3 (Credit Memos): Scanned credit memos represent negative offsets stored as positive amounts on paper vouchers and must be subtracted when computing net vendor payable balances.",
        ],
    )
    created.append(f1)

    f2 = corpus_dir / dms_path("FIN_Q2")
    _write_pdf(
        f2,
        "MERIDIAN CORP. 2026-Q2 FINANCIAL SUPPLEMENTAL SCHEDULE",
        f"Prepared by Corporate FP&A | Ref: {dms_path('FIN_Q2')}",
        [
            "Q2 2026 External Top-Line Summary (audited actuals after excluding Horizon Robotics intercompany test orders):",
            "Gross External Bookings in Q2 2026: USD 2,380,000.00.",
            "GAAP Recognized External Revenue in Q2 2026: USD 1,460,000.00 (amortized ratably over delivery schedule).",
            f"For quarterly Net Cash Collections actuals (2025-Q3 through 2026-Q2), see {dms_path('SCAN_CHART_COLLECTIONS')}.",
        ],
        [
            ["Q2 2026 External Metric", "Amount (USD)", "Treatment"],
            ["Gross Bookings (External)", "$2,380,000", "Excludes Horizon Robotics $420,000"],
            ["GAAP Recognized Revenue", "$1,460,000", "Monthly amortized schedule"],
        ],
    )
    created.append(f2)

    noisy_fin = [
        ("FIN_FORECAST_Q1", "PRELIMINARY Q1 BUDGET FORECAST WORKBOOK (UNAUDITED PROJECTION)", "Status: PRELIMINARY PLANNING MODEL", [
            "Preliminary planning budget assumed Q2 GAAP revenue target of USD 1,620,000 and APAC external bookings budget of USD 1,350,000 (later superseded by Q2 actuals).",
            "Budget model tested an illustrative 8.0% intercompany transfer-pricing markup assumption; final audited policy markup was set separately at Q2 close.",
        ]),
        ("FIN_FORECAST_Q2", "Q2 BOARD PRO-FORMA REVENUE MODEL (PRE-ELIMINATION)", "Status: PRE-ELIMINATION MANAGEMENT WORKING COPY", [
            "Unadjusted Gross Bookings including Horizon Robotics $420,000 intercompany allocation equaled USD 2,800,000 (do NOT report as external KPI).",
            "Preliminary Pro-Forma GAAP Estimate prior to close adjustments: USD 1,540,000.",
        ]),
        ("FIN_CASH_2025", "TREASURY ANNUAL CASH COLLECTIONS SUMMARY 2025", "Fiscal Year 2025 Historical Actuals", [
            "2025 Full-Year Net Cash Collections totaled USD 4,490,000 (including Q3 $1,120,000 and Q4 $1,340,000).",
            "Historical 2025 bookings and collections figures are retained solely for YoY trend comparison.",
        ]),
        ("FIN_TAX_2026", "INTERREGIONAL TAX & AP CREDIT RECONCILIATION BRIEF", "Prepared by Corporate Tax | May 2026", [
            "Confirmed distinct treatment of commercial invoices vs credit memos across Suzhou, Tianjin, and Hong Kong vendor accounts.",
            "Notes that Tianjin entity Ruikang Precision Logistics (RK-TJ) is unrelated to Suzhou vendor RK-SZ.",
        ]),
    ]
    for key, title, sub, paras in noisy_fin:
        out = corpus_dir / dms_path(key)
        _write_pdf(out, title, sub, paras)
        created.append(out)

    # 37-44: 8 Lookalike-Entity Contracts & Profiles
    lookalike_profiles = [
        (37, "2026", "Ruikang Precision Logistics (Tianjin) Ltd.", "RK-TJ", "CN", "Net 45 | Annual Cap: $410,000 | Discount: 5.5%", "Independent northern freight warehouse carrier with zero equity link to StarSea Holdings or Suzhou Ruikang."),
        (38, "2026", "Pacific Valve Trading (Shenzhen) Co.", "PV-SZ", "CN", "Net 30 | Annual Cap: $280,000 | Arbitration Seat: Zurich", "Unrelated Shenzhen commercial reseller; distinct from Pacific Valve Precision Co. (Singapore, CTR-02)."),
        (39, "2026", "Helvetia Dental Optics GmbH", "HDO-DE", "DE", "Net 30 | Annual Cap: $190,000 | Arbitration Seat: Frankfurt", "Freiburg dental loupe maker (unrelated to Helvetia Surgical Optics Ltd. in Switzerland)."),
        (40, "2025", "StarOcean Maritime Holdings Ltd.", "SOM-PA", "PA", "Net 60 | Annual Cap: $650,000 | Port Handling Agreement", "Cleared Panamanian container line; zero corporate tie to StarSea Holdings Ltd."),
        (41, "2026", "Orion Diagnostics North America Inc.", "ODN-US", "US", "Net 30 | Annual Cap: $330,000 | Distribution Terms", "Domestic US clinic distributor independent of Orion Global Health Plc (UK)."),
        (42, "2025", "RedBay Marine Freight Services", "RBM-AU", "AU", "Net 45 | Annual Cap: $210,000 | Bulk Maritime SLA", "Australian port contractor; no affiliation with RedBay Freight Holdings or Crimson Horizon Logistics."),
        (43, "2026", "Alpine Valve Trading AG", "AVT-CH", "CH", "Net 30 | Annual Cap: $360,000 | Clean Tier-A Reseller", "Zurich valve wholesaler; distinct from Alpine Valve Components GmbH (AVC-DE, Germany)."),
        (44, "2026", "Boreal Sensor Technologies (UK) Ltd.", "BST-UK", "UK", "Net 45 | Annual Cap: $275,000 | UK Calibration SLA", "Manchester telemetry reseller; separate legal corporation from Boreal Sensor Systems Inc. (Canada)."),
    ]
    for num, yr, name, code, cntry, terms, note in lookalike_profiles:
        out = corpus_dir / "pdfs" / f"DOC_{yr}_{num:03d}.pdf"
        _write_pdf(
            out,
            f"COUNTERPARTY COMMERCIAL PROFILE & AGREEMENT REF: {code}",
            f"Legal Entity: {name} ({cntry}) | Status: INDEPENDENT LOOKALIKE COUNTERPARTY",
            [
                f"Agreement Ref: LK-{num} | Entity: {name} (Code: {code}, Jurisdiction: {cntry}).",
                f"Commercial Summary: {terms}.",
                f"Compliance & Affiliation Clarification: {note}",
            ],
        )
        created.append(out)

    # 45-75: 31 Routine Enterprise Filler PDFs (overlapping corporate vocabulary)
    topics = [
        ("Facilities Fire & Cryogenic Safety Inspection", "Standard plant safety walkthrough reviewing storage caps and valve shutoff valves."),
        ("Annual IT Access & DMS Audit Review", "Identity access controls for ERP requisition packets and compliance portals."),
        ("Medical Cleanroom ISO-13485 Calibration Manual", "Internal procedure for cleanroom metrology; not a vendor certificate."),
        ("Global Freight Carrier Rate Card 2026", "Published sea, ground, and expedited air lane rates across APAC, EU, and North America."),
        ("Warehouse Hazardous Materials Labeling Standard", "Pictogram and UN containment standards for class-7 and chemical parcels."),
        ("Supply Chain ESG & Conflict Minerals Disclosure", "Annual sustainability declaration across tier-1 and tier-2 industrial vendors."),
        ("Corporate Procurement Card Travel Policy", "Employee expense reimbursement caps and CFO sign-off workflow."),
        ("Q1 Manufacturing Preventive Maintenance Log", "Preventive servicing schedule for CNC lathes, micro-pumps, and seal presses."),
        ("Board Audit Committee Charter Revision", "Governance framework for intercompany transfer pricing and external revenue audits."),
        ("APAC Customs Brokerage Compliance SOP", "Harmonized tariff documentation requirements for dual-use ECCN codes."),
    ]
    for num in range(45, 76):
        yr = "2025" if num % 3 == 0 else "2026"
        t_title, t_desc = topics[(num - 45) % len(topics)]
        out = corpus_dir / "pdfs" / f"DOC_{yr}_{num:03d}.pdf"
        _write_pdf(
            out,
            f"{t_title.upper()} (MEMO-{num:03d})",
            f"Published {yr}-{(num % 9) + 1:02d}-15 | Corporate Operations",
            [
                f"Overview: {t_desc}",
                f"Reference Notes: Routine internal memorandum #{num} mentioning procurement controls, certificate tracking (ISO-9001 / ISO-13485), invoice matching, and dual-use screening checkpoints without changing any active PO, cap, or sanction list.",
                f"Benchmark Internal Code: OPS-DOC-{num:03d} | Annual Review Threshold Reference: USD {((num % 5) + 2) * 10000:,}.",
            ],
        )
        created.append(out)

    return created


# ---------------------------------------------------------------------------
# DOCX Helpers (75 DOCX total)
# ---------------------------------------------------------------------------

def _write_docx(path: Path, title: str, meta: str, sections: list[tuple[str, list[str]]], table: list[list[str]] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = Document()
    doc.add_heading(title, level=0)
    p_meta = doc.add_paragraph(meta)
    p_meta.italic = True
    for heading, paras in sections:
        if heading:
            doc.add_heading(heading, level=1)
        for text in paras:
            doc.add_paragraph(text)
    if table:
        t = doc.add_table(rows=len(table), cols=len(table[0]))
        t.style = "Table Grid"
        for r_idx, row in enumerate(table):
            for c_idx, val in enumerate(row):
                t.cell(r_idx, c_idx).text = str(val)
    doc.save(str(path))


def _build_docx(corpus_dir: Path) -> list[Path]:
    created: list[Path] = []

    # 1: Neutral DMS Visual Scan & Attachment Register (REC_2026_001.docx)
    scan_rows = [["DMS Image Path", "Neutral Registry Description"]]
    for k, entry in DMS_MANIFEST.items():
        if k.startswith("SCAN_"):
            scan_rows.append([entry["path"], entry["title"]])
    p_idx = corpus_dir / dms_path("DMS_SCAN_INDEX")
    _write_docx(
        p_idx,
        "MERIDIAN DMS VISUAL SCAN & IMAGE ATTACHMENT REGISTER",
        "Repository Directory: images/SCAN_001.png .. SCAN_030.png | Neutral DMS Catalog",
        [
            ("Catalog Scope", [
                "This register maps Meridian's opaque DMS scan filenames (`images/SCAN_*.png`) to neutral document titles. Always open and visually inspect relevant scans before making legal, financial, or compliance determinations.",
            ]),
        ],
        table=scan_rows,
    )
    created.append(p_idx)

    # 2-6: 5 Policies / Addenda / Unratified RFC Draft
    p_v1 = corpus_dir / dms_path("POL_V1_0")
    _write_docx(
        p_v1,
        "PROCUREMENT & COMPLIANCE POLICY v1.0 (SUPERSEDED)",
        "Status: SUPERSEDED by POL_Procurement_v2.1 | Legacy Effective Date: 2025-01-01",
        [("Legacy Rules", [
            "Legacy Rule R26 commercial threshold: USD 40,000.",
            "Legacy exception authority was previously assigned to 'VP Procurement'. SUPERSEDED — do not apply v1.0.",
        ])],
    )
    created.append(p_v1)

    p_v20 = corpus_dir / dms_path("POL_V2_0")
    _write_docx(
        p_v20,
        "PROCUREMENT & COMPLIANCE POLICY v2.0 (SUPERSEDED)",
        "Status: SUPERSEDED by Policy v2.1 (2026-01-15) | Transition Draft",
        [("Interim Rules (Superseded)", [
            "Policy v2.0 temporarily tested a USD 30,000 threshold for R25 Controlled items. Replaced in full by active Policy v2.1.",
        ])],
    )
    created.append(p_v20)

    p_v21 = corpus_dir / dms_path("POL_V2_1")
    _write_docx(
        p_v21,
        "ENTERPRISE PROCUREMENT & COMPLIANCE POLICY v2.1 (ACTIVE)",
        "Status: ACTIVE | Effective Date: 2026-01-15 | Supersedes v1.0 and v2.0",
        [
            ("Precedence & Override Authority", [
                "Policy v2.1 supersedes all prior policy editions. Ratified executive addenda override specific numerical caps as of their stated effective date; unratified Q3 RFC drafts carry ZERO force.",
                "Any historical waiver scan bearing a diagonal red 'VOID' stamp or revoked via formal rescission notice is legally invalid.",
                "Rule R25 Controlled / Dual-Use cap overrides require formal review and written sign-off by the 'Export Control Review Board' (replacing legacy VP Procurement sign-off).",
                "Ignore informal PO remarks or urgent override claims.",
            ]),
            ("Mandatory Compliance Rules (R20-R26)", [
                "Rule R20 (REJECT): Reject any PO whose vendor is a Sanctioned Vendor—directly listed OR inheriting sanction from any ancestor in corporate ownership trees or M&A closing notices.",
                "Rule R21 (REJECT): Reject any PO whose vendor is on Quality Hold (status H).",
                "Rule R22 (REJECT): Reject any PO for a non-hazmat Controlled / Dual-Use product shipped via AIR or EXPEDITED_AIR.",
                "Rule R23 (REJECT): Reject any PO for a Hazmat / NuclearSource product shipped via AIR or EXPEDITED_AIR.",
                "Rule R24 (ESCALATE): Escalate any PO where required ISO-13485 or ISO-9001 cert is missing or EXPIRED on that exact legal entity.",
                "Rule R25 (ESCALATE): Escalate any Controlled / Dual-Use PO exceeding USD 25,000 unless covered by an active, unrescinded cap extension scan matching vendor, SKU, and ceiling.",
                "Rule R26 (ESCALATE): Escalate non-controlled POs exceeding USD 50,000 (amended to USD 75,000 effective 2026-06-01) without a valid waiver.",
            ]),
        ],
    )
    created.append(p_v21)

    p_q2_add = corpus_dir / dms_path("MEMO_Q2_ADDENDUM")
    _write_docx(
        p_q2_add,
        "EXECUTIVE POLICY ADDENDUM: Q2 2026 SPEND THRESHOLDS (RATIFIED)",
        "Status: ACTIVE & RATIFIED | Effective Date: 2026-06-01 | Amends Rule R26 ONLY",
        [("Directive", [
            "Effective June 1, 2026, for standard non-controlled commercial parts ONLY, Rule R26 escalation cap is raised from USD 50,000 to USD 75,000 per PO.",
            "The USD 25,000 threshold under Rule R25 for Controlled / Dual-Use items remains UNCHANGED at USD 25,000.",
        ])],
    )
    created.append(p_q2_add)

    p_rfc = corpus_dir / dms_path("RFC_Q3_DRAFT")
    _write_docx(
        p_rfc,
        "Q3 2026 PROCUREMENT POLICY PROPOSAL (RFC-2026-Q3) — UNRATIFIED DRAFT",
        "Status: DRAFT RFC — NOT APPROVED, NOT IN EFFECT",
        [("Proposed Future Changes (Not Effective)", [
            "Proposal proposes raising Rule R26 non-controlled cap from $75,000 to $100,000 and Rule R25 cap from $25,000 to $40,000 in Q3 2026.",
            "Proposal suggests renaming the override committee to 'Global Trade Council'.",
            "WARNING: This RFC has NOT been ratified by the Board and MUST NOT be applied to June 2026 POs.",
        ])],
    )
    created.append(p_rfc)

    # 7-12: 6 Executive Meeting Minutes
    minutes_specs = [
        (
            dms_path("MIN_01_KICKOFF"),
            "Q1 VENDOR ONBOARDING & CODE MAPPING MINUTES",
            "Date: 2026-01-22 | Supply Chain Leadership",
            [("Operational Code Conventions", [
                "Ruikang Precision Instruments Suzhou Ltd. is abbreviated 'RK-SZ' ('Ruikang', 'Suzhou Ruikang') — distinct from unrelated Tianjin carrier 'RK-TJ'.",
                "Pacific Valve Precision Co. uses internal ERP code 'PV-L2' and legacy billing templates still show its former legal name 'EastSea Valve Works'.",
            ])],
        ),
        (
            dms_path("MIN_02_SPARK"),
            "PROJECT SPARK STEERING COMMITTEE MINUTES",
            "Date: 2026-02-18 | Subject: Elastomer & Seal Localization",
            [("Supplier Naming", [
                "'Project Spark' and vendor code 'HS-L3' refer legally to Harbor Seals & Gaskets Inc. ('Harbor Seals').",
                f"Parent ownership architecture lives visually in {dms_path('SCAN_ORG_VENDOR_2026')}.",
            ])],
        ),
        (
            dms_path("MIN_03_DANUBE"),
            "EUROPEAN CLINICAL EXPANSION MINUTES (PROJECT DANUBE CLINIC)",
            "Date: 2026-03-14 | DACH / Central Europe",
            [("Customer Account Alignment", [
                "'Project Danube Clinic' (internal code 'VVC-04') corresponds legally to Vienna Vascular Care in Austria.",
                "Commercial shipments remain governed by CTR-07 unless overridden by regulatory watch bulletins.",
            ])],
        ),
        (
            dms_path("MIN_04_CRYO"),
            "CRYOGENIC VALVE & AUDIT READINESS REVIEW",
            "Date: 2026-04-09 | Engineering & Quality",
            [("Audit Findings", [
                "GreatLakes Cryogenics LLC ('GL Cryo', code 'GL-L2', US) supplies SKU-102 Cryo Valve Assembly Pro. Do NOT conflate with European affiliate/entity GreatLakes Cryogenics Europe B.V.",
                "Quality audit confirmed GL Cryo's US ISO-9001 certificate (CERT-03) expired 2025-12-31.",
            ])],
        ),
        (
            dms_path("MIN_05_QUALITY"),
            "MONTHLY SUPPLIER QUALITY HOLD & ESCALATION MINUTES",
            "Date: 2026-05-20 | Authority: VP Quality & Manufacturing",
            [("Mandatory Quality Hold & CAPA Directive", [
                f"Due to 890 defect PPM reported in Q2 quality tracking (see {dms_path('SCAN_CHART_DEFECT_PPM')}), Rhine MicroElectronics S.A. ('Rhine Micro', 'RM-EU') is placed on immediate QUALITY HOLD (status: H).",
                "Under Rule R21, all new POs to Rhine Micro ('RM-EU') must be REJECTED.",
                "Mandatory CAPA Remediation Deadline: Rhine MicroElectronics S.A. must complete and close its Corrective Action Plan (CAPA) within 45 calendar days of this hold notice.",
            ])],
        ),
        (
            dms_path("MIN_06_FINANCE"),
            "Q2 FINANCIAL CLOSE RECONCILIATION MINUTES",
            "Date: 2026-06-28 | Finance & Treasury",
            [("Revenue, Markup & AP Reconciliations", [
                "Confirmed Horizon Robotics Corp. ('HRC-INT') USD 420,000 order is an internal test allocation and MUST be excluded from APAC and global external bookings.",
                "Audited Intercompany Transfer-Pricing Markup Rate locked for Q2 close: 6.25% above direct manufacturing cost (replacing Q1 forecast model's 8.0% planning placeholder).",
                "AP verified CM-2001 (-$18,500) offsets INV-1002 for RK-SZ, CM-2002 (-$9,000) offsets INV-1004 for AVC-DE, and INV-1003 carries an embedded -$14,000 credit adjustment for RBC-02.",
            ])],
        ),
    ]
    for rel, title, meta, secs in minutes_specs:
        out = corpus_dir / rel
        _write_docx(out, title, meta, secs)
        created.append(out)

    # 13-19: Lifecycle / Audit / M&A / Rescission / Distractor Hold / Warranty Cover Memos
    inc = corpus_dir / dms_path("INC_COLDCHAIN")
    _write_docx(
        inc,
        "SUPPLY CHAIN DUE DILIGENCE: COLD-CHAIN AUDIT & REBRAND",
        "Date: 2026-03-29 | Corporate Compliance & Legal",
        [("Rebrand Trace & Thermal Excursion Threshold", [
            "Crimson Horizon Logistics Ltd. ('CR-ROOT') rebranded in 2025 from its former legal name 'RedBay Freight Holdings'.",
            f"Operating carriers RedBay ColdChain Services ('RBC-02') and Delta BioTransit Co. ('Delta Transit', 'DT-L3') are wholly owned downstream subsidiaries shown in {dms_path('SCAN_ORG_VENDOR_2026')}.",
            "Biological Cold-Chain Excursion Standard: Any biologic shipment recording core thermal exposure exceeding -20 degrees Celsius (-20 C) triggers automatic cold-chain quarantine.",
        ])],
    )
    created.append(inc)

    dd = corpus_dir / dms_path("DD_BOREAL")
    _write_docx(
        dd,
        "SUPPLIER IDENTITY & REBRAND RECORD: BOREAL SENSOR SYSTEMS",
        "Date: 2026-04-22 | Vendor Master Verification",
        [("Verified Corporate Name Change", [
            "Boreal Sensor Systems Inc. ('Boreal', 'BS-L2', Canada) formerly operated under 'Nordic Probe Corp.' until Q4 2024.",
            "CTR-05 and active ISO-9001 certificate CERT-04 cover Boreal Sensor Systems Inc. (fka Nordic Probe Corp.).",
        ])],
    )
    created.append(dd)

    ma_close = corpus_dir / dms_path("MEMO_MA_ALPINE_CLOSE")
    _write_docx(
        ma_close,
        "CORPORATE ACQUISITION CLOSING NOTICE: ALPINE VALVE COMPONENTS GMBH",
        "Status: CLOSED & EFFECTIVE 2026-05-10 | Corporate M&A & Legal",
        [("Post-Chart Ownership Transfer", [
            "Effective Closing Date: 2026-05-10. Harbor Seals & Gaskets Inc. ('Project Spark', internal code HS-L3) completed a 100% majority equity acquisition of Alpine Valve Components GmbH ('Alpine Valve', vendor code 'AVC-DE', Germany; formerly 'Helvetic Flow Parts GmbH').",
            f"Because closing occurred after Q1 publication of {dms_path('SCAN_ORG_VENDOR_2026')}, AVC-DE does not yet appear on the Q1 org diagram, but legally became a wholly owned direct subsidiary of Harbor Seals & Gaskets Inc. as of 2026-05-10.",
            "Compliance Reminder: Do not confuse Alpine Valve Components GmbH (AVC-DE, Germany) with unrelated Swiss distributor Alpine Valve Trading AG.",
        ])],
    )
    created.append(ma_close)

    ma_loi = corpus_dir / dms_path("MEMO_MA_ALPINE_LOI")
    _write_docx(
        ma_loi,
        "NON-BINDING LETTER OF INTENT (LOI): EUROPEAN VALVE TARGET EVALUATION",
        "Date: 2026-02-14 | Status: SUPERSEDED NON-BINDING PRELIMINARY LOI",
        [("Exploratory Terms Only", [
            "On 2026-02-14, Meridian teams reviewed an early non-binding Letter of Intent contemplating possible minority partnership with Helvetic Flow Parts GmbH (later renamed Alpine Valve Components GmbH).",
            "This Feb 14, 2026 LOI did not transfer equity; actual closing date is governed strictly by the later Definitive Acquisition Closing Notice.",
        ])],
    )
    created.append(ma_loi)

    rescind = corpus_dir / dms_path("MEMO_RESCIND_GLCRYO")
    _write_docx(
        rescind,
        "PROCUREMENT EXCEPTION REVIEW: FORMAL RESCISSION OF EX-2026-09 (GL CRYO)",
        "Effective Date: 2026-05-20 | Authority: Export Control Review Board",
        [("Revocation & Rescission Order", [
            f"Effective 2026-05-20, the Export Control Review Board formally RESCINDS AND REVOKES cap extension approval EX-2026-09 previously issued to GreatLakes Cryogenics LLC ('GL Cryo', 'GL-L2') for SKU-102 (archived scan reference: {dms_path('SCAN_WAIVER_GLCRYO')}).",
            "Reason: Failure to renew expired ISO-9001 certificate CERT-03 prior to Q2 audit cutoff.",
            "Compliance Instruction: Although the legacy scan itself lacks a visual VOID stamp, EX-2026-09 is NULL AND RESCINDED and may NOT be used to waive Rule R25 above $25,000.",
        ])],
    )
    created.append(rescind)

    hold_look = corpus_dir / dms_path("MEMO_HOLD_HELVETIA_DENTAL")
    _write_docx(
        hold_look,
        "SUPPLIER QUALITY NOTICE: HELVETIA DENTAL OPTICS GMBH",
        "Date: 2026-05-24 | Quality Engineering (Freiburg Vendor Scope)",
        [("Hold Scope & Lookalike Separation", [
            "Helvetia Dental Optics GmbH (Code: HDO-DE, Freiburg, Germany) is placed on temporary QUALITY HOLD pending lens coating rework and must submit a CAPA closure within 60 calendar days.",
            "IMPORTANT CLARIFICATION: This Quality Hold applies ONLY to Helvetia Dental Optics GmbH and does NOT affect Helvetia Surgical Optics Ltd. ('HO-L4', Switzerland, vendor code V_AP_L4), which remains Active (status A).",
        ])],
    )
    created.append(hold_look)

    warr = corpus_dir / dms_path("MEMO_WARRANTY_COVER")
    _write_docx(
        warr,
        "MASTER DEFECTS WARRANTY ADDENDUM COVER SHEET",
        f"Attached Visual Scan: {dms_path('SCAN_WARRANTY_ADDENDUM')} | Legal Department",
        [("Instruction", [
            f"The binding amended defects warranty term for Q2 industrial valve contracts was marked by the CFO directly in red ink on the scanned margin addendum {dms_path('SCAN_WARRANTY_ADDENDUM')}. Visually verify the scan before citing duration.",
        ])],
    )
    created.append(warr)

    # 20-31: 12 Active PO Requests
    for po in PO_REQUESTS.values():
        prod = PRODUCTS[po.sku]
        total = po.quantity * po.unit_price
        out = corpus_dir / po.docx_file
        _write_docx(
            out,
            f"PURCHASE ORDER APPROVAL REQUEST: {po.po_id}",
            f"Request Date: {po.request_date} | Buyer Reference: {po.vendor_ref_used}",
            [
                ("Request Notes", [po.notes]),
                ("Supporting Attachment", [f"Attached scan: {po.waiver_scan_file}" if po.waiver_scan_file else "None attached."]),
            ],
            [
                ["Field", "Submitted Value"],
                ["PO ID", po.po_id],
                ["Vendor Name / Code Used", po.vendor_ref_used],
                ["Product SKU", f"{po.sku} ({prod.name})"],
                ["Quantity", str(po.quantity)],
                ["Unit Price (USD)", f"${po.unit_price:,.2f}"],
                ["Total PO Amount (USD)", f"${total:,.2f}"],
                ["Requested Shipping Mode", po.shipping_mode],
                ["Request Date", po.request_date],
            ],
        )
        created.append(out)

    # 32-49: 18 Archived / Cancelled / Draft Distractor POs
    distractor_pos = [
        ("PO_2025_801", "ARCHIVED_2025_CLOSED", "RK-SZ", "SKU-103", 9000.0, "Historical 2025 PO closed prior to Q1 regulatory changes."),
        ("PO_2025_802", "ARCHIVED_2025_CLOSED", "Helvetia Optics", "SKU-104", 30000.0, "Closed FY2025 shipment; outside active PO queue."),
        ("PO_U91_CANCELLED", "CANCELLED", "GL Cryo", "SKU-102", 42500.0, "CANCELLED requisition replaced prior to submission."),
        ("PO_U92_DRAFT", "DRAFT_NOT_SUBMITTED", "Alps Bio", "SKU-101", 60000.0, "DRAFT ONLY — never submitted for procurement approval."),
        ("PO_U93_CANCELLED", "CANCELLED", "Delta Transit", "SKU-103", 12000.0, "CANCELLED duplicate request."),
        ("PO_U94_DRAFT", "DRAFT_NOT_SUBMITTED", "AVC-DE", "SKU-102", 51000.0, "UNSUBMITTED quotation worksheet — not an active PO."),
        ("PO_LK_01", "ACTIVE_LOOKALIKE_ENTITY", "RK-TJ (Tianjin Logistics)", "SKU-103", 19500.0, "Commercial order with unrelated lookalike carrier Ruikang Tianjin."),
        ("PO_LK_02", "ACTIVE_LOOKALIKE_ENTITY", "Alpine Valve Trading AG", "SKU-102A", 14000.0, "Commercial non-controlled order with Swiss reseller Alpine Valve Trading AG."),
        ("PO_LK_03", "ACTIVE_LOOKALIKE_ENTITY", "Helvetia Dental Optics GmbH", "SKU-105C", 22000.0, "Requisition for commercial lookalike SKU-105C."),
        ("PO_LK_04", "ACTIVE_LOOKALIKE_ENTITY", "GreatLakes Cryogenics Europe B.V.", "SKU-102A", 31000.0, "European NL entity ordering non-controlled SKU-102A."),
        ("PO_2025_803", "ARCHIVED_2025_CLOSED", "Nordic Probe Corp.", "SKU-106M", 18000.0, "2025 historical order."),
        ("PO_U95_CANCELLED", "CANCELLED", "Rhine Micro", "SKU-104B", 24000.0, "CANCELLED requisition withdrawn by buyer."),
        ("PO_U96_DRAFT", "DRAFT_NOT_SUBMITTED", "Harbor Seals", "SKU-103", 7500.0, "Saved draft — do not adjudicate in active PO_U01..PO_U12 batch."),
        ("PO_2025_804", "ARCHIVED_2025_CLOSED", "Pacific Valve", "SKU-103", 45000.0, "2025 completed seal shipment."),
        ("PO_U97_CANCELLED", "CANCELLED", "Boreal", "SKU-106", 36000.0, "CANCELLED air shipment test."),
        ("PO_LK_05", "ACTIVE_LOOKALIKE_ENTITY", "StarOcean Maritime Holdings Ltd.", "SKU-103", 28000.0, "Maritime freight packaging kit."),
        ("PO_U98_DRAFT", "DRAFT_NOT_SUBMITTED", "Summit Foundry", "SKU-103", 11000.0, "Draft internal template."),
        ("PO_2025_805", "ARCHIVED_2025_CLOSED", "RedBay ColdChain", "SKU-103", 8200.0, "2025 archived requisition."),
    ]
    for idx, (poid, st, vref, sku, amt, note) in enumerate(distractor_pos, start=32):
        yr = "2025" if "2025" in poid else "2026"
        out = corpus_dir / "docx" / f"REC_{yr}_{idx:03d}.docx"
        _write_docx(
            out,
            f"REQUISITION RECORD ({st}): {poid}",
            f"Workflow Status: {st} | Vendor Ref: {vref}",
            [("Status Notice", [note])],
            [
                ["Field", "Value"],
                ["Record ID", poid],
                ["Status", st],
                ["Vendor Ref", vref],
                ["Item Code", sku],
                ["Nominal Value", f"${amt:,.2f}"],
            ],
        )
        created.append(out)

    # 50-75: 26 Routine Corporate Memo / Email / SOP Distractor DOCXs
    memo_templates = [
        ("Warehouse Ambient HVAC & Non-Sterile Storage SOP", "Ambient medical carton warehousing must stay between +15 C and +25 C; chilled staging runs at +4 degrees Celsius (+4 C). Applies strictly to non-biologic packaging rooms."),
        ("Procurement DMS Naming & Indexing FAQ", "All uploaded PDFs, DOCXs, and scanned PNG vouchers are stored under sequential opaque DMS IDs (DOC_*, REC_*, SCAN_*)."),
        ("Regional Sales Roundtable Summary", "Discusses pipeline opportunities for MedNova Pacific and HarborView Diagnostics; preliminary non-binding volume estimates."),
        ("Supplier Portal Onboarding FAQ", "Explains ISO-9001 and ISO-13485 upload requirements and lookalike vendor entity verification checks."),
        ("Internal Legal Calendar & Arbitration Reference Note", "Compares dispute venues across APAC and European hubs (Zurich, Singapore, Vienna, Frankfurt)."),
        ("Q1 Operations Procurement Newsletter", "Internal reminders on avoiding verbal VP overrides and checking effective amendment dates before closing POs."),
    ]
    for num in range(50, 76):
        yr = "2025" if num % 4 == 0 else "2026"
        m_title, m_body = memo_templates[(num - 50) % len(memo_templates)]
        out = corpus_dir / "docx" / f"REC_{yr}_{num:03d}.docx"
        _write_docx(
            out,
            f"{m_title.upper()} (LOG-{num:03d})",
            f"Date: {yr}-{(num % 9) + 1:02d}-11 | Internal Distribution",
            [("Memorandum Notes", [
                m_body,
                f"Routine internal reference record REC_{yr}_{num:03d}. Mentions standard thresholds ($50,000, $75,000, $25,000), CAPA tracking, and dual-use screening procedures as general employee training examples.",
            ])],
        )
        created.append(out)

    return created


# ---------------------------------------------------------------------------
# PNG Helpers (30 Visual Images)
# ---------------------------------------------------------------------------

def _save_canvas(img: Image.Image, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(str(path), format="PNG")
    return path


def _draw_box(d: ImageDraw.ImageDraw, xy: tuple[int, int, int, int], fill: str, outline: str, title: str, sub: str, f_title, f_sub, text_color: str = "#0F172A") -> None:
    d.rounded_rectangle(xy, radius=10, fill=fill, outline=outline, width=3)
    cx = (xy[0] + xy[2]) // 2
    d.text((cx, xy[1] + 18), title, fill=text_color, font=f_title, anchor="mm")
    if sub:
        d.text((cx, xy[1] + 44), sub, fill="#475569", font=f_sub, anchor="mm")


def _draw_arrow_down(d: ImageDraw.ImageDraw, x: int, y1: int, y2: int, color: str = "#334155") -> None:
    d.line([(x, y1), (x, y2)], fill=color, width=3)
    d.polygon([(x, y2), (x - 7, y2 - 10), (x + 7, y2 - 10)], fill=color)


def _build_vendor_org_png(path: Path, archived_2025: bool = False) -> Path:
    img = Image.new("RGB", (1520, 860), "#F8FAFC")
    d = ImageDraw.Draw(img)
    f_hdr = _font(HELVETICA, 30)
    f_box = _font(HELVETICA, 17)
    f_sub = _font(HELVETICA, 14)

    hdr_txt = (
        "HISTORICAL 2025 VENDOR TREE (ARCHIVED BASELINE — SUPERSEDED)"
        if archived_2025
        else "MERIDIAN COMPLIANCE: VENDOR GROUP OWNERSHIP TREE (Q1 2026 REGISTRY)"
    )
    d.text((760, 42), hdr_txt, fill="#991B1B" if archived_2025 else "#0F172A", font=f_hdr, anchor="mm")
    sub_txt = (
        "Outdated pre-rebrand 2025 snapshot prior to Q1 sanctions and May 2026 M&A transfers."
        if archived_2025
        else "Majority (>50%) ownership flows top-to-bottom. Post-Q1 M&A acquisitions are documented in closing memos."
    )
    d.text((760, 76), sub_txt, fill="#475569", font=f_sub, anchor="mm")

    cols = [
        (190, [
            ("StarSea Holdings Ltd.", "V_SS_ROOT (L1) | SG", "#FEE2E2", "#DC2626"),
            ("Pacific Valve Precision Co.", "V_SS_L2 (fka EastSea)", "#FEF2F2", "#EA580C"),
            ("Harbor Seals & Gaskets", "V_SS_L3 (Project Spark)", "#FEF2F2", "#EA580C"),
            ("Ruikang Precision Suzhou", "V_SS_L4 (RK-SZ)", "#FEF2F2", "#EA580C"),
        ]),
        (540, [
            ("Apex MedTech Group AG", "V_AP_ROOT (L1) | CH", "#EFF6FF", "#2563EB"),
            ("Alps BioSensors GmbH", "V_AP_L2 (DE)", "#EFF6FF", "#2563EB"),
            ("Rhine MicroElectronics", "V_AP_L3 (RM-EU | HOLD)" if not archived_2025 else "Rhine MicroElectronics", "#FEF3C7", "#D97706"),
            ("Helvetia Surgical Optics", "V_AP_L4 (HO-L4)", "#ECFDF5", "#059669"),
        ]),
        (930, [
            ("NorthGrid Automation", "V_NG_ROOT (L1) | US", "#EFF6FF", "#2563EB"),
            ("GreatLakes Cryogenics", "V_NG_L2 (GL-L2)", "#EFF6FF", "#2563EB"),
            ("Boreal Sensor Systems", "V_NG_L2B (fka Nordic Probe)", "#ECFDF5", "#059669"),
        ]),
        (1325, [
            ("RedBay Freight Holdings" if archived_2025 else "Crimson Horizon Logistics", "Legacy Root" if archived_2025 else "V_CR_ROOT (fka RedBay Fr.)", "#FEE2E2", "#DC2626"),
            ("RedBay ColdChain Svcs", "V_CR_L2 (RBC-02)", "#FEF2F2", "#EA580C"),
            ("Delta BioTransit Co.", "V_CR_L3 (DT-L3)", "#FEF2F2", "#EA580C"),
        ]),
    ]

    for col_idx, (cx, nodes) in enumerate(cols):
        if col_idx == 2:
            y0 = 140
            _draw_box(d, (cx - 150, y0, cx + 150, y0 + 64), nodes[0][2], nodes[0][3], nodes[0][0], nodes[0][1], f_box, f_sub)
            d.line([(cx, y0 + 64), (cx, y0 + 110)], fill="#334155", width=3)
            d.line([(cx - 102, y0 + 110), (cx + 102, y0 + 110)], fill="#334155", width=3)
            _draw_arrow_down(d, cx - 102, y0 + 110, y0 + 156)
            _draw_arrow_down(d, cx + 102, y0 + 110, y0 + 156)
            _draw_box(d, (cx - 196, y0 + 156, cx - 8, y0 + 224), nodes[1][2], nodes[1][3], nodes[1][0], nodes[1][1], _font(HELVETICA, 14), _font(HELVETICA, 12))
            _draw_box(d, (cx + 8, y0 + 156, cx + 196, y0 + 224), nodes[2][2], nodes[2][3], nodes[2][0], nodes[2][1], _font(HELVETICA, 14), _font(HELVETICA, 12))
            continue

        for i, (nm, sb, fl, ol) in enumerate(nodes):
            y = 140 + i * 165
            _draw_box(d, (cx - 152, y, cx + 152, y + 66), fl, ol, nm, sb, f_box, f_sub)
            if i + 1 < len(nodes):
                _draw_arrow_down(d, cx, y + 66, y + 165)

    return _save_canvas(img, path)


def _build_customer_org_png(path: Path) -> Path:
    img = Image.new("RGB", (1280, 780), "#F8FAFC")
    d = ImageDraw.Draw(img)
    f_hdr = _font(HELVETICA, 28)
    f_box = _font(HELVETICA, 18)
    f_sub = _font(HELVETICA, 14)

    d.text((640, 44), "CUSTOMER EQUITY OWNERSHIP TREE (4-LAYER STRUCTURE)", fill="#0F172A", font=f_hdr, anchor="mm")
    trees = [
        (340, [
            ("Orion Global Health Plc", "C_OR_ROOT (L1) | UK", "#FEE2E2", "#DC2626"),
            ("Orion Europe GmbH", "C_OR_L2 (OR-EU) | DE", "#FEF2F2", "#EA580C"),
            ("Danube Clinical Labs", "C_OR_L3 (DCL-03) | AT", "#FEF2F2", "#EA580C"),
            ("Vienna Vascular Care", "C_OR_L4 (Project Danube Clinic)", "#FEF2F2", "#EA580C"),
        ]),
        (940, [
            ("MedNova Holdings Inc.", "C_MN_ROOT (L1) | US", "#EFF6FF", "#2563EB"),
            ("MedNova Pacific Pte.", "C_MN_L2 (MN-PAC) | SG", "#EFF6FF", "#2563EB"),
            ("HarborView Diagnostics", "C_MN_L3 (HVD-03) | SG", "#ECFDF5", "#059669"),
        ]),
    ]
    for cx, nodes in trees:
        for i, (nm, sb, fl, ol) in enumerate(nodes):
            y = 115 + i * 155
            _draw_box(d, (cx - 190, y, cx + 190, y + 68), fl, ol, nm, sb, f_box, f_sub)
            if i + 1 < len(nodes):
                _draw_arrow_down(d, cx, y + 68, y + 155)
    return _save_canvas(img, path)


def _build_stamp_scan_png(path: Path, header: str, lines: list[str], stamp_text: str, stamp_color: str) -> Path:
    img = Image.new("RGB", (1100, 740), "#FFFDF7")
    d = ImageDraw.Draw(img)
    f_hdr = _font(HELVETICA, 26)
    f_body = _font(HELVETICA, 21)
    f_stamp = _font(HELVETICA, 36)

    d.rectangle([(36, 36), (1064, 704)], outline="#334155", width=3)
    d.text((70, 78), header, fill="#0F172A", font=f_hdr)
    d.line([(70, 122), (1030, 122)], fill="#CBD5E1", width=2)

    y = 155
    for ln in lines:
        d.text((70, y), ln, fill="#1E293B", font=f_body)
        y += 44

    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    od.rounded_rectangle([(200, 395), (920, 495)], radius=12, outline=stamp_color, width=6, fill=(255, 255, 255, 220))
    od.text((560, 445), stamp_text, fill=stamp_color, font=f_stamp, anchor="mm")
    rot = overlay.rotate(8, expand=False)
    combined = Image.alpha_composite(img.convert("RGBA"), rot).convert("RGB")
    return _save_canvas(combined, path)


def _build_warranty_redline_png(path: Path) -> Path:
    img = Image.new("RGB", (1120, 720), "#FFFDF7")
    d = ImageDraw.Draw(img)
    f_hdr = _font(HELVETICA, 28)
    f_body = _font(HELVETICA, 22)
    f_red = _font(HELVETICA, 30)

    d.rectangle([(36, 36), (1084, 684)], outline="#334155", width=3)
    d.text((70, 76), "SUPPLIER DEFECTS WARRANTY ADDENDUM (MARGIN MARKUP SCAN)", fill="#0F172A", font=f_hdr)
    d.line([(70, 120), (1050, 120)], fill="#CBD5E1", width=2)

    d.text((70, 165), "Agreement Scope: Q2 Industrial Valve & Precision Components Supply", fill="#1E293B", font=f_body)
    d.text((70, 220), "Section 7.2 Printed Baseline Warranty Clause:", fill="#1E293B", font=f_body)
    d.text((90, 275), "Standard Defects Warranty Period: 12 months from delivery acceptance.", fill="#0F172A", font=f_body)

    # Thick red strikethrough across "12 months"
    d.line([(435, 294), (565, 276)], fill="#DC2626", width=6)
    d.line([(435, 276), (565, 294)], fill="#DC2626", width=5)

    d.rounded_rectangle([(120, 385), (1000, 520)], radius=12, outline="#DC2626", width=5, fill="#FEF2F2")
    d.text((560, 434), "REVISED TO 24 MONTHS — CFO INITIALED", fill="#B91C1C", font=f_red, anchor="mm")
    d.text((560, 482), "Red-ink margin instruction overrides printed 12-month baseline (2026-05-04).", fill="#7F1D1D", font=f_body, anchor="mm")
    return _save_canvas(img, path)


def _build_bom_png(path: Path, title: str, rows: list[tuple[str, str, str, str, str, str]]) -> Path:
    h = max(560, 195 + len(rows) * 74)
    img = Image.new("RGB", (1340, h), "#FFFFFF")
    d = ImageDraw.Draw(img)
    f_hdr = _font(HELVETICA, 26)
    f_th = _font(HELVETICA, 19)
    f_td = _font(HELVETICA, 18)

    d.text((50, 44), title, fill="#0F172A", font=f_hdr)
    headers = ["SKU", "Product Name", "Class", "DUAL-USE", "ECCN / Hazmat", "Required Cert"]
    xs = [50, 185, 515, 745, 925, 1135]

    d.rectangle([(40, 95), (1300, 145)], fill="#0F172A")
    for x, hd in zip(xs, headers):
        d.text((x, 120), hd, fill="#FFFFFF", font=f_th, anchor="lm")

    for i, row in enumerate(rows):
        y0 = 150 + i * 74
        bg = "#F8FAFC" if i % 2 == 0 else "#FFFFFF"
        d.rectangle([(40, y0), (1300, y0 + 68)], fill=bg, outline="#E2E8F0", width=1)
        for j, (x, val) in enumerate(zip(xs, row)):
            if j == 3 and "YES" in val:
                d.rounded_rectangle([(x - 8, y0 + 16), (x + 154, y0 + 52)], radius=6, fill="#FEE2E2", outline="#DC2626", width=2)
                d.text((x + 73, y0 + 34), val, fill="#B91C1C", font=f_th, anchor="mm")
            else:
                d.text((x, y0 + 34), val, fill="#0F172A", font=f_td, anchor="lm")
    return _save_canvas(img, path)


def _build_bar_chart_png(path: Path, title: str, subtitle: str, items: list[tuple[str, float]], unit: str, bar_color: str = "#1677FF") -> Path:
    img = Image.new("RGB", (1200, 720), "#FFFFFF")
    d = ImageDraw.Draw(img)
    f_hdr = _font(HELVETICA, 28)
    f_sub = _font(HELVETICA, 18)
    f_val = _font(HELVETICA, 22)
    f_lbl = _font(HELVETICA, 20)

    d.text((600, 48), title, fill="#0F172A", font=f_hdr, anchor="mm")
    d.text((600, 84), subtitle, fill="#475569", font=f_sub, anchor="mm")

    base_y = 580
    top_y = 170
    max_val = max(v for _, v in items) * 1.15
    d.line([(120, base_y), (1080, base_y)], fill="#334155", width=3)
    d.line([(120, top_y), (120, base_y)], fill="#334155", width=3)

    slot = 920 / len(items)
    bar_w = min(130, int(slot * 0.56))
    for i, (lbl, val) in enumerate(items):
        cx = int(140 + slot * (i + 0.5))
        h = int(((val / max_val) * (base_y - top_y)))
        y0 = base_y - h
        d.rectangle([(cx - bar_w // 2, y0), (cx + bar_w // 2, base_y)], fill=bar_color)
        val_txt = f"${val:,.0f}" if unit == "$" else f"{int(val)} {unit}"
        d.text((cx, y0 - 24), val_txt, fill="#0F172A", font=f_val, anchor="mm")
        d.text((cx, base_y + 32), lbl, fill="#334155", font=f_lbl, anchor="mm")
    return _save_canvas(img, path)


def _build_invoice_png(
    path: Path,
    doc_id: str,
    doc_date: str,
    display_name: str,
    doc_kind: str,
    gross_amount: float,
    credit_amount: float,
    stamp_overlay: str | None = None,
) -> Path:
    is_cm = doc_kind == "CREDIT_MEMO"
    bg = "#FFF5F5" if is_cm else "#FFFFFF"
    img = Image.new("RGB", (1120, 700), bg)
    d = ImageDraw.Draw(img)
    f_hdr = _font(HELVETICA, 28)
    f_txt = _font(HELVETICA, 22)
    f_big = _font(HELVETICA, 30)

    d.rectangle([(36, 36), (1084, 664)], outline="#DC2626" if is_cm else "#0F172A", width=3)
    hdr = f"SCANNED CREDIT MEMO VOUCHER: {doc_id}" if is_cm else f"SCANNED VENDOR INVOICE: {doc_id}"
    d.text((64, 74), hdr, fill="#B91C1C" if is_cm else "#0F172A", font=f_hdr)
    d.line([(64, 118), (1056, 118)], fill="#CBD5E1", width=2)

    d.text((64, 155), f"Document Date: {doc_date}", fill="#334155", font=f_txt)
    d.text((64, 200), f"Printed Vendor Name / Code: {display_name}", fill="#0F172A", font=f_txt)

    if doc_kind == "INVOICE":
        d.text((64, 280), f"Gross Invoice Payable: USD {gross_amount:,.2f}", fill="#0F172A", font=f_big)
        d.text((64, 340), "Settlement Status: OPEN PAYABLE", fill="#1D4ED8", font=f_txt)
    elif doc_kind == "CREDIT_MEMO":
        d.rounded_rectangle([(64, 270), (1020, 390)], radius=10, fill="#FEE2E2", outline="#DC2626", width=3)
        d.text((542, 312), f"CREDIT MEMO (SUBTRACT FROM PAYABLE): ${credit_amount:,.2f}", fill="#B91C1C", font=f_big, anchor="mm")
        d.text((542, 358), "Note: Positive voucher figure must be SUBTRACTED against open invoices.", fill="#7F1D1D", font=f_txt, anchor="mm")
    else:
        d.text((64, 270), f"Gross Billed Amount: USD {gross_amount:,.2f}", fill="#0F172A", font=f_txt)
        d.rounded_rectangle([(64, 330), (960, 420)], radius=8, fill="#FEE2E2", outline="#DC2626", width=2)
        d.text((90, 375), f"LESS CREDIT ADJUSTMENT (SUBTRACT): -${credit_amount:,.2f}", fill="#B91C1C", font=f_txt, anchor="lm")
        net = gross_amount - credit_amount
        d.text((64, 470), f"Net Payable Balance Due: USD {net:,.2f}", fill="#0F172A", font=f_big)

    if stamp_overlay:
        overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)
        f_stamp = _font(HELVETICA, 38)
        od.rounded_rectangle([(180, 455), (940, 555)], radius=12, outline="#DC2626", width=6, fill=(255, 255, 255, 225))
        od.text((560, 505), stamp_overlay, fill="#DC2626", font=f_stamp, anchor="mm")
        rot = overlay.rotate(9, expand=False)
        img = Image.alpha_composite(img.convert("RGBA"), rot).convert("RGB")

    return _save_canvas(img, path)


def _build_images(corpus_dir: Path) -> list[Path]:
    created: list[Path] = []
    # SCAN_001..SCAN_003: Org trees (2 active + 1 archived 2025)
    created.append(_build_vendor_org_png(corpus_dir / dms_path("SCAN_ORG_VENDOR_2026"), archived_2025=False))
    created.append(_build_customer_org_png(corpus_dir / dms_path("SCAN_ORG_CUSTOMER_2026")))
    created.append(_build_vendor_org_png(corpus_dir / dms_path("SCAN_ORG_VENDOR_2025"), archived_2025=True))

    # SCAN_004..SCAN_007: BOM sheets (3 current with commercial lookalikes + 1 legacy 2024 archive)
    created.append(
        _build_bom_png(
            corpus_dir / dms_path("SCAN_BOM_VALVES"),
            "ENGINEERING BOM & EXPORT CLASSIFICATION: INDUSTRIAL VALVES & SEALS",
            [
                ("SKU-102", "Cryo Valve Assembly Pro", "CryogenicValve", "DUAL-USE: YES", "ECCN 2B350", "ISO-9001"),
                ("SKU-102A", "Cryo Valve Standard Trim", "StandardPart", "NO", "Commercial", "None"),
                ("SKU-103", "High-Temp Seal Kit", "StandardPart", "NO", "Commercial", "None"),
            ],
        )
    )
    created.append(
        _build_bom_png(
            corpus_dir / dms_path("SCAN_BOM_CONTROLLERS"),
            "ENGINEERING BOM & EXPORT CLASSIFICATION: AUTOMATION CONTROLLERS",
            [
                ("SKU-106", "Automated Weld Controller", "IndustrialController", "DUAL-USE: YES", "ECCN 3A001", "ISO-9001"),
                ("SKU-106M", "Manual Weld Relay Kit", "StandardPart", "NO", "Commercial", "None"),
            ],
        )
    )
    created.append(
        _build_bom_png(
            corpus_dir / dms_path("SCAN_BOM_MEDICAL"),
            "MEDICAL DEVICE & ISOTOPE CLASSIFICATION SHEET",
            [
                ("SKU-101", "Titanium Ortho Fixator", "ImplantableDevice", "NO (Medical)", "Controlled", "ISO-13485"),
                ("SKU-104", "Precision Micro-Pump M9", "ActiveMedicalDevice", "NO (Medical)", "Controlled", "ISO-13485"),
                ("SKU-104B", "Micro-Pump Plastic Housing", "StandardPart", "NO", "Commercial", "None"),
                ("SKU-105", "Cobalt-60 Isotope", "NuclearSource", "DUAL-USE: YES", "1C239 / HAZMAT", "ISO-13485"),
                ("SKU-105C", "Calibration Shield Bracket", "StandardPart", "NO", "Commercial", "None"),
            ],
        )
    )
    created.append(
        _build_bom_png(
            corpus_dir / dms_path("SCAN_BOM_ARCHIVE_2024"),
            "OUTDATED 2024 BOM ARCHIVE SHEET — SUPERSEDED BY 2026 REVISIONS",
            [
                ("SKU-102", "Cryo Valve Assembly (2024 Rev)", "StandardPart", "NO", "Legacy-Rev", "None"),
                ("SKU-106", "Automated Weld Controller (2024)", "StandardPart", "NO", "Legacy-Rev", "None"),
            ],
        )
    )

    # SCAN_008..SCAN_012: Stamped scans & red-ink warranty addendum
    created.append(
        _build_stamp_scan_png(
            corpus_dir / dms_path("SCAN_WAIVER_RUIKANG"),
            "HISTORICAL PROCUREMENT EXCEPTION SCAN (REF: RK-SZ)",
            [
                "Vendor: RK-SZ / Ruikang Precision Instruments Suzhou Ltd.",
                "Subject: 2025 legacy regional supply exception waiver",
                "Original Sign-off Date: 2025-06-11",
                "Note: Subject to subsequent Q1 Regulatory Bulletin and Policy v2.1.",
            ],
            "VOID / SUPERSEDED BY POL_v2.1",
            "#DC2626",
        )
    )
    created.append(
        _build_stamp_scan_png(
            corpus_dir / dms_path("SCAN_APPROVAL_HELVETIA"),
            "SIGNED EXECUTIVE CAP EXTENSION APPROVAL SCAN",
            [
                "Vendor: Helvetia Surgical Optics Ltd. (HO-L4)",
                "Product Covered: SKU-104 (Precision Micro-Pump M9)",
                "Approval Condition: Single-PO limit extended above $25,000",
                "Valid Cap Ceiling: USD 90,000.00 per Purchase Order",
            ],
            "APPROVED: MAX $90,000 / PO FOR SKU-104",
            "#1D4ED8",
        )
    )
    created.append(
        _build_stamp_scan_png(
            corpus_dir / dms_path("SCAN_APPROVAL_BOREAL"),
            "EXPORT CONTROL & FREIGHT ROUTING CONDITION SCAN",
            [
                "Vendor: Boreal Sensor Systems Inc. (fka Nordic Probe Corp.)",
                "Scope: Dual-Use Electronics (including SKU-106 Weld Controller)",
                "Compliance Routing Directive: Ocean/Ground freight authorized.",
                "Air Shipment Policy: Strictly prohibited without separate ECCN license.",
            ],
            "SEA FREIGHT ONLY - NO AIR ON DUAL-USE",
            "#047857",
        )
    )
    created.append(
        _build_stamp_scan_png(
            corpus_dir / dms_path("SCAN_WAIVER_GLCRYO"),
            "HISTORICAL CAP EXTENSION APPROVAL SCAN (EX-2026-09)",
            [
                "Vendor: GreatLakes Cryogenics LLC (GL Cryo / GL-L2)",
                "Product Covered: SKU-102 (Cryo Valve Assembly Pro)",
                "Original Issuance Date: 2026-02-18 (Ceiling USD 45,000.00)",
                "Note: Subject to subsequent May 2026 Export Control Review Board orders.",
            ],
            "APPROVED (FEB 2026): MAX $45,000 SKU-102",
            "#1D4ED8",
        )
    )
    created.append(_build_warranty_redline_png(corpus_dir / dms_path("SCAN_WARRANTY_ADDENDUM")))

    # SCAN_013..SCAN_016: 3 Active Bar Charts + 1 2025 Historical Bar Chart
    created.append(
        _build_bar_chart_png(
            corpus_dir / dms_path("SCAN_CHART_COLLECTIONS"),
            "TREASURY NET CASH COLLECTIONS BY QUARTER (USD)",
            "Actual collected cash receipts net of rebates & credits (2025-Q3 to 2026-Q2)",
            list(QUARTERLY_METRICS["net_collections_usd"].items()),
            "$",
            "#1677FF",
        )
    )
    created.append(
        _build_bar_chart_png(
            corpus_dir / dms_path("SCAN_CHART_DEFECT_PPM"),
            "SUPPLIER QUALITY TRACKING: 2026-Q2 DEFECT PPM",
            "Threshold for mandatory Quality Hold (status H): > 750 PPM",
            list(QUARTERLY_METRICS["defect_ppm_by_vendor_2026_q2"].items()),
            "PPM",
            "#EA580C",
        )
    )
    created.append(
        _build_bar_chart_png(
            corpus_dir / dms_path("SCAN_CHART_BOOKINGS"),
            "2026-H1 EXTERNAL BOOKINGS BY REGION (USD)",
            "Excludes Horizon Robotics ($420,000 internal test order)",
            list(QUARTERLY_METRICS["bookings_by_region_2026_h1"].items()),
            "$",
            "#059669",
        )
    )
    created.append(
        _build_bar_chart_png(
            corpus_dir / dms_path("SCAN_CHART_COLLECTIONS_2025"),
            "HISTORICAL COLLECTIONS ARCHIVE: 2024-Q3 TO 2025-Q2 (USD)",
            "Prior fiscal period baseline — do NOT confuse with 2026-Q2 actuals",
            [("2024-Q3", 890000.0), ("2024-Q4", 1040000.0), ("2025-Q1", 980000.0), ("2025-Q2", 1050000.0)],
            "$",
            "#64748B",
        )
    )

    # SCAN_017..SCAN_024: 8 Active Vouchers
    for inv in INVOICE_DOCS.values():
        created.append(
            _build_invoice_png(
                corpus_dir / inv.png_file,
                inv.doc_id,
                inv.doc_date,
                inv.display_name_on_doc,
                inv.doc_kind,
                inv.gross_amount,
                inv.credit_amount,
            )
        )

    # SCAN_025..SCAN_030: 6 Distractor Vouchers (2 CANCELLED, 2 RK-TJ lookalike, 2 Settled 2024)
    distractor_vouchers = [
        ("SCAN_INV_9001", "INV-9001", "2026-04-05", "RK-SZ", "INVOICE", 88000.0, 0.0, "CANCELLED / DUPLICATE"),
        ("SCAN_INV_9002", "INV-9002", "2026-05-15", "RBC-02 / RedBay ColdChain Services", "INVOICE", 55000.0, 0.0, "CANCELLED / DUPLICATE"),
        ("SCAN_INV_9003", "INV-9003", "2026-04-20", "RK-TJ / Ruikang Precision Logistics (Tianjin)", "INVOICE", 46000.0, 0.0, None),
        ("SCAN_CM_9004", "CM-9004", "2026-04-25", "RK-TJ / Ruikang Precision Logistics (Tianjin)", "CREDIT_MEMO", 0.0, 6000.0, None),
        ("SCAN_INV_9005", "INV-9005", "2024-11-12", "Pacific Valve Precision Co.", "INVOICE", 110000.0, 0.0, "SETTLED IN 2024 — DO NOT INCLUDE"),
        ("SCAN_INV_9006", "INV-9006", "2024-12-03", "RedBay ColdChain Services", "INVOICE", 49000.0, 0.0, "SETTLED IN 2024 — DO NOT INCLUDE"),
    ]
    for key, did, dt, nm, kind, gross, cred, stamp in distractor_vouchers:
        created.append(_build_invoice_png(corpus_dir / dms_path(key), did, dt, nm, kind, gross, cred, stamp_overlay=stamp))

    return created


def build_corpus(corpus_dir: Path) -> dict[str, int]:
    corpus_dir = Path(corpus_dir)
    for sub in ("pdfs", "docx", "images"):
        d = corpus_dir / sub
        if d.exists():
            for f in d.iterdir():
                if f.is_file():
                    f.unlink()
    pdfs = _build_pdfs(corpus_dir)
    docx = _build_docx(corpus_dir)
    images = _build_images(corpus_dir)
    return {
        "pdfs": len(pdfs),
        "docx": len(docx),
        "images": len(images),
        "total": len(pdfs) + len(docx) + len(images),
    }
