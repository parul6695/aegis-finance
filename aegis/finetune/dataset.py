"""Build a labeled transaction-categorization dataset for fine-tuning.

Produces three files in data/:
- finetune_train.jsonl  (OpenAI chat format)   - training split
- finetune_val.jsonl    (OpenAI chat format)   - validation split
- finetune_test.jsonl   ({description,category}) - held-out bake-off set

Real merchant strings are noisy (case, store numbers, trailing amounts, cities),
so we synthesize that noise deterministically. This is the labeled data both the
OpenAI fine-tune and the QLoRA path consume, and the held-out test set is what the
bake-off scores base-vs-fine-tuned on.

    uv run python aegis/finetune/dataset.py
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from aegis.config import DATA_DIR  # noqa: E402

SYSTEM_PROMPT = (
    "You are a bank transaction classifier. Respond with exactly one category "
    "from this list and nothing else: Groceries, Dining, Subscription, Transport, "
    "Travel, Entertainment, Fitness, Shopping, Utilities, Other."
)

# Curated merchants per category (realistic long tail).
MERCHANTS: dict[str, list[str]] = {
    "Groceries": ["WHOLE FOODS MARKET", "TRADER JOES", "SAFEWAY", "KROGER", "COSTCO WHSE",
                  "ALDI", "SPROUTS FARMERS MKT", "H-E-B", "PUBLIX", "WEGMANS"],
    "Dining": ["UBER EATS", "DOORDASH", "CHIPOTLE", "STARBUCKS", "MCDONALD'S",
               "OLIVE GARDEN", "PANERA BREAD", "GRUBHUB", "SHAKE SHACK", "SWEETGREEN"],
    "Subscription": ["NETFLIX.COM", "HULU", "SPOTIFY USA", "AMAZON PRIME", "DISNEY PLUS",
                     "YOUTUBE PREMIUM", "ADOBE CREATIVE", "ICLOUD STORAGE", "NYTIMES", "CHATGPT SUBSCRIPTION"],
    "Transport": ["SHELL OIL", "CHEVRON", "UBER TRIP", "LYFT RIDE", "EXXONMOBIL",
                  "BP GAS", "CITY PARKING", "76 GAS STATION", "FASTRIP FOOD STORE", "ARCO AMPM"],
    "Travel": ["DELTA AIR LINES", "ALASKA AIR", "UNITED AIRLINES", "AMTRAK", "MARRIOTT HOTELS",
               "HILTON HOTELS", "AIRBNB", "QUALITY INN", "BOOKING.COM", "AMTRAK"],
    "Entertainment": ["AMC THEATRES", "REGAL CINEMAS", "STEAM GAMES", "TICKETMASTER", "DAVE & BUSTERS",
                      "PLAYSTATION NETWORK", "FANDANGO", "LIVE NATION", "TOPGOLF", "BOWLERO"],
    "Fitness": ["PLANET FITNESS", "LA FITNESS", "EQUINOX", "PELOTON", "ORANGETHEORY",
                "24 HOUR FITNESS", "CLASSPASS", "CROSSFIT", "LIFETIME FITNESS", "YMCA"],
    "Shopping": ["AMAZON.COM", "TARGET", "WALMART", "BEST BUY", "MACYS",
                 "NIKE STORE", "IKEA", "HOME DEPOT", "ETSY", "NORDSTROM"],
    "Utilities": ["PG&E", "COMCAST XFINITY", "AT&T WIRELESS", "VERIZON", "T-MOBILE",
                  "CITY WATER DEPT", "DUKE ENERGY", "SOLARCITY", "CONED", "WASTE MGMT"],
    "Other": ["VENMO PAYMENT", "ZELLE TRANSFER", "ATM WITHDRAWAL", "CHECK DEPOSIT", "IRS TREAS",
              "BANK FEE", "WIRE TRANSFER", "PAYPAL TRANSFER", "CASH APP", "INTEREST PAYMENT"],
}

_CITIES = ["SEATTLE WA", "AUSTIN TX", "NYC NY", "SF CA", "CHICAGO IL"]


def _variations(name: str, rng: random.Random) -> list[str]:
    """A few realistic noisy renderings of one merchant string."""
    out = {name}
    out.add(f"{name} #{rng.randint(100, 9999)}")
    out.add(f"{name} {rng.choice(_CITIES)}")
    out.add(f"{name} ${rng.randint(5, 200)}.{rng.randint(0, 99):02d}")
    if rng.random() < 0.5:
        out.add(name.title())
    return list(out)


def generate(seed: int = 7) -> list[dict]:
    rng = random.Random(seed)
    rows: list[dict] = []
    for category, names in MERCHANTS.items():
        for name in names:
            for desc in _variations(name, rng):
                rows.append({"description": desc, "category": category})
    rng.shuffle(rows)
    return rows


def _chat_record(row: dict) -> dict:
    return {
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": row["description"]},
            {"role": "assistant", "content": row["category"]},
        ]
    }


def _write_jsonl(path, records: list[dict]) -> None:
    with open(path, "w") as f:
        for r in records:
            f.write(json.dumps(r) + "\n")


def build(seed: int = 7) -> dict:
    rows = generate(seed)
    n = len(rows)
    n_test = max(20, n // 6)
    n_val = max(15, n // 8)
    test, val, train = rows[:n_test], rows[n_test:n_test + n_val], rows[n_test + n_val:]

    _write_jsonl(DATA_DIR / "finetune_train.jsonl", [_chat_record(r) for r in train])
    _write_jsonl(DATA_DIR / "finetune_val.jsonl", [_chat_record(r) for r in val])
    _write_jsonl(DATA_DIR / "finetune_test.jsonl", test)

    summary = {"total": n, "train": len(train), "val": len(val), "test": len(test)}
    return summary


if __name__ == "__main__":
    s = build()
    print("Dataset built -> data/finetune_{train,val,test}.jsonl")
    print(f"  total={s['total']}  train={s['train']}  val={s['val']}  test={s['test']}")
