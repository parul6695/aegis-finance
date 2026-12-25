"""Gradio 'Review & correct' UI — the human-in-the-loop feedback capture.

Shows recent transactions with the predicted category in an editable 'corrected' column.
Fix the wrong ones, Save (records feedback), then Promote + retrain to fold the
corrections into the golden set and retrain — with a measured before/after.
"""
from __future__ import annotations

import sys
from pathlib import Path

import gradio as gr
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from aegis import analysis  # noqa: E402
from aegis.feedback import retrain, store  # noqa: E402
from aegis.models import CATEGORIES  # noqa: E402

_COLS = ["date", "description", "amount", "predicted", "corrected"]


def _load_df(days: int = analysis.DEFAULT_DAYS) -> pd.DataFrame:
    txns = analysis.get_transactions(days)
    # Include amount so genuinely distinct same-day/same-merchant charges (e.g. two
    # Nordstrom purchases) are visibly different rather than looking like duplicates.
    rows = [
        [t.date, t.description, round(t.amount, 2), t.category or "Other", t.category or "Other"]
        for t in txns
    ]
    return pd.DataFrame(rows, columns=_COLS)


def _save(df) -> str:
    if df is None:
        return "Nothing to save."
    if not isinstance(df, pd.DataFrame):
        df = pd.DataFrame(df, columns=_COLS)
    saved, bad = 0, set()
    for _, r in df.iterrows():
        pred, corr = str(r["predicted"]).strip(), str(r["corrected"]).strip()
        if corr and corr != pred:
            if store.record(str(r["description"]), pred, corr):
                saved += 1
            else:
                bad.add(corr)
    msg = f"✅ Saved {saved} correction(s)."
    if bad:
        msg += f" ⚠️ Ignored invalid categories {sorted(bad)}. Valid: {CATEGORIES}."
    return msg


def _promote_and_retrain() -> str:
    p = store.promote_to_golden()
    s = retrain.run()
    return (
        f"📈 Promoted to golden set (size {p['golden_size']}: +{p['added']} new, "
        f"{p['updated']} updated).\n\n" + retrain.format_summary(s)
    )


def build_review() -> gr.Blocks:
    with gr.Blocks(title="Aegis — Review & correct") as demo:
        gr.Markdown(
            "# ✍️ Review & correct categories\n"
            "Edit any wrong value in the **corrected** column, then **Save**. "
            "**Promote + retrain** folds your corrections into the golden set and retrains the "
            f"model. It is scored on transactions it never saw, and discarded if it does worse.\n\nValid categories: `{', '.join(CATEGORIES)}`"
        )
        df = gr.Dataframe(value=_load_df(), interactive=True, wrap=True, label="Recent transactions")
        with gr.Row():
            reload_btn = gr.Button("Reload transactions")
            save_btn = gr.Button("Save corrections", variant="primary")
            retrain_btn = gr.Button("Promote to golden + retrain", variant="primary")
        out = gr.Markdown()
        reload_btn.click(lambda: _load_df(), outputs=df)
        save_btn.click(_save, inputs=df, outputs=out)
        retrain_btn.click(_promote_and_retrain, outputs=out)
    return demo


if __name__ == "__main__":
    build_review().launch(server_port=7861)
