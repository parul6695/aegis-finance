"""D3: drift / degradation monitor.

Reads the metrics history (artifacts/eval_history.jsonl), compares the latest run
against a rolling baseline of prior runs, and flags regressions. Fails (exit 1) on
any hard breach so it can gate a CI/scheduled job — the automated early-warning
system that answers "how did you handle drift in a live system?".

Detects both cliffs (one bad run) and slow creep (the baseline is an average of
several runs, so gradual decline still trips the limit).

    uv run python aegis/eval/drift_monitor.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from aegis.config import ARTIFACTS_DIR  # noqa: E402

HISTORY_FILE = ARTIFACTS_DIR / "eval_history.jsonl"

# How many prior runs form the baseline the latest run is compared against.
BASELINE_WINDOW = 5

# Thresholds (tune to taste). "fail" gates the pipeline; "warn" is informational.
ACCURACY_MAX_DROP = 0.05        # accuracy may fall at most 5 points vs baseline
GROUNDEDNESS_FLOOR = 0.95       # groundedness must stay >= 95%
JUDGE_FLOOR = 4                 # LLM-judge faithfulness must stay >= 4/5
COST_MAX_INCREASE = 0.50        # cost/run may rise at most +50% vs baseline
LATENCY_MAX_INCREASE = 1.00     # latency may rise at most +100% vs baseline (warn)
OTHER_RATE_MAX_INCREASE = 0.50  # unknown-merchant rate may rise at most +50% vs baseline (warn)


def load_history() -> list[dict]:
    if not HISTORY_FILE.exists():
        return []
    return [json.loads(line) for line in HISTORY_FILE.read_text().splitlines() if line.strip()]


def _mean(rows: list[dict], key: str):
    vals = [r[key] for r in rows if r.get(key) is not None]
    return mean(vals) if vals else None


def _drop_check(key, label, latest, baseline_rows, max_drop, severity="fail"):
    lv, bv = latest.get(key), _mean(baseline_rows, key)
    if lv is None or bv is None:
        return None
    # How far the latest run fell below baseline (positive = worse, negative = improved).
    drop = round(bv - lv, 4)
    bad = drop > max_drop
    return {
        "metric": label,
        "baseline": round(bv, 4),
        "latest": round(lv, 4),
        "status": severity if bad else "pass",
        "reason": (f"dropped {drop:.3f} vs baseline (limit {max_drop})"
                   if bad else f"stable ({lv:.3f} vs {bv:.3f})"),
    }


def _floor_check(key, label, latest, floor, severity="fail"):
    lv = latest.get(key)
    if lv is None:
        return None
    bad = lv < floor
    return {
        "metric": label,
        "baseline": floor,
        "latest": lv,
        "status": severity if bad else "pass",
        "reason": f"below floor {floor}" if bad else f"at/above floor {floor}",
    }


def _increase_check(key, label, latest, baseline_rows, max_ratio, severity="fail"):
    lv, bv = latest.get(key), _mean(baseline_rows, key)
    if lv is None or bv is None or bv == 0:
        return None
    ratio = (lv - bv) / bv
    bad = ratio > max_ratio
    return {
        "metric": label,
        "baseline": round(bv, 6),
        "latest": round(lv, 6),
        "status": severity if bad else "pass",
        "reason": (f"up {ratio:.0%} vs baseline (limit {max_ratio:.0%})"
                   if bad else f"within limit ({ratio:+.0%})"),
    }


def check_drift(history: list[dict] | None = None) -> dict:
    hist = history if history is not None else load_history()
    # Compare like with like: demo (sample) runs and live runs share the history file.
    # Records from before 0.3.0 have no data_source and are kept as-is.
    if hist and hist[-1].get("data_source"):
        src = hist[-1]["data_source"]
        hist = [h for h in hist if h.get("data_source") in (src, None)]
    if len(hist) < 2:
        return {"status": "skip", "reason": "need >= 2 runs to compare", "checks": []}

    latest = hist[-1]
    baseline_rows = hist[-(BASELINE_WINDOW + 1):-1]

    checks = [
        _drop_check("categorization_accuracy", "accuracy", latest, baseline_rows, ACCURACY_MAX_DROP),
        _floor_check("groundedness", "groundedness", latest, GROUNDEDNESS_FLOOR),
        _floor_check("judge_score", "judge_score", latest, JUDGE_FLOOR),
        _increase_check("run_cost_usd", "cost/run", latest, baseline_rows, COST_MAX_INCREASE),
        _increase_check("latency_ms", "latency", latest, baseline_rows, LATENCY_MAX_INCREASE, severity="warn"),
        _increase_check("other_rate", "unknown-rate", latest, baseline_rows, OTHER_RATE_MAX_INCREASE, severity="warn"),
    ]
    checks = [c for c in checks if c is not None]
    status = "fail" if any(c["status"] == "fail" for c in checks) else "pass"
    return {"status": status, "checks": checks, "latest_ts": latest.get("ts"), "n_runs": len(hist)}


def print_report(result: dict) -> None:
    icon = {"pass": "✅", "warn": "⚠️", "fail": "❌", "skip": "⏭️"}
    print("\n" + "=" * 60)
    print("AEGIS DRIFT MONITOR")
    print("=" * 60)
    if result["status"] == "skip":
        print(f"  {icon['skip']} {result['reason']}")
        print("=" * 60 + "\n")
        return
    for c in result["checks"]:
        print(f"  {icon[c['status']]} {c['metric']:<14} {c['reason']}")
    print("-" * 60)
    print(f"  Overall: {icon[result['status']]} {result['status'].upper()} "
          f"(latest of {result['n_runs']} runs)")
    print("=" * 60 + "\n")


if __name__ == "__main__":
    res = check_drift()
    print_report(res)
    sys.exit(1 if res["status"] == "fail" else 0)
