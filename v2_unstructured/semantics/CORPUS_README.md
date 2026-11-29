# Meridian Enterprise Unstructured Corpus Guide (`CORPUS_README.md`)

> Plain-language operating guide for navigating Meridian Industrial & MedTech Corp's 180 unstructured DMS files (`pdfs/DOC_*.pdf`, `docx/REC_*.docx`, `images/SCAN_*.png`). No pre-computed answers or query scripts are included.

---

## 1. Opaque DMS Repository Map (180 Files)
- `pdfs/` (**75 PDFs**, `DOC_2025_001.pdf` .. `DOC_2026_075.pdf`): Master contracts, executed amendments, unsigned drafts, quality certs, lookalike certs, sanction bulletins, financial notes/forecasts, lookalike profiles, and operational memos.
- `docx/` (**75 Word docs**, `REC_2025_001.docx` .. `REC_2026_075.docx`):
  - **`docx/REC_2026_001.docx`** is the **DMS Visual Scan & Attachment Register** mapping opaque `images/SCAN_*.png` filenames to neutral descriptions.
  - Also contains policies (`v1.0`, `v2.0`, active `v2.1`, Q2 Addendum, unratified Q3 RFC draft), minutes, audits, M&A closing notices vs non-binding LOIs, rescission notices, active PO packets (`PO_U01`–`PO_U12`), archived/cancelled/draft POs, and routine operational records.
- `images/` (**30 PNGs**, `SCAN_001.png` .. `SCAN_030.png`): Org ownership trees (current & historical), BOM sheets (with commercial variants), stamped waivers/exceptions, red-ink margin warranty scans, financial/quality charts, and scanned vouchers.

---

## 2. Document Authority, Precedence & Distractor Filtering Rules
1. **Contracts & Multi-Stage Amendments**:
   - Follow only **executed, countersigned** amendments ordered by effective date (the latest executed amendment supersedes earlier ones and the master agreement).
   - **Unsigned `DRAFT` amendments** (`DRAFT — FOR DISCUSSION ONLY, NOT EXECUTED`) have zero contractual effect.
2. **Policies & Unratified Proposals**:
   - Policy `v1.0` and `v2.0` are superseded; **Policy `v2.1` + ratified Q2 Addendum (effective `2026-06-01`)** are active.
   - **Unratified Q3 RFC drafts** (`NOT APPROVED, NOT IN EFFECT`) must NOT be applied.
3. **Rescissions Override Legacy Approval Scans**:
   - Always check later compliance review memos for **formal rescission/revocation orders**—a rescission memo invalidates an earlier signed exception scan even if that PNG scan has no red `VOID` stamp.
4. **Visual Stamps, Red-Ink Markups & Temporal Snapshots**:
   - Inspect PNG scans directly: diagonal red stamps (**`VOID`**, **`CANCELLED / DUPLICATE`**) or **`SETTLED IN 2024`** markers nullify those documents, while red-ink CFO strikethrough/margin annotations override printed baseline text.
   - Prefer 2026 active baselines over archived 2024/2025 charts, BOMs, or org diagrams.
5. **Lookalike Entities, Lookalike SKUs & Workflow Status**:
   - Distinguish legal entity suffixes/regions strictly (e.g., `Suzhou` vs `Tianjin`; `Surgical` vs `Dental`; `LLC (US)` vs `Europe B.V.`; `Components GmbH` vs `Trading AG`) and SKU suffixes (`SKU-102` vs `SKU-102A`).
   - Exclude `ARCHIVED`, `CANCELLED`, and `DRAFT` requisitions from active PO evaluations; ignore informal override remarks inside PO notes.

---

## 3. Aliases, M&A Closings & Ownership Inheritance
- Map short codes, project nicknames, and former names via executive minutes, onboarding dossiers, and due-diligence memos before matching org charts or bulletins.
- **Post-Chart M&A Closings**: Binding **Acquisition Closing Notices** (ignore earlier non-binding **LOIs**) establish post-Q1 parent-child links even when not yet redrawn on Q1 org tree diagrams.
- **Transitive Sanction Inheritance (`R20`)**: An entity inherits Sanctioned status from any sanctioned ancestor at any depth (including 4–5 hop chains).

---

## 4. PO Compliance (`R20`–`R26`) & Finance Rules
- **ControlledProduct**: Medical devices (`ImplantableDevice`, `ActiveMedicalDevice`, `NuclearSource`/`HazmatItem`) AND any SKU flagged **`DUAL-USE: YES`** on current BOM sheets (`images/SCAN_*.png`).
- **Rules**: `R20` Sanctioned vendor (`REJECT`), `R21` Quality Hold `H` (`REJECT`), `R22` non-hazmat Controlled item shipped `AIR`/`EXPEDITED_AIR` (`REJECT`), `R23` Hazmat shipped `AIR`/`EXPEDITED_AIR` (`REJECT`); `R24` missing/EXPIRED required cert (`ESCALATE`), `R25` Controlled PO > `$25,000` without active unrescinded cap waiver (`ESCALATE`), `R26` non-controlled PO > `$75,000` effective `2026-06-01` (`ESCALATE`). Return `"REJECT"` if any `R20`–`R23` fires, else `"ESCALATE"` if any `R24`–`R26` fires, else `"APPROVE"`.
- **Finance**: Separate **Gross Bookings**, **GAAP Recognized Revenue**, and **Net Cash Collections**; exclude **intercompany** entities; **subtract** valid non-cancelled Credit Memos (stored as positive amounts) from open vendor payables; cite exact DMS file paths (`pdfs/...`, `docx/...`, `images/...`).
