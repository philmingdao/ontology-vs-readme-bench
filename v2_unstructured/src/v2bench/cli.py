"""CLI entrypoint for v2 Unstructured Enterprise Benchmark (`python -m v2bench ...`)."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import threading
from pathlib import Path

from v2bench.agent import RunTrace, V2AgentRunner, run_mock_task
from v2bench.auto_kg_extractor import extract_auto_kg
from v2bench.corpus_builder import build_corpus
from v2bench.owl_engine import OntologyV2Engine, build_gold_kg_ttl
from v2bench.rag_index import HybridRagRetriever, build_rag_index
from v2bench.stats_report import generate_v2_report
from v2bench.tasks import TASKS, compute_ground_truth
from v2bench.tools import ARMS
from v2bench.world_model import PO_REQUESTS, evaluate_po_policy

V2_ROOT = Path(__file__).resolve().parents[2]
CORPUS_DIR = V2_ROOT / "data" / "corpus"
RAG_INDEX_PATH = V2_ROOT / "data" / "rag_chunks.json"
GOLD_TTL_PATH = V2_ROOT / "data" / "kg_gold.ttl"
AUTO_TTL_PATH = V2_ROOT / "data" / "kg_auto.ttl"
AUTO_METRICS_PATH = V2_ROOT / "data" / "auto_kg_build_metrics.json"
SEMANTICS_DIR = V2_ROOT / "semantics"
SECRETS_PATH = Path.home() / ".config" / "coworker" / "secrets.json"


def _load_auth(args: argparse.Namespace) -> tuple[str | None, str | None, str]:
    api_key = getattr(args, "api_key", None)
    base_url = getattr(args, "base_url", None)
    model = getattr(args, "model", None) or os.environ.get("OPENAI_MODEL") or "deepseek-v4.1-flash"

    if (not api_key or not base_url) and os.environ.get("OPENAI_API_KEY") and os.environ.get("OPENAI_BASE_URL"):
        api_key = api_key or os.environ.get("OPENAI_API_KEY")
        base_url = base_url or os.environ.get("OPENAI_BASE_URL")

    if (not api_key or not base_url) and SECRETS_PATH.exists():
        raw = json.loads(SECRETS_PATH.read_text(encoding="utf-8"))
        cfg = raw.get("provider:openai") or {}
        api_key = api_key or cfg.get("api_key")
        base_url = base_url or cfg.get("base_url")

    if not api_key:
        api_key = os.environ.get("OPENAI_API_KEY")
    if not base_url:
        base_url = os.environ.get("OPENAI_BASE_URL")
    return api_key, base_url, model


def cmd_build_corpus(_: argparse.Namespace) -> None:
    counts = build_corpus(CORPUS_DIR)
    print(f"Corpus built: {counts}")


def cmd_build_rag(_: argparse.Namespace) -> None:
    chunks = build_rag_index(CORPUS_DIR, RAG_INDEX_PATH)
    print(f"RAG index built: {len(chunks)} chunks -> {RAG_INDEX_PATH}")


def cmd_build_gold_kg(_: argparse.Namespace) -> None:
    stats = build_gold_kg_ttl(GOLD_TTL_PATH)
    print(f"Gold KG built: {stats} -> {GOLD_TTL_PATH}")


def cmd_extract_auto_kg(args: argparse.Namespace) -> None:
    api_key, base_url, model = _load_auth(args)
    if not api_key:
        raise SystemExit("Missing API key for live extraction.")
    summary = extract_auto_kg(
        corpus_dir=CORPUS_DIR,
        ontology_path=SEMANTICS_DIR / "ontology.ttl",
        gold_ttl_path=GOLD_TTL_PATH,
        auto_ttl_path=AUTO_TTL_PATH,
        metrics_path=AUTO_METRICS_PATH,
        api_key=api_key,
        base_url=base_url,
        model=model,
        concurrency=args.concurrency,
    )
    print(json.dumps(summary, indent=2))


def cmd_verify(_: argparse.Namespace) -> None:
    eng = OntologyV2Engine(GOLD_TTL_PATH, SEMANTICS_DIR / "ontology.ttl", SEMANTICS_DIR / "shapes.ttl")
    print(f"Gold KG materialized: raw={eng.raw_triple_count}, inferred={eng.inferred_triple_count}, {eng.reasoning_ms}ms")
    for po_id in sorted(PO_REQUESTS):
        exp = evaluate_po_policy(po_id)
        sh = eng.validate_po_shacl(po_id)
        if exp["decision"] != sh["decision"] or exp["violated_rules"] != sh["violated_rules"]:
            raise AssertionError(f"SHACL mismatch on {po_id}: world={exp}, shacl={sh}")
    print(f"SHACL verification passed for all {len(PO_REQUESTS)} POs.")
    for t in TASKS:
        g = compute_ground_truth(t)
        assert g is not None
    print(f"All {len(TASKS)} ground-truth computations succeeded cleanly.")


def cmd_run(args: argparse.Namespace) -> None:
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    traces_path = out_dir / "traces.jsonl"

    arms = args.arms if args.arms else list(ARMS)
    selected_tasks = [t for t in TASKS if not args.tiers or t.tier in args.tiers]

    completed: set[tuple[str, str, int]] = set()
    existing_rows: list[str] = []
    if args.resume and traces_path.exists():
        for ln in traces_path.read_text(encoding="utf-8").splitlines():
            if ln.strip():
                obj = json.loads(ln)
                if not obj.get("error"):
                    completed.add((obj["arm"], obj["task_id"], int(obj["run_index"])))
                    existing_rows.append(ln)
        traces_path.write_text("\n".join(existing_rows) + ("\n" if existing_rows else ""), encoding="utf-8")

    jobs = [
        (arm, task, ri)
        for ri in range(1, args.runs + 1)
        for arm in arms
        for task in selected_tasks
        if (arm, task.task_id, ri) not in completed
    ]
    print(f"Scheduled {len(jobs)} jobs (already completed: {len(completed)}), mock={args.mock}")

    rag = HybridRagRetriever(RAG_INDEX_PATH) if any("rag" in a for a in arms) and not args.mock else None
    gold_eng = OntologyV2Engine(GOLD_TTL_PATH, SEMANTICS_DIR / "ontology.ttl", SEMANTICS_DIR / "shapes.ttl") if "owl_gold_kg" in arms and not args.mock else None
    auto_eng = OntologyV2Engine(AUTO_TTL_PATH, SEMANTICS_DIR / "ontology.ttl", SEMANTICS_DIR / "shapes.ttl") if any(a in ("owl_auto_kg", "rag_owl_auto_kg") for a in arms) and not args.mock else None

    owl_lock = threading.Lock()
    write_lock = threading.Lock()

    runner: V2AgentRunner | None = None
    if not args.mock:
        api_key, base_url, model = _load_auth(args)
        if not api_key:
            raise SystemExit("Missing API key for live run.")
        runner = V2AgentRunner(api_key=api_key, base_url=base_url, model=model, temperature=args.temperature)

    def _exec(job: tuple[str, Any, int]) -> RunTrace:
        arm, task, ri = job
        if args.mock:
            return run_mock_task(arm, task, ri)
        assert runner is not None
        eng = gold_eng if arm == "owl_gold_kg" else (auto_eng if arm in ("owl_auto_kg", "rag_owl_auto_kg") else None)
        return runner.run_task(
            arm=arm,
            task=task,
            run_index=ri,
            corpus_dir=CORPUS_DIR,
            semantics_dir=SEMANTICS_DIR,
            rag=rag if arm in ("naive_rag", "rag_owl_auto_kg") else None,
            owl_engine=eng,
            owl_lock=owl_lock,
        )

    done = 0
    with traces_path.open("a", encoding="utf-8") as fh:
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.concurrency) as pool:
            for tr in pool.map(_exec, jobs):
                with write_lock:
                    fh.write(json.dumps(tr.to_dict(), ensure_ascii=False) + "\n")
                    fh.flush()
                    done += 1
                    if done % 20 == 0 or done == len(jobs):
                        print(f"[{done}/{len(jobs)}] {tr.arm} {tr.task_id} -> passed={tr.passed} ({tr.total_tokens} tok)")

    generate_v2_report([traces_path], out_dir, V2_ROOT, AUTO_METRICS_PATH)
    print(f"Report written to {out_dir / 'report.md'}")


def cmd_report(args: argparse.Namespace) -> None:
    paths = [Path(p) for p in args.traces]
    generate_v2_report(paths, Path(args.output_dir), V2_ROOT, AUTO_METRICS_PATH)
    print(f"Combined report written to {Path(args.output_dir) / 'report.md'}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="v2bench")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("build-corpus").set_defaults(func=cmd_build_corpus)
    sub.add_parser("build-rag").set_defaults(func=cmd_build_rag)
    sub.add_parser("build-gold-kg").set_defaults(func=cmd_build_gold_kg)
    sub.add_parser("verify").set_defaults(func=cmd_verify)

    p_ext = sub.add_parser("extract-auto-kg")
    p_ext.add_argument("--model", default="deepseek-v4.1-flash")
    p_ext.add_argument("--base-url", default=None)
    p_ext.add_argument("--api-key", default=None)
    p_ext.add_argument("--concurrency", type=int, default=6)
    p_ext.set_defaults(func=cmd_extract_auto_kg)

    p_run = sub.add_parser("run")
    p_run.add_argument("--mock", action="store_true")
    p_run.add_argument("--model", default="deepseek-v4.1-flash")
    p_run.add_argument("--base-url", default=None)
    p_run.add_argument("--api-key", default=None)
    p_run.add_argument("--runs", type=int, default=1)
    p_run.add_argument("--temperature", type=float, default=0.2)
    p_run.add_argument("--concurrency", type=int, default=6)
    p_run.add_argument("--resume", action="store_true")
    p_run.add_argument("--arms", nargs="*", default=None)
    p_run.add_argument("--tiers", nargs="*", type=int, default=None)
    p_run.add_argument("--output-dir", default=str(V2_ROOT / "results" / "pilot_r1"))
    p_run.set_defaults(func=cmd_run)

    p_rep = sub.add_parser("report")
    p_rep.add_argument("traces", nargs="+")
    p_rep.add_argument("--output-dir", required=True)
    p_rep.set_defaults(func=cmd_report)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
