"""Integrity & equivalence tests for the v2.1 High-Interference Unstructured Benchmark."""

from __future__ import annotations

import json
from pathlib import Path

from v2bench.agent import run_mock_task
from v2bench.corpus_builder import build_corpus
from v2bench.owl_engine import OntologyV2Engine, build_gold_kg_ttl
from v2bench.rag_index import HybridRagRetriever, build_rag_index
from v2bench.stats_report import generate_v2_report
from v2bench.tasks import TASKS, compute_ground_truth
from v2bench.tools import ARMS
from v2bench.world_model import PO_REQUESTS, evaluate_po_policy

V2_ROOT = Path(__file__).resolve().parents[1]


def test_corpus_rag_and_gold_kg_integrity(tmp_path: Path) -> None:
    corpus_dir = tmp_path / "corpus"
    counts = build_corpus(corpus_dir)
    assert counts["pdfs"] == 75
    assert counts["docx"] == 75
    assert counts["images"] == 30
    assert counts["total"] == 180

    chunks_path = tmp_path / "rag_chunks.json"
    chunks = build_rag_index(corpus_dir, chunks_path)
    assert len(chunks) >= 180

    rag = HybridRagRetriever(chunks_path)
    hits = rag.search("RK-SZ StarSea", top_k=5)
    assert len(hits) >= 1

    gold_ttl = tmp_path / "kg_gold.ttl"
    kg_stats = build_gold_kg_ttl(gold_ttl)
    assert kg_stats["abox_triples"] >= 200

    eng = OntologyV2Engine(
        gold_ttl,
        V2_ROOT / "semantics" / "ontology.ttl",
        V2_ROOT / "semantics" / "shapes.ttl",
    )
    assert eng.inferred_triple_count > eng.raw_triple_count

    # Verify transitive sanction closure inferred all 8 sanctioned vendors (incl. 5-hop V_SS_L5)
    sanctioned_vendors = set(eng.list_class_members("SanctionedVendor")["members"])
    assert {"V_SS_ROOT", "V_SS_L2", "V_SS_L3", "V_SS_L4", "V_SS_L5", "V_CR_ROOT", "V_CR_L2", "V_CR_L3"} <= sanctioned_vendors

    # Verify cross-classification: SKU-102 and SKU-106 are ControlledProduct via isDualUse=true
    controlled = set(eng.list_class_members("ControlledProduct")["members"])
    assert {"SKU_101", "SKU_102", "SKU_104", "SKU_105", "SKU_106"} <= controlled

    # Verify SHACL 100% parity with world_model for all 12 active POs
    assert len(PO_REQUESTS) == 12
    for po_id in PO_REQUESTS:
        exp = evaluate_po_policy(po_id)
        sh = eng.validate_po_shacl(po_id)
        assert exp["decision"] == sh["decision"], (po_id, exp, sh)
        assert exp["violated_rules"] == sh["violated_rules"], (po_id, exp, sh)


def test_all_40_tasks_and_mock_smoke(tmp_path: Path) -> None:
    assert len(TASKS) == 40
    for t in TASKS:
        val = compute_ground_truth(t)
        assert val is not None

    traces_file = tmp_path / "traces.jsonl"
    with traces_file.open("w", encoding="utf-8") as fh:
        for arm in ARMS:
            for t in TASKS:
                tr = run_mock_task(arm, t, 1)
                assert tr.error is None
                fh.write(json.dumps(tr.to_dict()) + "\n")

    summary = generate_v2_report([traces_file], tmp_path / "report_out", V2_ROOT)
    assert summary["total_evals"] == len(ARMS) * 40
    for arm in ARMS:
        assert "regimes" in summary["arms"][arm]
    assert (tmp_path / "report_out" / "report.md").exists()
