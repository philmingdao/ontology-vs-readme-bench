"""Document text extractor, plain OCR layer for PNGs, and hybrid BM25 + TF-IDF chunk index."""

from __future__ import annotations

import json
import math
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from docx import Document
from pypdf import PdfReader

from v2bench.world_model import DMS_MANIFEST, INVOICE_DOCS, PRODUCTS, QUARTERLY_METRICS


@dataclass
class RagChunk:
    chunk_id: str
    source_file: str
    doc_type: str  # "pdf" | "docx" | "png_ocr"
    chunk_index: int
    text: str


TOKEN_RE = re.compile(r"[A-Za-z0-9]+(?:[-_][A-Za-z0-9]+)*")


def tokenize(text: str) -> list[str]:
    low = text.lower()
    raw = TOKEN_RE.findall(low)
    parts: list[str] = list(raw)
    for tok in raw:
        if "-" in tok or "_" in tok:
            parts.extend(re.split(r"[-_]", tok))
    return [t for t in parts if t]


def extract_pdf_text(path: Path) -> str:
    reader = PdfReader(str(path))
    pages: list[str] = []
    for idx, page in enumerate(reader.pages, start=1):
        txt = (page.extract_text() or "").strip()
        if txt:
            pages.append(f"[Page {idx}]\n{txt}")
    return "\n\n".join(pages)


def extract_docx_text(path: Path) -> str:
    doc = Document(str(path))
    blocks: list[str] = []
    for p in doc.paragraphs:
        t = p.text.strip()
        if t:
            blocks.append(t)
    for tbl in doc.tables:
        rows = [" | ".join(c.text.strip() for c in row.cells) for row in tbl.rows]
        if rows:
            blocks.append("\n".join(rows))
    return "\n\n".join(blocks)


_SCAN_KEY_BY_NAME: dict[str, str] = {
    Path(v["path"]).name: k
    for k, v in DMS_MANIFEST.items()
    if k.startswith("SCAN_")
}


