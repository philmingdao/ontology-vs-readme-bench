"""Statistical aggregator and markdown report generator for the 6-arm v2 unstructured bench."""

from __future__ import annotations

import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any

from v2bench.tools import ARMS


def _wilson_ci(k: int, n: int, z: float = 1.95996398454) -> tuple[float, float]:
    if n == 0:
        return 0.0, 0.0
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * n)) / n)) / denom
    return max(0.0, center - half), min(1.0, center + half)


def exact_mcnemar_p(b: int, c: int) -> float:
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(0, k + 1)) * (0.5 ** n)
    return min(1.0, 2.0 * tail)


def _normal_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def paired_tost_p(diffs: list[float], delta: float = 0.05) -> float:
    n = len(diffs)
    if n < 2:
        return 1.0
    mean_d = sum(diffs) / n
    var = sum((d - mean_d) ** 2 for d in diffs) / (n - 1)
    sd = math.sqrt(var)
    if sd == 0.0:
        return 0.0 if abs(mean_d) < delta else 1.0
    se = sd / math.sqrt(n)
    t_low = (mean_d + delta) / se
    t_high = (mean_d - delta) / se
    p1 = 1.0 - _normal_cdf(t_low)
    p2 = _normal_cdf(t_high)
    return max(p1, p2)


def _loc(path: Path) -> int:
    if not path.exists():
        return 0
    return sum(1 for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip())


