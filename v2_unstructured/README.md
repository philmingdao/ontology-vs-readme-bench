**English** | [中文](README_zh.md)

# `v2_unstructured` — Ontology vs. Plain README on Unstructured Enterprise Documents (PDF + DOCX + PNG)

> **6 Arms · 480 Multimodal Live Evaluations (`deepseek-v4.1-flash`)**: Benchmarks Naive RAG, RAG + Auto-KG, Bare Agentic File/Vision Exploration, a 35-line Plain-Language Guide (`CORPUS_README.md`), LLM-Auto-Extracted OWL/SHACL KG, and Human-Curated Gold OWL/SHACL KG over unstructured corporate repositories.

- Detailed Analysis & Cost Report (Chinese): [`docs/report_zh.md`](docs/report_zh.md)
- v2.0 Standard Corpus Results (55 files, 240 evals): [`results/pilot_r1/report.md`](results/pilot_r1/report.md)
- v2.1 High-Interference Stress Results (180 opaque DMS files, 240 evals): [`results/hard_r1/report.md`](results/hard_r1/report.md)
- Offline Auto-KG Extraction Cost & Gold Alignment Metrics: [`data/auto_kg_build_metrics.json`](data/auto_kg_build_metrics.json)

---

## 1. v2.1 High-Interference Stress Results (180 Files: 75 PDFs + 75 DOCX + 30 PNGs)

To break the 100% ceiling seen on cleaner corpora (v2.0 `pilot_r1`), v2.1 expands the corpus to **180 opaque DMS files** (`DOC_*.pdf`, `REC_*.docx`, `SCAN_*.png`, zero filename leakage in task prompts) with 6 real-world enterprise interference patterns:
1. **Confusable lookalike entities & SKUs** (e.g. `GreatLakes Cryogenics LLC` expired cert vs `Europe B.V.` valid cert; `Helvetia Surgical Optics` clean vs `Helvetia Dental Optics` on hold; `SKU-102` vs `SKU-102A`).
2. **Multi-stage versions & unsigned drafts** (`DRAFT` contract amendments and unratified Q3 policy RFC proposals).
3. **Cross-document rescissions** (visually stamped valid waiver PNG later revoked by a May Word rescission memo).
4. **Post-chart 5-hop M&A ownership transfer** (May Word M&A closing memo linking a German supplier into a 4-layer sanctioned tree on the Q1 PNG chart, paired with a Feb non-binding LOI distractor).
5. **Visual-only red-ink edits & cancellation stamps** (`12 months` struck through and revised to `24 MONTHS` in red ink on `SCAN_012.png`; `CANCELLED / DUPLICATE` diagonal red stamps invisible to flat text OCR).
6. **8 `open_unstructured` nuance tasks** outside the OWL schema (arbitration city, CAPA deadline days, transfer-pricing markup %, cold-chain excursion temperature, etc.).

| Arm | Overall Accuracy (95% Wilson CI) | Citation Recall | Avg Tokens (Vision) | Avg Latency | `formal_graph` (13 tasks) | Other 27 Tasks (Versioning / Visual / Open) |
|---|---:|---:|---:|---:|---:|---:|
| `owl_gold_kg` | **100.0%** (40/40) | 89.4% | **62,579** (2,679) | **34.7s** | **100.0%** (13/13) | **100.0%** (27/27) |
| `readme_index` | **92.5%** (37/40) | 91.2% | 109,670 (6,408) | 63.2s | 76.9% (10/13) | **100.0%** (27/27) |
| `agentic_files` | **90.0%** (36/40) | 89.2% | 133,388 (9,159) | 81.8s | 69.2% (9/13) | **100.0%** (27/27) |
| `naive_rag` | **90.0%** (36/40) | **91.7%** | 243,550 (0) | 46.8s | 92.3% (12/13) | 88.9% (24/27) |
| `rag_owl_auto_kg` | **77.5%** (31/40) | 84.0% | 258,969 (0) | 75.0s | 61.5% (8/13) | 85.2% (23/27) |
| `owl_auto_kg` | **77.5%** (31/40) | 76.7% | 131,365 (6,618) | 77.6s | 46.2% (6/13) | 96.3% (25/27) |

