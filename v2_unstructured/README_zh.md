[English](README.md) | **中文**

# `v2_unstructured` — 非结构化企业文档场景（PDF + DOCX + PNG）本体论对照实验

> **6 组对比 · 两阶段共 480 次多模态实测（`deepseek-v4.1-flash`）**：检验在纯非结构化文档仓库上，传统 RAG、裸文件探索、35 行大白话指南、自动抽取 OWL 本体与人工精标 Gold 本体的真实差异。

- 深度实验分析与企业成本/场景报告：[`docs/report_zh.md`](docs/report_zh.md)
- v2.0 常规语料评测报告（55 份文档，240 次）：[`results/pilot_r1/report.md`](results/pilot_r1/report.md)
- v2.1 高干扰压测报告（180 份去泄露 DMS 文档，240 次）：[`results/hard_r1/report.md`](results/hard_r1/report.md)
- 自动建图离线成本与对齐指标：[`data/auto_kg_build_metrics.json`](data/auto_kg_build_metrics.json)

---

## 一、 v2.1 高干扰压测结果总览（180 份文档：75 PDF + 75 DOCX + 30 PNG）

| 实验组 | 准确率 (95% Wilson CI) | Citation Recall | 平均 Tokens（视觉） | 平均耗时 | `formal_graph` (13 题) | 其他 27 题（版本/视觉/开放） |
|---|---:|---:|---:|---:|---:|---:|
| `owl_gold_kg` | **100.0%** (40/40) | 89.4% | **62,579** (2,679) | **34.7s** | **100.0%** (13/13) | **100.0%** (27/27) |
| `readme_index` | **92.5%** (37/40) | 91.2% | 109,670 (6,408) | 63.2s | 76.9% (10/13) | **100.0%** (27/27) |
| `agentic_files` | **90.0%** (36/40) | 89.2% | 133,388 (9,159) | 81.8s | 69.2% (9/13) | **100.0%** (27/27) |
| `naive_rag` | **90.0%** (36/40) | **91.7%** | 243,550 (0) | 46.8s | 92.3% (12/13) | 88.9% (24/27) |
| `rag_owl_auto_kg` | **77.5%** (31/40) | 84.0% | 258,969 (0) | 75.0s | 61.5% (8/13) | 85.2% (23/27) |
| `owl_auto_kg` | **77.5%** (31/40) | 76.7% | 131,365 (6,618) | 77.6s | 46.2% (6/13) | 96.3% (25/27) |

---

## 二、 目录结构

```text
v2_unstructured/
├── README.md                        # English README
├── README_zh.md                     # 中文 README
├── docs/
│   └── report_zh.md                 # 综合实验报告（含场景界定与 4 重建设成本分析）
├── data/
│   ├── corpus/                      # 180 份去泄露 DMS 文件 (75 PDF + 75 DOCX + 30 PNG)
│   ├── rag_chunks.json              # 202 个文本 + 扁平 OCR 分块索引
│   ├── kg_gold.ttl                  # 人工精标 Gold ABox (401 raw -> 1,688 推理三元组)
│   ├── kg_auto.ttl                  # deepseek-v4.1-flash 全自动抽图 (424 raw -> 1,778 推理三元组)
│   └── auto_kg_build_metrics.json   # 离线建图耗时、Token 与对齐 Gold 精度指标
├── results/
│   ├── pilot_r1/                    # v2.0 (55 份语料) 240 次评测完整结果
│   └── hard_r1/                     # v2.1 (180 份高干扰语料) 240 次评测完整结果
├── semantics/
│   ├── CORPUS_README.md             # 35 行大白话文档与合规导航指南
│   ├── ontology.ttl                 # 117 行 OWL 2 RL 本体定义
│   └── shapes.ttl                   # 140 行 SHACL-SPARQL 合规校验规则 (R20–R26)
├── src/v2bench/
│   ├── world_model.py               # 单一真值世界模型与 180 文件 DMS 清单
│   ├── corpus_builder.py            # 确定性 PDF / DOCX / PNG（含印章与红笔批注）生成器
│   ├── rag_index.py                 # 混合 BM25 + 标识符检索及扁平 OCR 层
│   ├── owl_engine.py                # OWL 2 RL + pyshacl 推理机及图谱对比评估
│   ├── auto_kg_extractor.py         # 并发多模态 LLM 抽取 + 两阶段实体聚类对齐管线
│   ├── tasks.py                     # 40 道分层多模态/版本/图谱/开放细节评测题
│   ├── evaluator.py                 # 答案与原文引用召回评分器
│   ├── tools.py                     # 6 组工具集（RAG / 文件+原生视觉 / OWL+SHACL）
│   ├── agent.py                     # 多轮工具调用执行器与离线 Mock 模拟器
│   ├── stats_report.py              # Wilson CI / McNemar / TOST / Regime 统计生成器
│   └── cli.py                       # `python -m v2bench` 命令行入口
└── tests/
    └── test_v2_integrity.py         # 180 文件语料、5 跳闭包、12 PO SHACL 一致性与 Mock 测试
```

---

## 三、 快速复现

```bash
# 在仓库根目录安装 v2 额外依赖（pillow, python-docx, reportlab, pypdf）
uv pip install -e ".[v2]"

# 1. 重建 180 份文档、RAG 索引、Gold KG 并校验 12 份 PO SHACL 与 40 题真值一致性
PYTHONPATH=src:v2_unstructured/src python -m v2bench build-corpus
PYTHONPATH=src:v2_unstructured/src python -m v2bench build-rag
PYTHONPATH=src:v2_unstructured/src python -m v2bench build-gold-kg
PYTHONPATH=src:v2_unstructured/src python -m v2bench verify

# 2. 运行全部单元测试（v1 + v2）
PYTHONPATH=src:v2_unstructured/src pytest -v tests v2_unstructured/tests

# 3. 离线流水线冒烟（零 API 消耗）
PYTHONPATH=v2_unstructured/src python -m v2bench run --mock --output-dir results/v2_mock_smoke

# 4. 实时运行自动建图与 6 组 × 40 题正式评测（需配置 OPENAI_API_KEY / OPENAI_BASE_URL）
PYTHONPATH=v2_unstructured/src python -m v2bench extract-auto-kg --model deepseek-v4.1-flash --concurrency 10
PYTHONPATH=v2_unstructured/src python -m v2bench run --model deepseek-v4.1-flash --runs 1 --temperature 0.2 --concurrency 8 --resume --output-dir v2_unstructured/results/my_hard_r1
```
