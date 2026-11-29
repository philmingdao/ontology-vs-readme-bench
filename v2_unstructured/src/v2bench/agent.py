"""Multi-arm OpenAI-compatible agent runner + offline mock simulator for v2 Unstructured Bench."""

from __future__ import annotations

import hashlib
import json
import os
import random
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from openai import (
    APIConnectionError,
    APITimeoutError,
    DefaultHttpxClient,
    InternalServerError,
    OpenAI,
    RateLimitError,
)

from v2bench.evaluator import EvalScore, evaluate_submission
from v2bench.owl_engine import OntologyV2Engine
from v2bench.rag_index import HybridRagRetriever
from v2bench.tasks import TaskSpec, compute_ground_truth
from v2bench.tools import V2ToolExecutor, build_system_prompt, get_tool_schemas


@dataclass
class RunTrace:
    arm: str
    task_id: str
    tier: int
    regime: str
    run_index: int
    model: str
    passed: bool
    score: float
    reason: str
    citation_recall: float
    citation_hit: bool
    decision_exact: bool | None
    rules_exact: bool | None
    rules_f1: float | None
    submitted_answer: Any
    gold_answer: Any
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    vision_tokens: int
    turns: int
    tool_calls: int
    tool_call_breakdown: dict[str, int] = field(default_factory=dict)
    latency_ms: float = 0.0
    mock: bool = False
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _try_parse_json_fallback(text: str) -> Any | None:
    stripped = text.strip()
    if not stripped:
        return None
    if "```" in stripped:
        for p in stripped.split("```"):
            cand = p.strip()
            if cand.startswith("json"):
                cand = cand[4:].strip()
            if cand.startswith("{") or cand.startswith("["):
                try:
                    return json.loads(cand)
                except Exception:
                    pass
    try:
        return json.loads(stripped)
    except Exception:
        return None


def _has_socks_proxy_env() -> bool:
    for var in ("ALL_PROXY", "all_proxy", "HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy"):
        if "socks" in os.environ.get(var, "").lower():
            return True
    return False


class V2AgentRunner:
    """Runs live multi-turn tool-calling loop with native DeepSeek vision & reasoning_content preservation."""

    def __init__(
        self,
        api_key: str,
        base_url: str | None,
        model: str,
        temperature: float = 0.2,
        max_turns: int = 18,
        max_retries: int = 5,
    ) -> None:
        http_client = DefaultHttpxClient(trust_env=False, timeout=120.0) if _has_socks_proxy_env() else None
        self.client = OpenAI(
            api_key=api_key,
            base_url=base_url,
            timeout=120.0,
            http_client=http_client,
        )
        self.model = model
        self.temperature = temperature
        self.max_turns = max_turns
        self.max_retries = max_retries

    def _chat_with_retry(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> Any:
        last_exc: Exception | None = None
        for attempt in range(self.max_retries):
            try:
                return self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    tools=tools,
                    temperature=self.temperature,
                )
            except (RateLimitError, APIConnectionError, APITimeoutError, InternalServerError) as exc:
                last_exc = exc
                if attempt == self.max_retries - 1:
                    raise
                delay = (2.0 ** (attempt + 1)) + random.uniform(0.1, 1.0)
                time.sleep(delay)
        if last_exc is not None:
            raise last_exc
        raise RuntimeError("Unexpected retry exit")

    def run_task(
        self,
        arm: str,
        task: TaskSpec,
        run_index: int,
        corpus_dir: Path,
        semantics_dir: Path,
        rag: HybridRagRetriever | None,
        owl_engine: OntologyV2Engine | None,
        owl_lock: threading.Lock | None,
    ) -> RunTrace:
        t0 = time.perf_counter()
        system_prompt = build_system_prompt(arm, semantics_dir)
        tools = get_tool_schemas(arm)
        executor = V2ToolExecutor(
            arm=arm,
            corpus_dir=corpus_dir,
            rag=rag,
            owl_engine=owl_engine,
            owl_lock=owl_lock,
            vision_client=self.client,
            vision_model=self.model,
        )
        gold = compute_ground_truth(task)

        messages: list[dict[str, Any]] = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"[{task.task_id}] {task.question}"},
        ]

        prompt_tokens = 0
        completion_tokens = 0
        total_tokens = 0
        turns = 0
        tool_calls_count = 0
        breakdown: dict[str, int] = {}
        submitted: Any = None
        error_msg: str | None = None
        nudged = False

        try:
            for _ in range(self.max_turns):
                turns += 1
                resp = self._chat_with_retry(messages=messages, tools=tools)
                if getattr(resp, "usage", None) is not None:
                    prompt_tokens += int(getattr(resp.usage, "prompt_tokens", 0) or 0)
                    completion_tokens += int(getattr(resp.usage, "completion_tokens", 0) or 0)
                    total_tokens += int(getattr(resp.usage, "total_tokens", 0) or 0)

                msg = resp.choices[0].message
                msg_dict: dict[str, Any] = {"role": "assistant", "content": msg.content or ""}
                reasoning_content = getattr(msg, "reasoning_content", None)
                if reasoning_content is None and getattr(msg, "model_extra", None):
                    reasoning_content = msg.model_extra.get("reasoning_content")
                if reasoning_content is not None:
                    msg_dict["reasoning_content"] = reasoning_content
                if msg.tool_calls:
                    msg_dict["tool_calls"] = [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.function.name,
                                "arguments": tc.function.arguments,
                            },
                        }
                        for tc in msg.tool_calls
                    ]
                messages.append(msg_dict)

                if msg.tool_calls:
                    for tc in msg.tool_calls:
                        fn_name = tc.function.name
                        tool_calls_count += 1
                        breakdown[fn_name] = breakdown.get(fn_name, 0) + 1
                        try:
                            args = json.loads(tc.function.arguments or "{}")
                            if not isinstance(args, dict):
                                args = {"answer": args}
                        except Exception as exc:
                            out_str = json.dumps({"error": f"Invalid JSON arguments: {exc}"})
                            sub = None
                        else:
                            out_str, sub = executor.execute(fn_name, args)

                        messages.append({"role": "tool", "tool_call_id": tc.id, "content": out_str})
                        if sub is not None:
                            submitted = sub
                    if submitted is not None:
                        break
                else:
                    parsed = _try_parse_json_fallback(msg.content or "")
                    if parsed is not None:
                        submitted = parsed
                        break
                    if not nudged:
                        nudged = True
                        messages.append(
                            {
                                "role": "user",
                                "content": "Please call the `submit_final_answer` tool now with your final `answer` and `citations`.",
                            }
                        )
                    else:
                        submitted = msg.content
                        break
        except Exception as exc:
            error_msg = str(exc)

        prompt_tokens += executor.vision_prompt_tokens
        completion_tokens += executor.vision_completion_tokens
        if total_tokens == 0:
            total_tokens = prompt_tokens + completion_tokens
        else:
            total_tokens += executor.vision_total_tokens

        ev: EvalScore = evaluate_submission(task, submitted, gold)
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        return RunTrace(
            arm=arm,
            task_id=task.task_id,
            tier=task.tier,
            regime=task.regime,
            run_index=run_index,
            model=self.model,
            passed=ev.passed if error_msg is None else False,
            score=ev.score if error_msg is None else 0.0,
            reason=error_msg or ev.reason,
            citation_recall=ev.citation_recall,
            citation_hit=ev.citation_hit,
            decision_exact=ev.decision_exact,
            rules_exact=ev.rules_exact,
            rules_f1=ev.rules_f1,
            submitted_answer=submitted,
            gold_answer=gold,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            vision_tokens=executor.vision_total_tokens,
            turns=turns,
            tool_calls=tool_calls_count,
            tool_call_breakdown=breakdown,
            latency_ms=latency_ms,
            mock=False,
            error=error_msg,
        )


