# v2 Non-Structured Corpus Benchmark Report (PDF + DOCX + PNG)

- Total evaluations: **240**

## 1. Overall 6-Arm Accuracy, Citations, Tokens & Latency

| Arm | Pass | Accuracy (95% Wilson CI) | Citation Recall | Avg Tokens (Vision) | Avg Latency | Errors |
|---|---:|---:|---:|---:|---:|---:|
| `naive_rag` | 36/40 | **90.0%** (77.0-96.0%) | 91.7% | 243,550 (0) | 46.8s | 0 |
| `rag_owl_auto_kg` | 31/40 | **77.5%** (62.5-87.7%) | 84.0% | 258,969 (0) | 75.0s | 0 |
| `agentic_files` | 36/40 | **90.0%** (77.0-96.0%) | 89.2% | 133,388 (9,159) | 81.8s | 0 |
| `readme_index` | 37/40 | **92.5%** (80.1-97.4%) | 91.2% | 109,670 (6,408) | 63.2s | 0 |
| `owl_auto_kg` | 31/40 | **77.5%** (62.5-87.7%) | 76.7% | 131,365 (6,618) | 77.6s | 0 |
| `owl_gold_kg` | 40/40 | **100.0%** (91.2-100.0%) | 89.4% | 62,579 (2,679) | 34.7s | 0 |

## 2. Accuracy by Difficulty Tier

| Tier | `naive_rag` | `rag_owl_auto_kg` | `agentic_files` | `readme_index` | `owl_auto_kg` | `owl_gold_kg` |
|---|---:|---:|---:|---:|---:|---:|
| Tier 1 | 90.0% (9/10) | 90.0% (9/10) | 100.0% (10/10) | 100.0% (10/10) | 100.0% (10/10) | 100.0% (10/10) |
| Tier 2 | 100.0% (10/10) | 90.0% (9/10) | 100.0% (10/10) | 100.0% (10/10) | 100.0% (10/10) | 100.0% (10/10) |
| Tier 3 | 80.0% (8/10) | 80.0% (8/10) | 90.0% (9/10) | 90.0% (9/10) | 70.0% (7/10) | 100.0% (10/10) |
| Tier 4 | 90.0% (9/10) | 50.0% (5/10) | 70.0% (7/10) | 80.0% (8/10) | 40.0% (4/10) | 100.0% (10/10) |

## 2b. Accuracy by Task Regime

| Regime | `naive_rag` | `rag_owl_auto_kg` | `agentic_files` | `readme_index` | `owl_auto_kg` | `owl_gold_kg` |
|---|---:|---:|---:|---:|---:|---:|
| `formal_graph` | 92.3% (12/13) | 61.5% (8/13) | 69.2% (9/13) | 76.9% (10/13) | 46.2% (6/13) | 100.0% (13/13) |
| `version_precedence` | 88.9% (8/9) | 100.0% (9/9) | 100.0% (9/9) | 100.0% (9/9) | 100.0% (9/9) | 100.0% (9/9) |
| `multimodal_visual` | 90.0% (9/10) | 70.0% (7/10) | 100.0% (10/10) | 100.0% (10/10) | 80.0% (8/10) | 100.0% (10/10) |
| `open_unstructured` | 87.5% (7/8) | 87.5% (7/8) | 100.0% (8/8) | 100.0% (8/8) | 100.0% (8/8) | 100.0% (8/8) |

## 3. Paired Significance & Equivalence Tests

- **naive_rag_vs_rag_owl_auto_kg**: delta=-12.5pp, a_only=6, b_only=1, McNemar p=0.1250, TOST(±5%) p=0.8796
- **agentic_files_vs_readme_index**: delta=+2.5pp, a_only=0, b_only=1, McNemar p=1.0000, TOST(±5%) p=0.1587
- **readme_index_vs_owl_auto_kg**: delta=-15.0pp, a_only=6, b_only=0, McNemar p=0.0312, TOST(±5%) p=0.9598
- **readme_index_vs_owl_gold_kg**: delta=+7.5pp, a_only=0, b_only=3, McNemar p=0.2500, TOST(±5%) p=0.7233
- **owl_auto_kg_vs_owl_gold_kg**: delta=+22.5pp, a_only=0, b_only=9, McNemar p=0.0039, TOST(±5%) p=0.9956

## 4. Offline Auto-KG Extraction Cost & Fidelity (`kg_auto.ttl` vs `kg_gold.ttl`)

- Files processed: 180, empty/filtered docs: 118, parse failures: 0
- Offline build cost: **758,816 tokens** in **207.95s**
- `organizations`: gold=24, extracted=28, tp=20, precision=0.71, recall=0.83, F1=0.77
- `parent_hierarchy_edges`: gold=16, extracted=17, tp=12, precision=0.71, recall=0.75, F1=0.73
- `po_requests`: gold=12, extracted=13, tp=12, precision=0.92, recall=1.00, F1=0.96
- `certificates`: gold=4, extracted=5, tp=4, precision=0.80, recall=1.00, F1=0.89

## 5. Semantic & Engineering LOC

- `CORPUS_README_md`: 35 lines
- `ontology_ttl`: 117 lines
- `shapes_ttl`: 140 lines
- `owl_engine_py`: 297 lines
- `auto_kg_extractor_py`: 366 lines
