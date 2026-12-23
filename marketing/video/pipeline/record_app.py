"""Feature-tour clips from the web app: a chat answer, and correct-then-retrain.

Run by record_features.sh (needs the app in demo mode). Prints when the interesting
moments happen, and saves them to clips/app_times.json for build_video.py.
"""
from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = "http://127.0.0.1:7870"
OUT = Path(__file__).resolve().parents[1] / "out" / "clips"
SIZE = {"width": 1920, "height": 1080}
QUESTION = "Which streaming or subscription services charged me?"


def record(browser, name, act, zoom=1.35) -> dict:
    tmp = OUT / f"_{name}"
    ctx = browser.new_context(viewport=SIZE, record_video_dir=str(tmp), record_video_size=SIZE)
    page = ctx.new_page()
    t0 = time.monotonic()
    page.goto(URL, wait_until="load")
    page.get_by_role("tab", name="📊 Observability").wait_for(timeout=60_000)
    if "Sample data (demo mode)" not in page.content():
        sys.exit("The app is not in demo mode.")
    page.add_style_tag(content=f"body {{ zoom: {zoom}; }} footer, #aegis-hero, #aegis-footer {{ display: none !important; }}")
    marks = act(page, lambda: round(time.monotonic() - t0, 2))
    video = page.video
    ctx.close()
    Path(video.path()).replace(OUT / f"{name}.webm")
    shutil.rmtree(tmp, ignore_errors=True)
    return marks


def chat(page, now):
    page.wait_for_timeout(1000)
    m = {"start": now()}
    box = page.get_by_role("textbox").first
    box.click()
    box.press_sequentially(QUESTION, delay=45)
    box.press("Enter")
    m["sent"] = now()
    page.wait_for_function("() => /12\\.99/.test(document.querySelector('[role=log], .chatbot, .bubble-wrap')?.innerText || '')",
                           timeout=120_000)
    m["answer"] = now()
    page.wait_for_timeout(9000)
    m["end"] = now()
    return m


def review(page, now):
    page.get_by_role("tab", name="✍️ Review & correct").click()
    page.wait_for_timeout(1500)
    m = {"start": now()}
    # Row 9 is the Amazon charge, column 4 is "corrected": say it is a Prime membership.
    page.locator("[data-testid='cell-9-4'] span").dblclick(force=True)
    page.wait_for_timeout(500)
    page.keyboard.press("Meta+A")
    page.keyboard.type("Subscription", delay=70)
    page.keyboard.press("Enter")
    page.wait_for_timeout(1000)
    page.get_by_role("button", name="Save corrections").click()
    page.get_by_text("Saved 1 correction").wait_for(timeout=20_000)
    page.wait_for_timeout(1000)
    page.get_by_role("button", name="Promote to golden + retrain").click()
    m["retrain"] = now()
    done = page.get_by_text("Accuracy on golden set")
    done.wait_for(timeout=60_000)
    done.scroll_into_view_if_needed()
    m["done"] = now()
    page.wait_for_timeout(7000)
    m["end"] = now()
    return m


if __name__ == "__main__":
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        times = {"chat": record(b, "chat", chat), "review": record(b, "review", review, 1.05)}
        b.close()
    (OUT / "app_times.json").write_text(json.dumps(times, indent=2))
    print(times)
