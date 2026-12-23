"""Generate a synthetic card-statement PDF for testing the PDF importer.

Run with an ephemeral reportlab (not a project dependency):
    uv run --with reportlab python scripts/make_sample_pdf.py

Writes data/sample_card_statement.pdf. All data is fake, including the card
number (present specifically to prove PII redaction works on PDFs). The issuer
name is generic on purpose — the importer is issuer-agnostic.
"""
from __future__ import annotations

from pathlib import Path

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

OUT = Path(__file__).resolve().parents[1] / "data" / "sample_card_statement.pdf"

LINES = [
    "ACME CARD SERVICES",
    "Account Number: 4147 2012 3456 7890",
    "Statement Period: 06/21/2026 - 07/20/2026",
    "",
    "ACCOUNT SUMMARY",
    "Previous Balance             1,204.55",
    "Payments and Credits          -300.00",
    "Purchases                      412.61",
    "New Balance                  1,317.16",
    "Minimum Payment Due             35.00",
    "",
    "PURCHASE",
    "06/22  AMAZON.COM*A12BC3DE4 AMZN.COM/BILL WA        54.30",
    "06/23  WHOLE FOODS MKT #10199 SEATTLE WA            61.20",
    "06/24  STARBUCKS STORE 12345 SEATTLE WA              6.75",
    "06/26  NETFLIX.COM 866-579-7172 CA                  15.49",
    "06/28  UBER EATS 8005928996 CA                      29.40",
    "07/01  SHELL OIL 57442890 SEATTLE WA                48.11",
    "07/03  SPOTIFY USA 4147201234560001                 10.99",
    "07/05  STARBUCKS STORE 12345 SEATTLE WA              6.75",
    "07/09  AMC ONLINE 8883672369 NY                     22.50",
    "07/12  TRADER JOES #588 SEATTLE WA                  43.87",
    "07/15  PLANET FITNESS CLUB 4471 SEATTLE WA          24.99",
    "07/18  UBER EATS 8005928996 CA                      33.26",
    "",
    "PAYMENT",
    "07/01  AUTOMATIC PAYMENT - THANK YOU              -300.00",
    "",
    "Interest Charged                 0.00",
    "Total Fees for this Period       0.00",
]


def main() -> None:
    c = canvas.Canvas(str(OUT), pagesize=letter)
    c.setFont("Courier", 10)
    y = 740
    for line in LINES:
        c.drawString(54, y, line)
        y -= 16
    c.showPage()
    c.save()
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
