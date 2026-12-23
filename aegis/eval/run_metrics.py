"""Full evaluation run: accuracy + groundedness + LLM-judge + cost + latency.

Appends one record per run to artifacts/eval_history.jsonl. That history is what
the dashboard trends over time and what a drift monitor (D3) will watch.

    uv run python aegis/eval/run_metrics.py
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from aegis import analysis  # noqa: E402
from aegis.config import ARTIFACTS_DIR, has_sophtron  # noqa: E402
from aegis.eval.metrics import groundedness_score, llm_judge_summary  # noqa: E402
from aegis.eval.run_eval import load_golden  # noqa: E402
from aegis.ingestion.categorizer import categorize  # noqa: E402
from aegis.models import Transaction  # noqa: E402
from aegis.monitor.leaks import find_leaks, summarize  # noqa: E402
from aegis.observability.cost import read_llm_calls  # noqa: E402

HISTORY_FILE = ARTIFACTS_DIR / "eval_history.jsonl"


def _accuracy() -> float:
    golden = load_golden()
    txns = [Transaction(date="2026-01-01", description=g["description"], amount=1.0) for g in golden]
    categorize(txns)
    correct = sum(t.category == g["expected_category"] for g, t in zip(golden, txns))
    return round(correct / len(golden), 3)


def run() -> dict:
    calls_before = len(read_llm_calls())
    start = time.perf_counter()

    accuracy = _accuracy()

    print(f"Analyzing transactions from {'live accounts' if has_sophtron() else 'sample data'} ...")
    txns = analysis.get_transactions(90)  # real cards first (Sophtron), sample fallback
    # Label-free data-drift signal: share of live spend the categorizer couldn't place.
    other_rate = (
        round(sum(1 for t in txns if (t.category or "Other") == "Other") / len(txns), 3)
        if txns else 0.0
    )
    findings = find_leaks(txns)
    summary = summarize(findings)

    ground = groundedness_score(summary, findings)
    judge = llm_judge_summary(summary, findings)

    latency_ms = round((time.perf_counter() - start) * 1000, 1)
    run_cost = round(sum(c["cost_usd"] for c in read_llm_calls()[calls_before:]), 6)
    savings = round(sum(f.monthly_impact for f in findings), 2)

    record = {
        "ts": datetime.now(timezone.utc).isoformat(),
        # Sample (demo) and live runs share this history; the drift monitor only compares
        # runs on the same data source.
        "data_source": analysis.data_source(),
        "categorization_accuracy": accuracy,
        "groundedness": ground["score"],
        "judge_score": judge["score"],
        "judge_model": judge.get("judge_model"),
        "self_judged": judge.get("self_judged"),
        "run_cost_usd": run_cost,
        "latency_ms": latency_ms,
        "savings_found_usd": savings,
        "n_findings": len(findings),
        "other_rate": other_rate,
    }
    with HISTORY_FILE.open("a") as f:
        f.write(json.dumps(record) + "\n")

    _print_scorecard(record, ground, judge)
    return record


def _print_scorecard(rec: dict, ground: dict, judge: dict) -> None:
    print("\n" + "=" * 52)
    print("AEGIS METRICS SCORECARD")
    print("=" * 52)
    print(f"  Categorization accuracy : {rec['categorization_accuracy']:.1%}")
    print(f"  Groundedness            : {rec['groundedness']:.1%}"
          + (f"  (ungrounded: {ground['ungrounded']})" if ground["ungrounded"] else ""))
    judge_str = f"{judge['score']}/5" if judge["score"] is not None else "n/a (offline)"
    print(f"  LLM-judge (faithfulness): {judge_str}")
    if judge.get("rationale"):
        print(f"      -> {judge['rationale']}")
    print(f"  Cost this run           : ${rec['run_cost_usd']:.4f}")
    print(f"  Latency                 : {rec['latency_ms']:.0f} ms")
    print(f"  Savings found           : ${rec['savings_found_usd']:.2f}/mo")
    print(f"  Unknown ('Other') rate  : {rec['other_rate']:.1%}")
    print("=" * 52 + "\n")


if __name__ == "__main__":
    run()