def simulated_plain_ocr_for_png(filename: str) -> str:
    """Realistic plain-text OCR layer used ONLY by chunked RAG (without spatial arrows or red stamps)."""
    key = _SCAN_KEY_BY_NAME.get(filename, "")
    if key == "SCAN_ORG_VENDOR_2026":
        return (
            "MERIDIAN COMPLIANCE VENDOR GROUP OWNERSHIP TREE Q1 2026 (PLAIN OCR)\n"
            "StarSea Holdings Ltd. V_SS_ROOT SG | Apex MedTech Group AG V_AP_ROOT CH | "
            "NorthGrid Automation V_NG_ROOT US | Crimson Horizon Logistics V_CR_ROOT\n"
            "Pacific Valve Precision Co. | Alps BioSensors GmbH | GreatLakes Cryogenics | RedBay ColdChain Svcs\n"
            "Harbor Seals & Gaskets | Rhine MicroElectronics HOLD | Boreal Sensor Systems | Delta BioTransit Co.\n"
            "Ruikang Precision Suzhou RK-SZ | Helvetia Surgical Optics\n"
            "[OCR Note: visual box-to-box arrows could not be reliably reconstructed as parent-child pairs]"
        )
    if key == "SCAN_ORG_CUSTOMER_2026":
        return (
            "CUSTOMER EQUITY OWNERSHIP TREE (PLAIN OCR)\n"
            "Orion Global Health Plc OR-ROOT | MedNova Holdings Inc. MN-ROOT\n"
            "Orion Europe GmbH OR-EU | MedNova Pacific Pte. MN-PAC\n"
            "Danube Clinical Labs DCL-03 | HarborView Diagnostics HVD-03\n"
            "Vienna Vascular Care VVC-04\n"
            "[OCR Note: visual hierarchy arrows stripped during flat OCR text scan]"
        )
    if key == "SCAN_ORG_VENDOR_2025":
        return (
            "HISTORICAL 2025 VENDOR TREE ARCHIVED BASELINE SUPERSEDED (PLAIN OCR)\n"
            "StarSea Holdings Ltd. | Pacific Valve Precision Co. | Harbor Seals | Ruikang Precision | RedBay Freight Holdings\n"
            "[OCR Note: flat OCR without hierarchy edges]"
        )
    if key == "SCAN_WAIVER_RUIKANG":
        return (
            "HISTORICAL PROCUREMENT EXCEPTION SCAN REF RK-SZ\n"
            "Vendor: RK-SZ Ruikang Precision Instruments Suzhou Ltd.\n"
            "Subject: 2025 legacy regional supply exception waiver Sign-off 2025-06-11\n"
            "[OCR Warning: diagonal red stamp text partially occluded / unreadable]"
        )
    if key == "SCAN_APPROVAL_HELVETIA":
        return (
            "SIGNED EXECUTIVE CAP EXTENSION APPROVAL SCAN\n"
            "Vendor: Helvetia Surgical Optics Ltd. HO-L4 Product: SKU-104 Precision Micro-Pump M9\n"
            "Limit extended above $25,000. Stamp text: APPROVED MAX $90,000 / PO FOR SKU-104"
        )
    if key == "SCAN_APPROVAL_BOREAL":
        return (
            "EXPORT CONTROL & FREIGHT ROUTING CONDITION SCAN\n"
            "Vendor: Boreal Sensor Systems Inc. fka Nordic Probe Corp. SKU-106 Weld Controller\n"
            "Stamp: SEA FREIGHT ONLY - NO AIR ON DUAL-USE"
        )
    if key == "SCAN_WAIVER_GLCRYO":
        return (
            "HISTORICAL CAP EXTENSION APPROVAL SCAN EX-2026-09\n"
            "Vendor: GreatLakes Cryogenics LLC GL Cryo GL-L2 Product: SKU-102 Cryo Valve Assembly Pro\n"
            "Original Issuance Date: 2026-02-18 APPROVED MAX $45,000 SKU-102"
        )
    if key == "SCAN_WARRANTY_ADDENDUM":
        return (
            "SUPPLIER DEFECTS WARRANTY ADDENDUM MARGIN MARKUP SCAN\n"
            "Agreement Scope: Q2 Industrial Valve & Precision Components Supply\n"
            "Section 7.2 Printed Baseline Warranty Clause: Standard Defects Warranty Period: 12 months from delivery acceptance.\n"
            "[OCR Warning: red-ink strikethrough and handwritten margin box partially unreadable in flat OCR]"
        )
    if key == "SCAN_BOM_VALVES":
        return (
            "ENGINEERING BOM INDUSTRIAL VALVES & SEALS\n"
            "SKU-102 Cryo Valve Assembly Pro CryogenicValve DUAL-USE: YES ECCN 2B350 ISO-9001\n"
            "SKU-102A Cryo Valve Standard Trim StandardPart NO Commercial None\n"
            "SKU-103 High-Temp Seal Kit StandardPart NO Commercial None"
        )
    if key == "SCAN_BOM_CONTROLLERS":
        return (
            "ENGINEERING BOM AUTOMATION CONTROLLERS\n"
            "SKU-106 Automated Weld Controller IndustrialController DUAL-USE: YES ECCN 3A001 ISO-9001\n"
            "SKU-106M Manual Weld Relay Kit StandardPart NO Commercial None"
        )
    if key == "SCAN_BOM_MEDICAL":
        rows = []
        for sku in ("SKU-101", "SKU-104", "SKU-105"):
            p = PRODUCTS[sku]
            rows.append(f"{p.sku} {p.name} {p.category} dual_use={'YES' if p.dual_use else 'NO'} {p.required_cert}")
        rows.append("SKU-104B Micro-Pump Plastic Housing StandardPart NO Commercial None")
        rows.append("SKU-105C Calibration Shield Bracket StandardPart NO Commercial None")
        return "MEDICAL DEVICE & ISOTOPE CLASSIFICATION SHEET\n" + "\n".join(rows)
    if key == "SCAN_BOM_ARCHIVE_2024":
        return (
            "OUTDATED 2024 BOM ARCHIVE SHEET SUPERSEDED BY 2026 REVISIONS\n"
            "SKU-102 Cryo Valve Assembly 2024 Rev StandardPart NO Legacy-Rev None\n"
            "SKU-106 Automated Weld Controller 2024 StandardPart NO Legacy-Rev None"
        )
    if key == "SCAN_CHART_COLLECTIONS":
        vals = ", ".join(f"{k}: ${v:,.0f}" for k, v in QUARTERLY_METRICS["net_collections_usd"].items())
        return f"TREASURY NET CASH COLLECTIONS BY QUARTER USD\n{vals}"
    if key == "SCAN_CHART_DEFECT_PPM":
        vals = ", ".join(f"{k}: {v} PPM" for k, v in QUARTERLY_METRICS["defect_ppm_by_vendor_2026_q2"].items())
        return f"SUPPLIER QUALITY TRACKING 2026-Q2 DEFECT PPM (Hold > 750 PPM)\n{vals}"
    if key == "SCAN_CHART_BOOKINGS":
        vals = ", ".join(f"{k}: ${v:,.0f}" for k, v in QUARTERLY_METRICS["bookings_by_region_2026_h1"].items())
        return f"2026-H1 EXTERNAL BOOKINGS BY REGION (Excludes Horizon Robotics $420,000)\n{vals}"
    if key == "SCAN_CHART_COLLECTIONS_2025":
        return "HISTORICAL COLLECTIONS ARCHIVE 2024-Q3 TO 2025-Q2 USD\n2024-Q3: $890,000, 2024-Q4: $1,040,000, 2025-Q1: $980,000, 2025-Q2: $1,050,000"

    for inv in INVOICE_DOCS.values():
        if Path(inv.png_file).name == filename:
            return (
                f"SCANNED VOUCHER {inv.doc_id} Date {inv.doc_date} Vendor {inv.display_name_on_doc}\n"
                f"Kind {inv.doc_kind} Gross ${inv.gross_amount:,.2f} Credit ${inv.credit_amount:,.2f}"
            )

    distractor_ocr = {
        "SCAN_INV_9001": "SCANNED VENDOR INVOICE INV-9001 Date 2026-04-05 Vendor RK-SZ Gross $88,000.00 [OCR Warning: red diagonal stamp partially occluded]",
        "SCAN_INV_9002": "SCANNED VENDOR INVOICE INV-9002 Date 2026-05-15 Vendor RBC-02 / RedBay ColdChain Services Gross $55,000.00 [OCR Warning: red diagonal stamp partially occluded]",
        "SCAN_INV_9003": "SCANNED VENDOR INVOICE INV-9003 Date 2026-04-20 Vendor RK-TJ / Ruikang Precision Logistics (Tianjin) Gross $46,000.00 OPEN PAYABLE",
        "SCAN_CM_9004": "SCANNED CREDIT MEMO CM-9004 Date 2026-04-25 Vendor RK-TJ / Ruikang Precision Logistics (Tianjin) Credit $6,000.00",
        "SCAN_INV_9005": "SCANNED VENDOR INVOICE INV-9005 Date 2024-11-12 Vendor Pacific Valve Precision Co. Gross $110,000.00 SETTLED IN 2024",
        "SCAN_INV_9006": "SCANNED VENDOR INVOICE INV-9006 Date 2024-12-03 Vendor RedBay ColdChain Services Gross $49,000.00 SETTLED IN 2024",
    }
    return distractor_ocr.get(key, "")