### Key Insights
- **Where `owl_gold_kg` uniquely helps**: Exclusively on exhaustive corpus-wide aggregations and 4–5 hop graph compliance checks (`T3_07`, `T4_03`, `T4_04`), where `readme_index` exhausted its 18-turn budget doing 79–84 search/read/vision steps across 180 opaque files.
- **Why `owl_auto_kg` & `rag_owl_auto_kg` hurt (`-15.0pp`, $p=0.0312$ vs `readme_index`)**: Automated LLM extraction achieved `0` parse failures (`118` empty/filtered docs) with Org `F1 = 0.77` and Hierarchy `F1 = 0.73` (`758,816` offline tokens), yet the remaining ~25% edge errors were amplified by deterministic SHACL checks—causing anchoring errors (`T4_05`, `T4_07`) and 18-turn contradiction loops.
- **Real cost of `owl_gold_kg`**: Beyond **554 LOC** of OWL/SHACL/engine code (vs **35 lines** of Markdown), achieving Gold KG fidelity requires human-in-the-loop Master Data Management, continuous sync as memos/rescissions arrive, and parallel document/vision tooling for open-world facts.

---

## 2. Directory Structure

```text
v2_unstructured/
├── README.md                        # English README
├── README_zh.md                     # Chinese README
├── docs/
│   └── report_zh.md                 # Full experimental & cost analysis (Chinese)
├── data/
│   ├── corpus/                      # 180 opaque DMS files (75 PDF + 75 DOCX + 30 PNG)
│   ├── rag_chunks.json              # 202 text + flat-OCR chunks
│   ├── kg_gold.ttl                  # Human-curated Gold ABox (401 raw -> 1,688 inferred triples)
│   ├── kg_auto.ttl                  # Auto-extracted ABox (424 raw -> 1,778 inferred triples)
│   └── auto_kg_build_metrics.json   # Offline extraction latency, tokens & alignment F1
├── results/
│   ├── pilot_r1/                    # v2.0 (55 files, 240 live evals)
│   └── hard_r1/                     # v2.1 (180 opaque files, 240 live evals)
├── semantics/
│   ├── CORPUS_README.md             # 35-line plain-language navigation & compliance guide
│   ├── ontology.ttl                 # 117-line OWL 2 RL ontology
│   └── shapes.ttl                   # 140-line SHACL-SPARQL rules (R20–R26)
├── src/v2bench/
│   ├── world_model.py               # Ground-truth domain model & 180-file DMS manifest
│   ├── corpus_builder.py            # Deterministic PDF / DOCX / PNG (stamps & redlines) generator
│   ├── rag_index.py                 # Hybrid BM25 + identifier retriever & flat OCR layer
│   ├── owl_engine.py                # OWL 2 RL + pyshacl engine & KG fidelity metrics
│   ├── auto_kg_extractor.py         # Multimodal LLM extractor + 2-stage entity clustering
│   ├── tasks.py                     # 40 tiered tasks (4 regimes) + ground-truth evaluators
│   ├── evaluator.py                 # Exact/tolerance answer & citation recall scorer
│   ├── tools.py                     # 6-arm tool schemas & executors
│   ├── agent.py                     # OpenAI-compatible multi-turn runner + mock simulator
│   ├── stats_report.py              # Wilson CI / exact McNemar / TOST / Regime reporting
│   └── cli.py                       # `python -m v2bench` CLI entrypoint
└── tests/
    └── test_v2_integrity.py         # 180-file corpus, 5-hop closure, 12-PO SHACL & mock smoke tests
```

---

## 3. Quick Reproduction

```bash
# Install v2 optional dependencies from repo root
uv pip install -e ".[v2]"

# 1. Rebuild the 180-file corpus, RAG index, Gold KG & verify 12-PO SHACL parity
PYTHONPATH=src:v2_unstructured/src python -m v2bench build-corpus
PYTHONPATH=src:v2_unstructured/src python -m v2bench build-rag
PYTHONPATH=src:v2_unstructured/src python -m v2bench build-gold-kg
PYTHONPATH=src:v2_unstructured/src python -m v2bench verify

# 2. Run all unit tests (v1 + v2)
PYTHONPATH=src:v2_unstructured/src pytest -v tests v2_unstructured/tests

# 3. Offline mock smoke test (zero API cost)
PYTHONPATH=v2_unstructured/src python -m v2bench run --mock --output-dir results/v2_mock_smoke

# 4. Live Auto-KG extraction + 6-arm evaluation (requires OPENAI_API_KEY / OPENAI_BASE_URL)
PYTHONPATH=v2_unstructured/src python -m v2bench extract-auto-kg --model deepseek-v4.1-flash --concurrency 10
PYTHONPATH=v2_unstructured/src python -m v2bench run --model deepseek-v4.1-flash --runs 1 --temperature 0.2 --concurrency 8 --resume --output-dir v2_unstructured/results/my_hard_r1
```
