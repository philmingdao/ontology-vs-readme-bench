"""Deterministic evaluator grading answer accuracy, policy rule F1, and source citation recall."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from v2bench.tasks import TaskSpec


@dataclass
class EvalScore:
    passed: bool
    score: float
    reason: str
    citation_recall: float
    citation_hit: bool
    decision_exact: bool | None = None
    rules_exact: bool | None = None
    rules_f1: float | None = None


def _parse_number(val: Any) -> float | None:
    if isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, str):
        cleaned = val.strip().replace(",", "").replace("$", "").replace("%", "")
        if re.fullmatch(r"[-+]?\d+(\.\d+)?", cleaned):
            return float(cleaned)
    if isinstance(val, dict):
        if "answer" in val:
            return _parse_number(val["answer"])
        if "value" in val:
            return _parse_number(val["value"])
        if len(val) == 1:
            return _parse_number(next(iter(val.values())))
    if isinstance(val, list) and len(val) == 1:
        return _parse_number(val[0])
    return None


def _parse_string(val: Any) -> str | None:
    if isinstance(val, str):
        return val.strip()
    if isinstance(val, dict):
        if "answer" in val:
            return _parse_string(val["answer"])
        if "value" in val:
            return _parse_string(val["value"])
        if len(val) == 1:
            return _parse_string(next(iter(val.values())))
    if isinstance(val, list) and len(val) == 1:
        return _parse_string(val[0])
    return str(val).strip() if val is not None else None


def _parse_set(val: Any) -> set[str] | None:
    raw = val
    if isinstance(raw, dict):
        if "answer" in raw:
            raw = raw["answer"]
        elif "items" in raw:
            raw = raw["items"]
        elif "values" in raw:
            raw = raw["values"]
    if isinstance(raw, str):
        try:
            loaded = json.loads(raw)
            if isinstance(loaded, list):
                raw = loaded
        except Exception:
            raw = [x.strip() for x in re.split(r"[,;\n]+", raw) if x.strip()]
    if isinstance(raw, (list, tuple, set)):
        return {str(x).strip().lower() for x in raw if str(x).strip()}
    return None


def _numbers_close(pred: float, exp: float) -> bool:
    tol = max(0.05, 0.002 * abs(exp))
    return abs(pred - exp) <= tol


def _extract_citations(submitted: Any) -> set[str]:
    if not isinstance(submitted, dict):
        return set()
    cits = submitted.get("citations") or submitted.get("sources") or []
    if isinstance(cits, str):
        cits = [c.strip() for c in re.split(r"[,;\n]+", cits) if c.strip()]
    if not isinstance(cits, list):
        return set()
    normed: set[str] = set()
    for c in cits:
        s = str(c).strip().replace("\\", "/")
        if "/" in s:
            normed.add(s.rsplit("/", 1)[-1].lower())
        elif s:
            normed.add(s.lower())
    return normed


def _score_citations(submitted: Any, gold_citations: tuple[str, ...]) -> tuple[float, bool]:
    pred_files = _extract_citations(submitted)
    gold_files = {g.rsplit("/", 1)[-1].lower() for g in gold_citations}
    if not gold_files:
        return 1.0, True
    hits = len(pred_files & gold_files)
    recall = round(hits / len(gold_files), 4)
    return recall, hits >= 1


def evaluate_submission(task: TaskSpec, submitted: Any, gold: Any) -> EvalScore:
    cit_recall, cit_hit = _score_citations(submitted, task.gold_citations)

    if submitted is None:
        return EvalScore(False, 0.0, "No answer submitted", cit_recall, cit_hit)

    if isinstance(submitted, str):
        try:
            submitted = json.loads(submitted)
        except Exception:
            pass

    ans_payload = submitted.get("answer", submitted) if isinstance(submitted, dict) and task.answer_type != "policy" else submitted

    if task.answer_type == "number":
        pred = _parse_number(ans_payload)
        if pred is None:
            return EvalScore(False, 0.0, f"Expected numeric answer, got {ans_payload!r}", cit_recall, cit_hit)
        exp = float(gold)
        ok = _numbers_close(pred, exp)
        return EvalScore(ok, 1.0 if ok else 0.0, f"pred={pred}, expected={exp}", cit_recall, cit_hit)

    if task.answer_type == "string":
        pred = _parse_string(ans_payload)
        if pred is None:
            return EvalScore(False, 0.0, f"Expected string answer, got {ans_payload!r}", cit_recall, cit_hit)
        ok = pred.strip().lower() == str(gold).strip().lower()
        return EvalScore(ok, 1.0 if ok else 0.0, f"pred={pred!r}, expected={gold!r}", cit_recall, cit_hit)

    if task.answer_type == "set":
        pred_set = _parse_set(ans_payload)
        exp_set = {str(x).strip().lower() for x in gold}
        if pred_set is None:
            return EvalScore(False, 0.0, f"Expected list/set answer, got {ans_payload!r}", cit_recall, cit_hit)
        tp = len(pred_set & exp_set)
        prec = tp / len(pred_set) if pred_set else 0.0
        rec = tp / len(exp_set) if exp_set else 1.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        ok = pred_set == exp_set
        return EvalScore(ok, round(f1, 4), f"pred_len={len(pred_set)}, exp_len={len(exp_set)}, f1={f1:.3f}", cit_recall, cit_hit)

    if task.answer_type == "policy":
        obj = submitted.get("answer") if isinstance(submitted, dict) and isinstance(submitted.get("answer"), dict) else submitted
        if not isinstance(obj, dict):
            return EvalScore(False, 0.0, f"Expected policy dict, got {submitted!r}", cit_recall, cit_hit, False, False, 0.0)
        pred_dec = str(obj.get("decision", "")).strip().upper()
        exp_dec = str(gold["decision"]).strip().upper()
        dec_ok = pred_dec == exp_dec

        raw_rules = obj.get("violated_rules") or []
        if isinstance(raw_rules, str):
            raw_rules = re.findall(r"R\d+[A-Za-z]?", raw_rules.upper())
        pred_rules = {str(r).strip().upper() for r in raw_rules if str(r).strip()}
        exp_rules = {str(r).strip().upper() for r in gold["violated_rules"]}
        rules_exact = pred_rules == exp_rules

        if not exp_rules and not pred_rules:
            rf1 = 1.0
        elif not exp_rules or not pred_rules:
            rf1 = 0.0
        else:
            tp = len(pred_rules & exp_rules)
            p = tp / len(pred_rules)
            r = tp / len(exp_rules)
            rf1 = (2 * p * r / (p + r)) if (p + r) > 0 else 0.0

        passed = dec_ok and rules_exact
        score = round((0.5 if dec_ok else 0.0) + 0.5 * rf1, 4)
        return EvalScore(
            passed,
            score,
            f"decision={pred_dec}/{exp_dec}, rules={sorted(pred_rules)}/{sorted(exp_rules)}",
            cit_recall,
            cit_hit,
            decision_exact=dec_ok,
            rules_exact=rules_exact,
            rules_f1=round(rf1, 4),
        )

    raise ValueError(f"Unsupported answer_type: {task.answer_type}")
