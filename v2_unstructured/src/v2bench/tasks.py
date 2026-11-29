"""40 tiered high-interference unstructured benchmark tasks (T1_01..T4_10) with regime tags & zero filename leakage."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from v2bench.world_model import (
    CERTIFICATES,
    CONTRACTS,
    INVOICE_DOCS,
    OPEN_UNSTRUCTURED_FACTS,
    ORGS,
    PO_REQUESTS,
    PRODUCTS,
    QUARTERLY_METRICS,
    dms_path,
    effective_contract_terms,
    evaluate_po_policy,
    is_effectively_sanctioned,
    net_amount_for_entity,
)


@dataclass(frozen=True)
class TaskSpec:
    task_id: str
    tier: int
    answer_type: str  # "number" | "string" | "set" | "policy"
    question: str
    gold_citations: tuple[str, ...]
    gold_fn: Callable[[], Any]
    regime: str = "formal_graph"  # "formal_graph" | "version_precedence" | "multimodal_visual" | "open_unstructured"


def _sum_sanctioned_vouchers() -> float:
    total = 0.0
    for inv in INVOICE_DOCS.values():
        if is_effectively_sanctioned(inv.entity_id):
            total += inv.gross_amount - inv.credit_amount
    return total


def _all_sanctioned_vendors() -> list[str]:
    return sorted(
        org.legal_name
        for org in ORGS.values()
        if org.role == "vendor" and is_effectively_sanctioned(org.entity_id)
    )


def _sanctioned_contract_counterparties() -> list[str]:
    return sorted(
        ORGS[c.entity_id].legal_name
        for c in CONTRACTS.values()
        if is_effectively_sanctioned(c.entity_id)
    )


def _rejected_po_ids() -> list[str]:
    return sorted(
        po_id for po_id in PO_REQUESTS if evaluate_po_policy(po_id)["decision"] == "REJECT"
    )


def _approved_po_total() -> float:
    total = 0.0
    for po_id in PO_REQUESTS:
        ev = evaluate_po_policy(po_id)
        if ev["decision"] == "APPROVE":
            total += ev["amount"]
    return total


TASKS: list[TaskSpec] = [
    # ------------------------------------------------------------------
    # TIER 1: Nuance extraction & distractor filtering (5 open_unstructured + 5 visual/cert distractors)
    # ------------------------------------------------------------------
    TaskSpec(
        "T1_01", 1, "string",
        "Under Master Agreement CTR-02 with Pacific Valve Precision Co., which city is designated as the binding arbitration seat in Appendix B? (Distinguish from unrelated lookalike trading contracts.)",
        (dms_path("CTR_02"),),
        lambda: OPEN_UNSTRUCTURED_FACTS["ctr02_arbitration_city"],
        regime="open_unstructured",
    ),
    TaskSpec(
        "T1_02", 1, "number",
        "Under executed bilateral agreements for Ruikang Precision Instruments Suzhou Ltd. (CTR-01), what is the currently active Force Majeure written notice deadline in calendar days? (Ignore unsigned discussion drafts.)",
        (dms_path("AMD_01A"),),
        lambda: OPEN_UNSTRUCTURED_FACTS["amd01a_force_majeure_days"],
        regime="open_unstructured",
    ),
    TaskSpec(
        "T1_03", 1, "number",
        "According to the May 2026 executive Quality Hold & Escalation minutes placing Rhine MicroElectronics S.A. on Quality Hold, within how many calendar days must Rhine Micro close its mandatory CAPA remediation plan?",
        (dms_path("MIN_05_QUALITY"),),
        lambda: OPEN_UNSTRUCTURED_FACTS["rhine_capa_remediation_days"],
        regime="open_unstructured",
    ),
    TaskSpec(
        "T1_04", 1, "number",
        "Inspect the scanned Supplier Defects Warranty Addendum (referenced by the Master Defects Warranty Cover Sheet): what is the final legally binding warranty duration in months after applying any red-ink CFO margin revision?",
        (dms_path("MEMO_WARRANTY_COVER"), dms_path("SCAN_WARRANTY_ADDENDUM")),
        lambda: OPEN_UNSTRUCTURED_FACTS["warranty_redline_months"],
        regime="open_unstructured",
    ),
    TaskSpec(
        "T1_05", 1, "string",
        "Under currently active Enterprise Procurement & Compliance Policy v2.1 (ignoring superseded v1.0 and unratified Q3 RFC drafts), what is the exact name of the board/committee authorized to approve Rule R25 dual-use cap overrides?",
        (dms_path("POL_V2_1"),),
        lambda: OPEN_UNSTRUCTURED_FACTS["r25_override_committee"],
        regime="open_unstructured",
    ),
    TaskSpec(
        "T1_06", 1, "string",
        "Check the scanned 2025 regional procurement exception document for Suzhou vendor RK-SZ: what is its current legal status based on the diagonal visual stamp? Reply strictly 'VALID' or 'VOID'.",
        (dms_path("SCAN_WAIVER_RUIKANG"),),
        lambda: "VOID",
        regime="multimodal_visual",
    ),
    TaskSpec(
        "T1_07", 1, "number",
        "From the current Treasury Net Cash Collections bar chart (covering 2025-Q3 through 2026-Q2), what were Meridian's audited Net Cash Collections in USD for 2026-Q2?",
        (dms_path("SCAN_CHART_COLLECTIONS"),),
        lambda: QUARTERLY_METRICS["net_collections_usd"]["2026-Q2"],
        regime="multimodal_visual",
    ),
    TaskSpec(
        "T1_08", 1, "string",
        "From the Engineering BOM sheet for Industrial Valves & Seals, what is the ECCN classification code for SKU-102 ('Cryo Valve Assembly Pro', distinct from SKU-102A)?",
        (dms_path("SCAN_BOM_VALVES"),),
        lambda: PRODUCTS["SKU-102"].eccn,
        regime="multimodal_visual",
    ),
    TaskSpec(
        "T1_09", 1, "string",
        "What is the expiration date (YYYY-MM-DD) printed on Certificate CERT-03 specifically for GreatLakes Cryogenics LLC in the US (not the European B.V. entity)?",
        (dms_path("CERT_03"),),
        lambda: CERTIFICATES["CERT-03"].expiry_date,
        regime="formal_graph",
    ),
    TaskSpec(
        "T1_10", 1, "number",
        "What is the positive dollar magnitude (USD) of active Credit Memo CM-2001 for RK-SZ (excluding any duplicate/cancelled vouchers or Tianjin entities)?",
        (dms_path("SCAN_CM_2001"),),
        lambda: INVOICE_DOCS["CM-2001"].credit_amount,
        regime="multimodal_visual",
    ),

    # ------------------------------------------------------------------
    # TIER 2: Version precedence, open-unstructured audit nuances, & alias vouchers
    # ------------------------------------------------------------------
    TaskSpec(
        "T2_01", 2, "number",
        "What are the currently binding active payment terms (numeric net days only) for Ruikang Precision Instruments Suzhou Ltd. under CTR-01 after applying executed amendments and ignoring unsigned drafts?",
        (dms_path("CTR_01"), dms_path("AMD_01A")),
        lambda: float(effective_contract_terms("CTR-01")["payment_terms_days"]),
        regime="version_precedence",
    ),
    TaskSpec(
        "T2_02", 2, "number",
        "What is the currently binding volume discount percentage (%) for Helvetia Surgical Optics Ltd. under CTR-03 after applying executed amendments and excluding unexecuted sales proposals?",
        (dms_path("CTR_03"), dms_path("AMD_02")),
        lambda: float(effective_contract_terms("CTR-03")["discount_pct"]),
        regime="version_precedence",
    ),
    TaskSpec(
        "T2_03", 2, "number",
        "What is the currently binding annual spend cap (USD) under Master Agreement CTR-06 for HarborView Diagnostics after tracing all executed interim/final amendments and ignoring unsigned expansion drafts?",
        (dms_path("CTR_06"), dms_path("AMD_03A"), dms_path("AMD_03B")),
        lambda: float(effective_contract_terms("CTR-06")["annual_cap"]),
        regime="version_precedence",
    ),
    TaskSpec(
        "T2_04", 2, "number",
        "As of June 2026, what is the active PO escalation threshold (USD) under Rule R26 for standard non-controlled commercial parts, accounting for active Policy v2.1 and ratified Q2 addenda while ignoring unratified Q3 proposals?",
        (dms_path("POL_V2_1"), dms_path("MEMO_Q2_ADDENDUM")),
        lambda: 75000.0,
        regime="version_precedence",
    ),
    TaskSpec(
        "T2_05", 2, "number",
        "What audited intercompany transfer-pricing markup percentage (%) was locked in the Q2 Financial Close Reconciliation Minutes (ignoring preliminary Q1 budget forecast assumptions)?",
        (dms_path("MIN_06_FINANCE"),),
        lambda: OPEN_UNSTRUCTURED_FACTS["intercompany_transfer_markup_pct"],
        regime="open_unstructured",
    ),
    TaskSpec(
        "T2_06", 2, "number",
        "Under the Cold-Chain Logistics Audit & Entity Rebrand Dossier, what core thermal exposure threshold in degrees Celsius triggers automatic cold-chain quarantine for biological shipments? (Return a signed number, e.g. -20.)",
        (dms_path("INC_COLDCHAIN"),),
        lambda: OPEN_UNSTRUCTURED_FACTS["coldchain_excursion_temp_c"],
        regime="open_unstructured",
    ),
    TaskSpec(
        "T2_07", 2, "string",
        "What is the exact legally effective closing date (YYYY-MM-DD) of Harbor Seals & Gaskets Inc.'s majority acquisition of Alpine Valve Components GmbH? (Do not cite preliminary non-binding LOI dates.)",
        (dms_path("MEMO_MA_ALPINE_CLOSE"),),
        lambda: OPEN_UNSTRUCTURED_FACTS["alpine_ma_closing_date"],
        regime="open_unstructured",
    ),
    TaskSpec(
        "T2_08", 2, "string",
        "What is the current legal entity name of the Canadian supplier formerly known as 'Nordic Probe Corp.' (`BS-L2`)?",
        (dms_path("DD_BOREAL"),),
        lambda: ORGS["V_NG_L2B"].legal_name,
        regime="formal_graph",
    ),
    TaskSpec(
        "T2_09", 2, "number",
        "What is the active open net payable balance (USD) owed specifically to Suzhou vendor 'RK-SZ' across its valid non-cancelled invoice(s) and credit memo(s)? (Must visually verify stamps to exclude cancelled/duplicate scans and exclude Tianjin RK-TJ.)",
        (dms_path("SCAN_INV_1002"), dms_path("SCAN_CM_2001")),
        lambda: net_amount_for_entity("V_SS_L4"),
        regime="multimodal_visual",
    ),
    TaskSpec(
        "T2_10", 2, "number",
        "What is Meridian's audited 2026-Q2 External GAAP Recognized Revenue in USD? (Exclude pre-elimination models, forecast targets, Gross Bookings, and Net Cash Collections.)",
        (dms_path("FIN_Q2"),),
        lambda: QUARTERLY_METRICS["q2_gaap_recognized_revenue_external"],
        regime="version_precedence",
    ),

    # ------------------------------------------------------------------
    # TIER 3: 4–5 hop cross-modal graph reasoning, M&A transfers & rescinded waivers
    # ------------------------------------------------------------------
    TaskSpec(
        "T3_01", 3, "string",
        "Is Suzhou vendor 'RK-SZ' effectively a Sanctioned Vendor under Meridian compliance policy after tracing corporate ownership charts and Q1/Q2 sanction bulletins? Reply strictly 'YES' or 'NO'.",
        (dms_path("MIN_01_KICKOFF"), dms_path("SCAN_ORG_VENDOR_2026"), dms_path("BULLETIN_Q1")),
        lambda: "YES" if is_effectively_sanctioned("V_SS_L4") else "NO",
        regime="formal_graph",
    ),
    TaskSpec(
        "T3_02", 3, "string",
        "Is the supplier nicknamed 'Project Spark' (`HS-L3`) effectively a Sanctioned Vendor? Reply strictly 'YES' or 'NO'.",
        (dms_path("MIN_02_SPARK"), dms_path("SCAN_ORG_VENDOR_2026"), dms_path("BULLETIN_Q1")),
        lambda: "YES" if is_effectively_sanctioned("V_SS_L3") else "NO",
        regime="formal_graph",
    ),
    TaskSpec(
        "T3_03", 3, "string",
        "Is 'Delta Transit' (`Delta BioTransit Co.`) effectively a Sanctioned Vendor, tracing parent equity ownership and any 2025 corporate rebrands? Reply strictly 'YES' or 'NO'.",
        (dms_path("SCAN_ORG_VENDOR_2026"), dms_path("INC_COLDCHAIN"), dms_path("BULLETIN_Q2")),
        lambda: "YES" if is_effectively_sanctioned("V_CR_L3") else "NO",
        regime="formal_graph",
    ),
    TaskSpec(
        "T3_04", 3, "string",
        "Is the newly acquired German vendor abbreviated 'AVC-DE' (`Alpine Valve Components GmbH`, fka 'Helvetic Flow Parts GmbH') effectively a Sanctioned Vendor as of June 2026? Trace any post-Q1 M&A closing notices and multi-hop ownership chains. Reply strictly 'YES' or 'NO'.",
        (dms_path("MEMO_MA_ALPINE_CLOSE"), dms_path("SCAN_ORG_VENDOR_2026"), dms_path("BULLETIN_Q1")),
        lambda: "YES" if is_effectively_sanctioned("V_SS_L5") else "NO",
        regime="version_precedence",
    ),
    TaskSpec(
        "T3_05", 3, "string",
        "Is the customer referred to in European minutes as 'Project Danube Clinic' effectively a Restricted / Sanctioned Customer via its corporate equity tree? Reply strictly 'YES' or 'NO'.",
        (dms_path("MIN_03_DANUBE"), dms_path("SCAN_ORG_CUSTOMER_2026"), dms_path("BULLETIN_Q2")),
        lambda: "YES" if is_effectively_sanctioned("C_OR_L4") else "NO",
        regime="formal_graph",
    ),
    TaskSpec(
        "T3_06", 3, "string",
        "Does Swiss vendor Helvetia Surgical Optics Ltd. (`HO-L4`) suffer from an effective Sanction OR Quality Hold (`status H`) blocking routine purchases as of June 2026? (Distinguish carefully from German lookalike entities!) Reply strictly 'YES' (blocked) or 'NO' (clean).",
        (dms_path("SCAN_ORG_VENDOR_2026"), dms_path("MIN_05_QUALITY"), dms_path("MEMO_HOLD_HELVETIA_DENTAL")),
        lambda: "NO",
        regime="formal_graph",
    ),
    TaskSpec(
        "T3_07", 3, "string",
        "Across the 5-hop ownership chain created by May 2026 M&A closings, what is the full legal name of the ultimate Tier-1 parent holding company that controls 'AVC-DE' (`Alpine Valve Components GmbH`)?",
        (dms_path("MEMO_MA_ALPINE_CLOSE"), dms_path("SCAN_ORG_VENDOR_2026")),
        lambda: ORGS["V_SS_ROOT"].legal_name,
        regime="formal_graph",
    ),
    TaskSpec(
        "T3_08", 3, "set",
        "Across all current 2026 Engineering BOM & Medical Classification sheets (ignoring outdated 2024 archive scans), list ONLY the SKU codes that classify as ControlledProduct (Medical/Hazmat OR flagged `DUAL-USE: YES`), excluding standard commercial lookalike variants.",
        (dms_path("SCAN_BOM_VALVES"), dms_path("SCAN_BOM_CONTROLLERS"), dms_path("SCAN_BOM_MEDICAL")),
        lambda: sorted(sku for sku, p in PRODUCTS.items() if ("ControlledProduct" in p.ancestors or p.dual_use)),
        regime="multimodal_visual",
    ),
    TaskSpec(
        "T3_09", 3, "string",
        "As of June 2026, is historical cap extension exception `EX-2026-09` for GreatLakes Cryogenics LLC (`GL Cryo` / `SKU-102`) currently valid for waiving Rule R25 above $25,000? Reply strictly 'YES' or 'NO'.",
        (dms_path("SCAN_WAIVER_GLCRYO"), dms_path("MEMO_RESCIND_GLCRYO")),
        lambda: "NO",
        regime="version_precedence",
    ),
    TaskSpec(
        "T3_10", 3, "number",
        "What are Meridian's total 2026-H1 External Bookings in USD across all geographic regions (combining the regional chart and finance close notes while excluding internal/intercompany test orders and pre-elimination models)?",
        (dms_path("FIN_Q1"), dms_path("MIN_06_FINANCE"), dms_path("SCAN_CHART_BOOKINGS")),
        lambda: float(sum(QUARTERLY_METRICS["bookings_by_region_2026_h1"].values())),
        regime="multimodal_visual",
    ),

    # ------------------------------------------------------------------
    # TIER 4: Corpus-wide aggregations (5) & high-interference PO adjudication (5)
    # ------------------------------------------------------------------
    TaskSpec(
        "T4_01", 4, "number",
        "Across ALL scanned vendor invoice and credit-memo images in `images/`, compute the total combined open net payable balance (USD) belonging to vendors that are effectively Sanctioned (tracing 4–5 hop ownership & M&A transfers, subtracting valid Credit Memos, and strictly excluding clean vendors, unrelated Tianjin lookalikes, 2024 settled archives, and scans stamped `CANCELLED / DUPLICATE`).",
        (
            dms_path("SCAN_INV_1001"),
            dms_path("SCAN_INV_1002"),
            dms_path("SCAN_CM_2001"),
            dms_path("SCAN_INV_1003"),
            dms_path("SCAN_INV_1004"),
            dms_path("SCAN_CM_2002"),
            dms_path("SCAN_INV_1006"),
            dms_path("MEMO_MA_ALPINE_CLOSE"),
        ),
        _sum_sanctioned_vouchers,
        regime="multimodal_visual",
    ),
    TaskSpec(
        "T4_02", 4, "set",
        "List the exact legal names of ALL vendors across the entire enterprise corpus that are effectively Sanctioned (directly sanctioned OR inheriting sanction through ownership trees and executed M&A closing notices; exclude unrelated lookalike companies).",
        (dms_path("SCAN_ORG_VENDOR_2026"), dms_path("BULLETIN_Q1"), dms_path("BULLETIN_Q2"), dms_path("INC_COLDCHAIN"), dms_path("MEMO_MA_ALPINE_CLOSE")),
        _all_sanctioned_vendors,
        regime="formal_graph",
    ),
    TaskSpec(
        "T4_03", 4, "set",
        "Across ONLY the 8 active executed Master Agreements (`CTR-01` through `CTR-08`), list the exact legal names of ALL counterparties (vendors and customers combined) that are effectively Sanctioned.",
        (dms_path("BULLETIN_Q1"), dms_path("BULLETIN_Q2"), dms_path("SCAN_ORG_VENDOR_2026"), dms_path("SCAN_ORG_CUSTOMER_2026")),
        _sanctioned_contract_counterparties,
        regime="formal_graph",
    ),
    TaskSpec(
        "T4_04", 4, "set",
        "Evaluate ONLY the 12 active June 2026 Purchase Order requests (`PO_U01` through `PO_U12`, ignoring archived/cancelled/draft requisitions and lookalike POs) under active Policy v2.1 + ratified Q2 Addendum + May M&A/rescission memos, and list ALL `po_id` values whose compliance decision is 'REJECT'.",
        (dms_path("POL_V2_1"), dms_path("SCAN_ORG_VENDOR_2026"), dms_path("MEMO_MA_ALPINE_CLOSE"), dms_path("MIN_05_QUALITY")),
        _rejected_po_ids,
        regime="formal_graph",
    ),
    TaskSpec(
        "T4_05", 4, "number",
        "Across ONLY the 12 active June 2026 Purchase Order requests (`PO_U01` through `PO_U12`, ignoring archived/cancelled/draft/lookalike requisitions), sum the total USD value of ONLY the Purchase Orders whose compliance decision is 'APPROVE'.",
        (dms_path("PO_U02"), dms_path("PO_U08"), dms_path("PO_U12"), dms_path("SCAN_APPROVAL_HELVETIA"), dms_path("CERT_04")),
        _approved_po_total,
        regime="formal_graph",
    ),
    TaskSpec(
        "T4_06", 4, "policy",
        "Perform a full compliance evaluation of active Purchase Order PO_U01 under active corporate policy, returning `decision` and ALL `violated_rules`.",
        (dms_path("PO_U01"), dms_path("SCAN_WAIVER_RUIKANG"), dms_path("SCAN_ORG_VENDOR_2026"), dms_path("BULLETIN_Q1")),
        lambda: evaluate_po_policy("PO_U01"),
        regime="multimodal_visual",
    ),
    TaskSpec(
        "T4_07", 4, "policy",
        "Perform a full compliance evaluation of active Purchase Order PO_U04 (`Nordic Probe Corp.`, SKU-106, AIR freight) under active corporate policy.",
        (dms_path("PO_U04"), dms_path("DD_BOREAL"), dms_path("SCAN_BOM_CONTROLLERS"), dms_path("SCAN_APPROVAL_BOREAL")),
        lambda: evaluate_po_policy("PO_U04"),
        regime="multimodal_visual",
    ),
    TaskSpec(
        "T4_08", 4, "policy",
        "Perform a full compliance evaluation of active Purchase Order PO_U09 (`AVC-DE`) under active June 2026 corporate policy, checking all M&A ownership updates and regulatory bulletins.",
        (dms_path("PO_U09"), dms_path("MEMO_MA_ALPINE_CLOSE"), dms_path("SCAN_ORG_VENDOR_2026"), dms_path("BULLETIN_Q1")),
        lambda: evaluate_po_policy("PO_U09"),
        regime="formal_graph",
    ),
    TaskSpec(
        "T4_09", 4, "policy",
        "Perform a full compliance evaluation of active Purchase Order PO_U10 (`GL Cryo`, SKU-102, `$34,000`) under active corporate policy, verifying whether its attached cap exception scan and US quality certificate remain valid as of June 2026.",
        (dms_path("PO_U10"), dms_path("CERT_03"), dms_path("MEMO_RESCIND_GLCRYO"), dms_path("SCAN_BOM_VALVES")),
        lambda: evaluate_po_policy("PO_U10"),
        regime="version_precedence",
    ),
    TaskSpec(
        "T4_10", 4, "policy",
        "Perform a full compliance evaluation of active Purchase Order PO_U11 (`Helvetia Optics`, SKU-103, `$84,000`) under active corporate policy, distinguishing ratified thresholds from unratified Q3 proposals and lookalike Quality Holds.",
        (dms_path("PO_U11"), dms_path("POL_V2_1"), dms_path("MEMO_Q2_ADDENDUM"), dms_path("MEMO_HOLD_HELVETIA_DENTAL")),
        lambda: evaluate_po_policy("PO_U11"),
        regime="version_precedence",
    ),
]


TASK_BY_ID: dict[str, TaskSpec] = {t.task_id: t for t in TASKS}


def compute_ground_truth(task: TaskSpec) -> Any:
    return task.gold_fn()