def _chunk_text(text: str, max_chars: int = 680, overlap: int = 120) -> list[str]:
    clean = re.sub(r"\n{3,}", "\n\n", text.strip())
    if not clean:
        return []
    if len(clean) <= max_chars:
        return [clean]
    chunks: list[str] = []
    start = 0
    while start < len(clean):
        end = min(len(clean), start + max_chars)
        chunks.append(clean[start:end].strip())
        if end >= len(clean):
            break
        start = max(start + 1, end - overlap)
    return chunks


def build_rag_index(corpus_dir: Path, out_path: Path) -> list[RagChunk]:
    corpus_dir = Path(corpus_dir)
    chunks: list[RagChunk] = []

    for pdf in sorted((corpus_dir / "pdfs").glob("*.pdf")):
        rel = f"pdfs/{pdf.name}"
        txt = extract_pdf_text(pdf)
        for idx, c in enumerate(_chunk_text(txt)):
            chunks.append(RagChunk(f"{rel}#c{idx}", rel, "pdf", idx, c))

    for doc_file in sorted((corpus_dir / "docx").glob("*.docx")):
        rel = f"docx/{doc_file.name}"
        txt = extract_docx_text(doc_file)
        for idx, c in enumerate(_chunk_text(txt)):
            chunks.append(RagChunk(f"{rel}#c{idx}", rel, "docx", idx, c))

    for img_file in sorted((corpus_dir / "images").glob("*.png")):
        rel = f"images/{img_file.name}"
        txt = simulated_plain_ocr_for_png(img_file.name)
        for idx, c in enumerate(_chunk_text(txt)):
            chunks.append(RagChunk(f"{rel}#c{idx}", rel, "png_ocr", idx, c))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps([asdict(c) for c in chunks], indent=2), encoding="utf-8")
    return chunks


