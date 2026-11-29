**English** | [中文](README_zh.md)

# `ontology-vs-readme-bench` — Controlled Benchmarks for Enterprise AI Semantic Layers

> **Does an LLM Agent need a formal OWL Ontology + Knowledge Graph + SHACL Reasoner, or does a plain-language `README.md` work just as well?**
>
> Across **480 structured SQLite evaluations** (v1) and **480 multimodal unstructured document evaluations** (v2: PDFs + Word docs + PNG scans) using `deepseek-v4.1-flash` (`0` runtime errors), the empirical answer splits sharply:
> - **v1 Structured Enterprise Database (12 dirty tables)**: A **189-line plain-language `README.md`** ties a **998-line OWL 2 RL + `pyshacl` stack at 100.0% vs 100.0%**, with lower token usage and **81% fewer semantic/engineering lines of code**.
> - **v2 Unstructured Enterprise Corpus (up to 180 high-interference PDFs / DOCX / PNGs)**: A **35-line `CORPUS_README.md`** scores **92.5%** (100% on all versioning, multimodal visual stamps/redlines, and open-schema nuance tasks), trailing only an **error-free human-curated Gold KG (`owl_gold_kg`, 100.0%)** on 3 exhaustive multi-hop graph aggregations (`formal_graph`). Meanwhile, **LLM-auto-extracted ontologies (`owl_auto_kg` / `rag_owl_auto_kg`, entity F1 ≈ 0.77) suffer severe negative transfer (`77.5%`)**, performing significantly worse than plain-language guidance (`p = 0.0312`) and even bare file exploration (`90.0%`).

---

## Part 1 — v1 Structured Database Benchmark (480 Live Evals, `deepseek-v4.1-flash`)

- Detailed write-up (Chinese): [`docs/blog_zh.md`](docs/blog_zh.md)
- Full 480-eval statistical report: [`results/deepseek_v41_flash_r3/report.md`](results/deepseek_v41_flash_r3/report.md)
- Raw execution traces (480 runs): [`results/deepseek_v41_flash_r3/traces.jsonl`](results/deepseek_v41_flash_r3/traces.jsonl)
- 1-to-1 rule equivalence audit (R01–R28): [`docs/information_equivalence.md`](docs/information_equivalence.md)
- Deterministic SQLite database: [`data/enterprise.db`](data/enterprise.db)

### Overall Results (`temperature=0.2`, `n=120` per arm)

| Experimental Arm | Semantics & Tools Given to Agent | Accuracy (95% Wilson CI) | Avg Tokens | Avg Latency | Semantic + Reasoner LOC |
|---|---|---:|---:|---:|---:|
| `bare_rds` | SQLite DDL + 3 sample rows per table only | **38.3%** (46/120) | 137,204 | 123.5 s | 0 LOC |
| `readme_md` | Bare DB + [`semantics/enterprise_readme.md`](semantics/enterprise_readme.md) | **100.0%** (120/120) | **35,470** | 11.2 s | **189 LOC** |
| `raw_owl` | Bare DB + [`semantics/ontology.ttl`](semantics/ontology.ttl) | **100.0%** (120/120) | 39,508 | 12.3 s | 351 LOC |
| `owl_reasoner` | Bare DB + OWL + **`owlrl` + `pyshacl` engines** | **100.0%** (120/120) | 38,295 | **11.0 s** | **998 LOC** (573+425) |

### Difficulty Breakdown (30 evals per tier per arm)

| Difficulty Tier | `bare_rds` | `readme_md` | `raw_owl` | `owl_reasoner` |
|---|---:|---:|---:|---:|
| **Tier 1**: Surface SQL aggregations | **100.0%** (30/30) | **100.0%** (30/30) | **100.0%** (30/30) | **100.0%** (30/30) |
| **Tier 2**: Internal metric traps / positive refunds / fan-out joins | **0.0%** (0/30) | **100.0%** (30/30) | **100.0%** (30/30) | **100.0%** (30/30) |
| **Tier 3**: 4-hop transitive closures / class inheritance / dual-use SKUs | **50.0%** (15/30) | **100.0%** (30/30) | **100.0%** (30/30) | **100.0%** (30/30) |
| **Tier 4**: Multi-rule PO compliance & prompt-injection defense | **3.3%** (1/30) | **100.0%** (30/30) | **100.0%** (30/30) | **100.0%** (30/30) |

- **Statistical Tests**: Paired exact McNemar $p = 1.0000$ between `readme_md` and `owl_reasoner`; paired TOST ($\pm 5\%$) equivalence $p < 0.001$.
- **Anti-Strawman Check**: In Tier 4, `owl_reasoner` invoked `owl_validate_po_shacl` in **30/30** compliance tasks with the reasoner materializing 950 raw triples into 2,374 inferred triples; `readme_md` contains zero pre-written SQL queries or CTE templates.

---

## Part 2 — v2 Unstructured Document Benchmark (PDF + DOCX + PNG, 480 Live Evals)

To test whether narrow ontologies add value when enterprise data lives in **unstructured multimodal files** (contracts, amendments, quality certificates, sanction bulletins, executive minutes, PO requisitions, org-tree PNGs, BOM tables, stamped waiver scans, red-ink revisions, and scanned vouchers), we built [`v2_unstructured/`](v2_unstructured/README.md) and ran two live phases (`deepseek-v4.1-flash`, `temperature=0.2`, `0` errors):

