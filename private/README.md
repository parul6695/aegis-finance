# private/ — your real statements go here

Everything in this folder is **git-ignored** (except this README). Drop your real
card/bank statement exports here and point the importer at them. The importer is
**issuer-agnostic** and auto-detects CSV vs PDF:

```bash
python scripts/run_import.py private/statement.csv
python scripts/run_import.py private/statement.pdf
```

## How to export

Most institutions let you download recent activity from their website:

- **CSV:** Activity / Transactions → Download → CSV (spreadsheet).
- **PDF:** Statements → download the monthly statement PDF.

## What the importer does

- **Redacts** card/account numbers before anything is stored or sent to an LLM.
- **Normalizes** noisy merchant names (payment-processor prefixes, store numbers, city/state).
- **Auto-detects** the sign convention so spending is always positive.
- Uses the statement's own category column (if present) as free ground-truth to score the categorizer.

## Prefer to skip manual downloads?

See `aegis/sources/api_source.py` — an automated, provider-agnostic aggregator
(open-banking) pull that streams already-structured transactions over a revocable
read-only token, so no statement files ever touch disk.

## golden_real.jsonl — your private eval set

`golden_real.jsonl` (git-ignored) is a **human-verified** golden set built from your
own real transactions — one `{"description", "expected_category"}` per line. Unlike an
aggregator's labels (which are themselves noisy), these are the *truth* you sign off on,
so they measure the categorizer's **real** accuracy. Score against it:

```bash
python -m aegis.eval.run_eval private/golden_real.jsonl 0.75   # path + pass threshold
```

Keep it small but honest: include the hard/ambiguous merchants (bakeries, gas-station
"food marts", obscure store names). Those misses are exactly what a fine-tuned model
learns to fix — the before/after story for Phase 5.