def generate_v2_report(
    traces_paths: list[Path],
    output_dir: Path,
    v2_root: Path,
    auto_kg_metrics_path: Path | None = None,
) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for tp in traces_paths:
        if not tp.exists():
            continue
        for ln in tp.read_text(encoding="utf-8").splitlines():
            if ln.strip():
                rows.append(json.loads(ln))

    by_arm: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        by_arm[r["arm"]].append(r)

    arms_present = [a for a in ARMS if a in by_arm]
    arm_stats: dict[str, Any] = {}
    for arm in arms_present:
        rs = by_arm[arm]
        n = len(rs)
        k = sum(1 for r in rs if r["passed"])
        lo, hi = _wilson_ci(k, n)
        tiers: dict[int, Any] = {}
        for t in (1, 2, 3, 4):
            tr = [r for r in rs if r["tier"] == t]
            tk = sum(1 for r in tr if r["passed"])
            tn = len(tr)
            tiers[t] = {
                "passed": tk,
                "n": tn,
                "acc": round(tk / tn, 4) if tn else 0.0,
                "avg_tokens": round(sum(r["total_tokens"] for r in tr) / max(1, tn), 1),
                "avg_latency_s": round(sum(r["latency_ms"] for r in tr) / max(1, tn) / 1000.0, 2),
            }
        regimes: dict[str, Any] = {}
        for reg in ("formal_graph", "version_precedence", "multimodal_visual", "open_unstructured"):
            rr = [r for r in rs if r.get("regime", "formal_graph") == reg]
            rk = sum(1 for r in rr if r["passed"])
            rn = len(rr)
            regimes[reg] = {
                "passed": rk,
                "n": rn,
                "acc": round(rk / rn, 4) if rn else 0.0,
                "avg_tokens": round(sum(r["total_tokens"] for r in rr) / max(1, rn), 1),
                "avg_latency_s": round(sum(r["latency_ms"] for r in rr) / max(1, rn) / 1000.0, 2),
            }
        arm_stats[arm] = {
            "passed": k,
            "n": n,
            "acc": round(k / n, 4) if n else 0.0,
            "wilson_95": [round(lo, 4), round(hi, 4)],
            "citation_hit_rate": round(sum(1 for r in rs if r.get("citation_hit")) / max(1, n), 4),
            "citation_recall": round(sum(r.get("citation_recall", 0.0) for r in rs) / max(1, n), 4),
            "avg_tokens": round(sum(r["total_tokens"] for r in rs) / max(1, n), 1),
            "avg_vision_tokens": round(sum(r.get("vision_tokens", 0) for r in rs) / max(1, n), 1),
            "avg_latency_s": round(sum(r["latency_ms"] for r in rs) / max(1, n) / 1000.0, 2),
            "avg_turns": round(sum(r["turns"] for r in rs) / max(1, n), 2),
            "errors": sum(1 for r in rs if r.get("error")),
            "tiers": tiers,
            "regimes": regimes,
        }

    # Paired comparisons
    pairs: dict[str, Any] = {}
    idx = {(r["arm"], r["model"], r["task_id"], r["run_index"]): r for r in rows}

    def compare(arm_a: str, arm_b: str) -> dict[str, Any] | None:
        if arm_a not in arm_stats or arm_b not in arm_stats:
            return None
        b = c = both_pass = both_fail = 0
        diffs: list[float] = []
        for (a, mod, tid, ri), ra in idx.items():
            if a != arm_a:
                continue
            rb = idx.get((arm_b, mod, tid, ri))
            if rb is None:
                continue
            pa, pb = bool(ra["passed"]), bool(rb["passed"])
            diffs.append((1.0 if pb else 0.0) - (1.0 if pa else 0.0))
            if pa and pb:
                both_pass += 1
            elif pa and not pb:
                b += 1
            elif not pa and pb:
                c += 1
            else:
                both_fail += 1
        return {
            "n_pairs": len(diffs),
            "both_pass": both_pass,
            "a_only_pass": b,
            "b_only_pass": c,
            "both_fail": both_fail,
            "acc_delta_b_minus_a": round(sum(diffs) / max(1, len(diffs)), 4),
            "mcnemar_exact_p": round(exact_mcnemar_p(b, c), 6),
            "tost_5pct_p": round(paired_tost_p(diffs, 0.05), 6),
        }

    for a, b in [
        ("naive_rag", "rag_owl_auto_kg"),
        ("agentic_files", "readme_index"),
        ("readme_index", "owl_auto_kg"),
        ("readme_index", "owl_gold_kg"),
        ("owl_auto_kg", "owl_gold_kg"),
    ]:
        res = compare(a, b)
        if res:
            pairs[f"{a}_vs_{b}"] = res

    sem_dir = v2_root / "semantics"
    src_dir = v2_root / "src" / "v2bench"
    loc_summary = {
        "CORPUS_README_md": _loc(sem_dir / "CORPUS_README.md"),
        "ontology_ttl": _loc(sem_dir / "ontology.ttl"),
        "shapes_ttl": _loc(sem_dir / "shapes.ttl"),
        "owl_engine_py": _loc(src_dir / "owl_engine.py"),
        "auto_kg_extractor_py": _loc(src_dir / "auto_kg_extractor.py"),
    }

    auto_kg_metrics = {}
    if auto_kg_metrics_path and auto_kg_metrics_path.exists():
        auto_kg_metrics = json.loads(auto_kg_metrics_path.read_text(encoding="utf-8"))

    summary = {
        "total_evals": len(rows),
        "arms": arm_stats,
        "paired_comparisons": pairs,
        "maintenance_loc": loc_summary,
        "auto_kg_build_metrics": auto_kg_metrics,
    }

    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    # Markdown report
    lines = [
        "# v2 Non-Structured Corpus Benchmark Report (PDF + DOCX + PNG)\n",
        f"- Total evaluations: **{len(rows)}**\n",
        "## 1. Overall 6-Arm Accuracy, Citations, Tokens & Latency\n",
        "| Arm | Pass | Accuracy (95% Wilson CI) | Citation Recall | Avg Tokens (Vision) | Avg Latency | Errors |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for arm in arms_present:
        s = arm_stats[arm]
        ci_l, ci_h = s["wilson_95"]
        lines.append(
            f"| `{arm}` | {s['passed']}/{s['n']} | **{s['acc']*100:.1f}%** ({ci_l*100:.1f}-{ci_h*100:.1f}%) | "
            f"{s['citation_recall']*100:.1f}% | {s['avg_tokens']:,.0f} ({s['avg_vision_tokens']:,.0f}) | {s['avg_latency_s']:.1f}s | {s['errors']} |"
        )

    lines.extend([
        "\n## 2. Accuracy by Difficulty Tier\n",
        "| Tier | " + " | ".join(f"`{a}`" for a in arms_present) + " |",
        "|---|" + "|".join("---:" for _ in arms_present) + "|",
    ])
    for t in (1, 2, 3, 4):
        vals = [f"{arm_stats[a]['tiers'][t]['acc']*100:.1f}% ({arm_stats[a]['tiers'][t]['passed']}/{arm_stats[a]['tiers'][t]['n']})" for a in arms_present]
        lines.append(f"| Tier {t} | " + " | ".join(vals) + " |")

    lines.extend([
        "\n## 2b. Accuracy by Task Regime\n",
        "| Regime | " + " | ".join(f"`{a}`" for a in arms_present) + " |",
        "|---|" + "|".join("---:" for _ in arms_present) + "|",
    ])
    for reg in ("formal_graph", "version_precedence", "multimodal_visual", "open_unstructured"):
        vals = [f"{arm_stats[a]['regimes'][reg]['acc']*100:.1f}% ({arm_stats[a]['regimes'][reg]['passed']}/{arm_stats[a]['regimes'][reg]['n']})" for a in arms_present]
        lines.append(f"| `{reg}` | " + " | ".join(vals) + " |")

    if pairs:
        lines.extend(["\n## 3. Paired Significance & Equivalence Tests\n"])
        for k, v in pairs.items():
            lines.append(
                f"- **{k}**: delta={v['acc_delta_b_minus_a']*100:+.1f}pp, "
                f"a_only={v['a_only_pass']}, b_only={v['b_only_pass']}, "
                f"McNemar p={v['mcnemar_exact_p']:.4f}, TOST(±5%) p={v['tost_5pct_p']:.4f}"
            )

    if auto_kg_metrics:
        lines.extend(["\n## 4. Offline Auto-KG Extraction Cost & Fidelity (`kg_auto.ttl` vs `kg_gold.ttl`)\n"])
        lines.append(
            f"- Files processed: {auto_kg_metrics.get('files_processed')}, "
            f"empty/filtered docs: {auto_kg_metrics.get('empty_filtered_docs', 0)}, "
            f"parse failures: {auto_kg_metrics.get('parse_failures')}"
        )
        lines.append(f"- Offline build cost: **{auto_kg_metrics.get('total_tokens', 0):,} tokens** in **{auto_kg_metrics.get('build_latency_sec', 0)}s**")
        fid = auto_kg_metrics.get("fidelity_vs_gold", {})
        for key in ("organizations", "parent_hierarchy_edges", "po_requests", "certificates"):
            if key in fid:
                f = fid[key]
                lines.append(f"- `{key}`: gold={f['gold']}, extracted={f['extracted']}, tp={f['tp']}, precision={f['precision']:.2f}, recall={f['recall']:.2f}, F1={f['f1']:.2f}")

    lines.extend(["\n## 5. Semantic & Engineering LOC\n"])
    for k, v in loc_summary.items():
        lines.append(f"- `{k}`: {v} lines")

    (output_dir / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return summary
