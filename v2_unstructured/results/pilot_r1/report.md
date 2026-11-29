# v2 Non-Structured Corpus Benchmark Report (PDF + DOCX + PNG)

- Total evaluations: **240**

## 1. Overall 6-Arm Accuracy, Citations, Tokens & Latency

| Arm | Pass | Accuracy (95% Wilson CI) | Citation Recall | Avg Tokens (Vision) | Avg Latency | Errors |
|---|---:|---:|---:|---:|---:|---:|
| `naive_rag` | 39/40 | **97.5%** (87.1-99.6%) | 99.2% | 126,138 (0) | 37.0s | 0 |
| `rag_owl_auto_kg` | 35/40 | **87.5%** (73.9-94.5%) | 96.0% | 159,698 (0) | 148.1s | 0 |
| `agentic_files` | 37/40 | **92.5%** (80.1-97.4%) | 99.4% | 46,201 (6,126) | 56.6s | 0 |
| `readme_index` | 40/40 | **100.0%** (91.2-100.0%) | 99.2% | 37,421 (5,040) | 39.4s | 0 |
| `owl_auto_kg` | 34/40 | **85.0%** (70.9-92.9%) | 90.0% | 96,355 (7,238) | 95.2s | 0 |
| `owl_gold_kg` | 40/40 | **100.0%** (91.2-100.0%) | 94.2% | 34,625 (4,063) | 36.5s | 0 |

## 2. Accuracy by Difficulty Tier

| Tier | `naive_rag` | `rag_owl_auto_kg` | `agentic_files` | `readme_index` | `owl_auto_kg` | `owl_gold_kg` |
|---|---:|---:|---:|---:|---:|---:|
| Tier 1 | 100.0% (10/10) | 100.0% (10/10) | 100.0% (10/10) | 100.0% (10/10) | 100.0% (10/10) | 100.0% (10/10) |
| Tier 2 | 100.0% (10/10) | 100.0% (10/10) | 90.0% (9/10) | 100.0% (10/10) | 100.0% (10/10) | 100.0% (10/10) |
| Tier 3 | 100.0% (10/10) | 90.0% (9/10) | 100.0% (10/10) | 100.0% (10/10) | 100.0% (10/10) | 100.0% (10/10) |
| Tier 4 | 90.0% (9/10) | 60.0% (6/10) | 80.0% (8/10) | 100.0% (10/10) | 40.0% (4/10) | 100.0% (10/10) |

## 3. Paired Significance & Equivalence Tests

- **naive_rag_vs_rag_owl_auto_kg**: delta=-10.0pp, a_only=4, b_only=0, McNemar p=0.1250, TOST(±5%) p=0.8510
- **agentic_files_vs_readme_index**: delta=+7.5pp, a_only=0, b_only=3, McNemar p=0.2500, TOST(±5%) p=0.7233
- **readme_index_vs_owl_auto_kg**: delta=-15.0pp, a_only=6, b_only=0, McNemar p=0.0312, TOST(±5%) p=0.9598
- **readme_index_vs_owl_gold_kg**: delta=+0.0pp, a_only=0, b_only=0, McNemar p=1.0000, TOST(±5%) p=0.0000
- **owl_auto_kg_vs_owl_gold_kg**: delta=+15.0pp, a_only=0, b_only=6, McNemar p=0.0312, TOST(±5%) p=0.9598

## 4. Offline Auto-KG Extraction Cost & Fidelity (`kg_auto.ttl` vs `kg_gold.ttl`)

- Files processed: 55, parse failures: 0
- Offline build cost: **326,200 tokens** in **229.82s**
- `organizations`: gold=23, extracted=22, tp=16, precision=0.73, recall=0.70, F1=0.71
- `parent_hierarchy_edges`: gold=15, extracted=14, tp=10, precision=0.71, recall=0.67, F1=0.69
- `po_requests`: gold=8, extracted=8, tp=8, precision=1.00, recall=1.00, F1=1.00
- `certificates`: gold=4, extracted=4, tp=4, precision=1.00, recall=1.00, F1=1.00

## 5. Semantic & Engineering LOC

- `CORPUS_README_md`: 43 lines
- `ontology_ttl`: 117 lines
- `shapes_ttl`: 140 lines
- `owl_engine_py`: 297 lines
- `auto_kg_extractor_py`: 354 lines