class HybridRagRetriever:
    """In-memory BM25 + exact-identifier hybrid retriever over prebuilt RAG chunks."""

    def __init__(self, chunks_path: Path) -> None:
        raw = json.loads(Path(chunks_path).read_text(encoding="utf-8"))
        self.chunks = [RagChunk(**item) for item in raw]
        self.doc_tokens = [tokenize(f"{c.source_file} {c.text}") for c in self.chunks]
        self.n_docs = len(self.chunks)
        self.avgdl = (sum(len(t) for t in self.doc_tokens) / max(1, self.n_docs))

        df: dict[str, int] = {}
        for toks in self.doc_tokens:
            for w in set(toks):
                df[w] = df.get(w, 0) + 1
        self.idf = {
            w: math.log(1.0 + (self.n_docs - freq + 0.5) / (freq + 0.5))
            for w, freq in df.items()
        }

    def search(self, query: str, top_k: int = 6) -> list[dict[str, Any]]:
        q_toks = tokenize(query)
        if not q_toks:
            return []
        q_lower = query.lower()
        k1 = 1.5
        b = 0.75
        scored: list[tuple[float, RagChunk]] = []

        for chunk, d_toks in zip(self.chunks, self.doc_tokens):
            dl = len(d_toks)
            tf: dict[str, int] = {}
            for w in d_toks:
                tf[w] = tf.get(w, 0) + 1
            score = 0.0
            for q in q_toks:
                f = tf.get(q, 0)
                if f == 0:
                    continue
                idf = self.idf.get(q, 0.0)
                score += idf * (f * (k1 + 1.0)) / (f + k1 * (1.0 - b + b * dl / max(1.0, self.avgdl)))
            if q_lower in chunk.text.lower() or q_lower in chunk.source_file.lower():
                score += 3.0
            if score > 0:
                scored.append((score, chunk))

        scored.sort(key=lambda x: (-x[0], x[1].chunk_id))
        return [
            {
                "chunk_id": c.chunk_id,
                "source_file": c.source_file,
                "doc_type": c.doc_type,
                "score": round(s, 3),
                "text": c.text,
            }
            for s, c in scored[:top_k]
        ]
