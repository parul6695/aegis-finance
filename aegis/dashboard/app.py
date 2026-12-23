"""Aegis observability dashboard (Gradio).

A user-friendly view of how the LLM/agent system is performing — the answer to
"how do you explain a model to someone who doesn't care about AUC?". It shows
quality (accuracy, groundedness, judge score), cost/ROI, latency, and trends over
time, all read from the artifacts written by the metrics + tracing layers.

    uv run python aegis/dashboard/app.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import gradio as gr
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from aegis.config import ARTIFACTS_DIR  # noqa: E402
from aegis.observability.cost import read_llm_calls, total_spend, unpriced_calls  # noqa: E402


def _unpriced_note() -> str:
    n = unpriced_calls()
    return f" (+{n} unpriced calls: set AEGIS_MODEL_PRICES)" if n else ""


HISTORY_FILE = ARTIFACTS_DIR / "eval_history.jsonl"
TRACES_FILE = ARTIFACTS_DIR / "traces.jsonl"


def _read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def _history_df() -> pd.DataFrame:
    rows = _read_jsonl(HISTORY_FILE)
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)
    df.insert(0, "run", range(1, len(df) + 1))
    return df


def kpi_markdown() -> str:
    hist = _read_jsonl(HISTORY_FILE)
    calls = read_llm_calls()
    if not hist:
        return "### No metrics yet\nRun **`uv run python aegis/eval/run_metrics.py`** or click **Run metrics now** below."

    latest = hist[-1]
    acc = latest.get("categorization_accuracy")
    ground = latest.get("groundedness")
    judge = latest.get("judge_score")
    savings = latest.get("savings_found_usd", 0.0)
    run_cost = latest.get("run_cost_usd", 0.0)
    latency = latest.get("latency_ms", 0.0)
    roi = (savings / run_cost) if run_cost else float("inf")
    roi_str = "∞" if roi == float("inf") else f"{roi:,.0f}x"

    def pct(x):
        return f"{x:.0%}" if isinstance(x, (int, float)) else "n/a"

    return (
        "| Metric | Latest | | Metric | Latest |\n"
        "|---|---|---|---|---|\n"
        f"| Categorization accuracy | **{pct(acc)}** | | Cost / run | **${run_cost:.4f}** |\n"
        f"| Groundedness | **{pct(ground)}** | | Total spend to date | **${total_spend():.4f}**{_unpriced_note()} |\n"
        f"| LLM-judge (faithfulness) | **{judge}/5** | | Latency | **{latency:.0f} ms** |\n"
        f"| Savings found | **${savings:.2f}/mo** | | ROI (savings ÷ cost) | **{roi_str}** |\n"
        f"\n_Based on {len(hist)} eval run(s); {len(calls)} LLM call(s) logged._"
    )


def quality_df() -> pd.DataFrame:
    df = _history_df()
    if df.empty:
        return pd.DataFrame({"run": [], "metric": [], "value": []})
    long = []
    for _, r in df.iterrows():
        long.append({"run": r["run"], "metric": "accuracy", "value": r.get("categorization_accuracy")})
        long.append({"run": r["run"], "metric": "groundedness", "value": r.get("groundedness")})
    return pd.DataFrame(long)


def cost_df() -> pd.DataFrame:
    df = _history_df()
    if df.empty:
        return pd.DataFrame({"run": [], "cost_usd": []})
    return df[["run", "run_cost_usd"]].rename(columns={"run_cost_usd": "cost_usd"})


def calls_df() -> pd.DataFrame:
    calls = read_llm_calls()
    if not calls:
        return pd.DataFrame()
    df = pd.DataFrame(calls)
    return df.tail(20)[["ts", "name", "model", "prompt_tokens", "completion_tokens", "cost_usd"]]


def traces_df() -> pd.DataFrame:
    rows = _read_jsonl(TRACES_FILE)
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).tail(20)[["ts", "name", "ok", "latency_ms"]]


def _load_all():
    return (kpi_markdown(), quality_df(), cost_df(), calls_df(), traces_df())


def _run_metrics_and_reload():
    from aegis.eval.run_metrics import run as run_metrics

    run_metrics()
    return _load_all()


def build_dashboard() -> gr.Blocks:
    with gr.Blocks(title="Aegis — LLM/Agent Observability") as demo:
        gr.Markdown("# Aegis — LLM/Agent Observability\nEvaluation, cost, and drift at a glance.")

        kpi = gr.Markdown(kpi_markdown())

        with gr.Row():
            refresh_btn = gr.Button("Refresh", variant="secondary")
            run_btn = gr.Button("Run metrics now", variant="primary")

        with gr.Row():
            quality_plot = gr.LinePlot(
                quality_df(), x="run", y="value", color="metric",
                title="Quality over time (accuracy & groundedness)", y_lim=[0, 1],
            )
            cost_plot = gr.LinePlot(
                cost_df(), x="run", y="cost_usd", title="Cost per run (USD)",
            )

        gr.Markdown("### Recent LLM calls")
        calls_table = gr.DataFrame(calls_df())
        gr.Markdown("### Recent traces (spans)")
        traces_table = gr.DataFrame(traces_df())

        outputs = [kpi, quality_plot, cost_plot, calls_table, traces_table]
        refresh_btn.click(_load_all, outputs=outputs)
        run_btn.click(_run_metrics_and_reload, outputs=outputs)

    return demo


if __name__ == "__main__":
    build_dashboard().launch(server_port=7862)