def run_mock_task(arm: str, task: TaskSpec, run_index: int) -> RunTrace:
    """Offline deterministic smoke-test simulator validating end-to-end runner/evaluator/reporting."""
    seed = int(hashlib.sha256(f"{arm}:{task.task_id}:{run_index}".encode()).hexdigest()[:8], 16)
    rng = random.Random(seed)
    gold = compute_ground_truth(task)

    pass_rates = {
        "naive_rag": {1: 0.70, 2: 0.40, 3: 0.10, 4: 0.10},
        "rag_owl_auto_kg": {1: 0.80, 2: 0.65, 3: 0.55, 4: 0.45},
        "agentic_files": {1: 0.90, 2: 0.50, 3: 0.45, 4: 0.30},
        "readme_index": {1: 1.00, 2: 0.95, 3: 0.95, 4: 0.90},
        "owl_auto_kg": {1: 0.95, 2: 0.90, 3: 0.80, 4: 0.75},
        "owl_gold_kg": {1: 1.00, 2: 1.00, 3: 1.00, 4: 1.00},
    }
    should_pass = rng.random() < pass_rates[arm][task.tier]
    if should_pass:
        ans = {"answer": gold, "citations": list(task.gold_citations)}
    else:
        bad = 0 if task.answer_type == "number" else ("NO" if task.answer_type == "string" else ([] if task.answer_type == "set" else {"decision": "APPROVE", "violated_rules": []}))
        ans = {"answer": bad, "citations": [task.gold_citations[0]] if task.gold_citations else []}

    ev = evaluate_submission(task, ans, gold)
    tok = rng.randint(15000, 45000)
    return RunTrace(
        arm=arm,
        task_id=task.task_id,
        tier=task.tier,
        regime=task.regime,
        run_index=run_index,
        model="mock-simulator",
        passed=ev.passed,
        score=ev.score,
        reason=ev.reason,
        citation_recall=ev.citation_recall,
        citation_hit=ev.citation_hit,
        decision_exact=ev.decision_exact,
        rules_exact=ev.rules_exact,
        rules_f1=ev.rules_f1,
        submitted_answer=ans,
        gold_answer=gold,
        prompt_tokens=int(tok * 0.78),
        completion_tokens=int(tok * 0.22),
        total_tokens=tok,
        vision_tokens=0,
        turns=rng.randint(2, 6),
        tool_calls=rng.randint(2, 7),
        tool_call_breakdown={"mock_tool": 1},
        latency_ms=round(rng.uniform(400.0, 2500.0), 1),
        mock=True,
    )