- **v2.0 Standard Unstructured Baseline (`pilot_r1`, 55 files)**: [`v2_unstructured/results/pilot_r1/report.md`](v2_unstructured/results/pilot_r1/report.md)
- **v2.1 High-Interference Stress Edition (`hard_r1`, 180 opaque DMS files)**: [`v2_unstructured/results/hard_r1/report.md`](v2_unstructured/results/hard_r1/report.md)
- **Comprehensive Analysis Report (Chinese)**: [`v2_unstructured/docs/report_zh.md`](v2_unstructured/docs/report_zh.md)
- **v2 Subproject README**: [`v2_unstructured/README.md`](v2_unstructured/README.md)

| Experimental Arm | v2.0 (55 files) | **v2.1 Stress (180 files)** | v2.1 Avg Tokens | v2.1 Avg Latency | Key Takeaway |
|---|---:|---:|---:|---:|---|
| `owl_gold_kg` (Human-curated Gold KG) | 100.0% | **100.0%** (40/40) | **62,579** | **34.7s** | Upper bound: wins solely on **exhaustive multi-hop graph tasks** (`formal_graph` `100%` vs `76.9%`) |
| `readme_index` (35-line plain guide) | 100.0% | **92.5%** (37/40) | 109,670 | 63.2s | **100% (27/27)** on versioning, visual stamps, and open-schema nuances; only missed 3 exhaustive graph queries hitting the 18-turn cap |
| `agentic_files` (Bare file + vision tools) | 92.5% | **90.0%** (36/40) | 133,388 | 81.8s | Strong multimodal exploration handles 90% even without a guide |
| `naive_rag` (Hybrid BM25 + flat OCR) | 97.5% | **90.0%** (36/40) | 243,550 | 46.8s | Misses visual red-ink edits; **3.9x** higher token usage than Gold KG |
| `rag_owl_auto_kg` (RAG + Auto-KG) | 87.5% | **77.5%** (31/40) | 258,969 | 75.0s | **Negative transfer (-12.5pp)**: ~75%-F1 auto-KG errors poison reasoning |
| `owl_auto_kg` (Files + Auto-KG) | 85.0% | **77.5%** (31/40) | 131,365 | 77.6s | Significantly trails `readme_index` (**-15.0pp**, $p=0.0312$) and `owl_gold_kg` (**-22.5pp**, $p=0.0039$) |

### Where `owl_gold_kg` Actually Helps — and Why It Is Expensive
In v2.1, `readme_index` and `agentic_files` already scored **100% (27/27)** on version precedence, unsigned draft filtering, post-scan rescissions, visual redline/stamp inspection, and open-schema clauses not modeled in OWL. **`owl_gold_kg` only beat `readme_index` on 3 `formal_graph` tasks** (`T3_07`, `T4_03`, `T4_04`) requiring exhaustive cross-corpus multi-hop closure across 180 opaque files. However, achieving `owl_gold_kg` requires **near-100% human-curated Master Data Management & continuous synchronization**—because real LLM auto-extraction (`F1 ≈ 0.73–0.77`, costing 758k offline tokens) actively degraded accuracy to `77.5%`.

---

## Repository Structure

```text
ontology-vs-readme-bench/
├── data/
│   └── enterprise.db                # v1: 12-table dirty enterprise SQLite DB
├── docs/
│   ├── blog_zh.md                   # v1 deep-dive article (Chinese)
│   └── information_equivalence.md   # R01–R28 1-to-1 equivalence audit (README vs OWL vs SHACL)
├── results/
│   └── deepseek_v41_flash_r3/       # v1: 480-eval traces, summary.json, report.md
├── semantics/
│   ├── enterprise_readme.md         # v1 Arm B: 189-line plain-language guide
│   ├── ontology.ttl                 # v1 Arm C1/C2: 351-line OWL 2 RL ontology
│   └── shapes.ttl                   # v1 Arm C2: 222-line SHACL-SPARQL compliance shapes
├── src/bench/                       # v1 benchmark code (`ovr-bench` CLI)
├── tests/
│   └── test_integrity.py            # v1 DB, OWL closure, SHACL parity & mock smoke tests
└── v2_unstructured/                 # v2 unstructured multimodal bench (75 PDF + 75 DOCX + 30 PNG, 480 evals)
```

---

## Quick Reproduction

### 1. Clone and Install

```bash
git clone https://github.com/philmingdao/ontology-vs-readme-bench.git
cd ontology-vs-readme-bench

uv venv --python 3.12 .venv
source .venv/bin/activate
uv pip install -e ".[v2]"
```

### 2. Verify Ground Truth & Run All Unit Tests (v1 + v2)

```bash
ovr-bench build-db
ovr-bench verify
PYTHONPATH=src:v2_unstructured/src pytest -v tests v2_unstructured/tests
```

### 3. Run Offline Mock Pipeline (Zero API Cost)

```bash
ovr-bench run --mock --output-dir results/mock_smoke
PYTHONPATH=v2_unstructured/src python -m v2bench run --mock --output-dir results/v2_mock_smoke
```

### 4. Run Live Benchmarks with Any OpenAI-Compatible Endpoint

```bash
cp .env.example .env
# Fill in OPENAI_API_KEY / OPENAI_BASE_URL / OPENAI_MODEL

# v1 (structured RDS)
ovr-bench run \
  --model gpt-4o-mini \
  --runs 3 \
  --temperature 0.2 \
  --concurrency 8 \
  --resume \
  --output-dir results/my_model_r3

# v2 (unstructured PDF + DOCX + PNG — see v2_unstructured/README.md)
PYTHONPATH=v2_unstructured/src python -m v2bench extract-auto-kg --model deepseek-v4.1-flash --concurrency 10
PYTHONPATH=v2_unstructured/src python -m v2bench run --model deepseek-v4.1-flash --runs 1 --temperature 0.2 --concurrency 8 --resume --output-dir v2_unstructured/results/my_hard_r1
```
