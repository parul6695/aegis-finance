"""Shot 3: record the Observability tab of the Aegis web app (demo mode) to video.

Needs the app already running in demo mode:
    uv run --no-config python scripts/run_app.py --demo      # http://127.0.0.1:7870

Run (Playwright is pulled in for this command only, not added to the project):
    uv run --no-config --with playwright python marketing/video/pipeline/record_dashboard.py

Writes marketing/video/out/clips/shot3.webm (1920x1080).
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = "http://127.0.0.1:7870"
OUT = Path(__file__).resolve().parents[1] / "out" / "clips"
SIZE = {"width": 1920, "height": 1080}
ZOOM = 1.35  # bigger text, so it stays readable on a phone


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    tmp = OUT / "_pw"
    shutil.rmtree(tmp, ignore_errors=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")  # the installed Google Chrome
        ctx = browser.new_context(viewport=SIZE, record_video_dir=str(tmp), record_video_size=SIZE)
        page = ctx.new_page()
        page.goto(URL, wait_until="load")
        page.get_by_role("tab", name="📊 Observability").wait_for(timeout=60_000)
        page.add_style_tag(content=f"body {{ zoom: {ZOOM}; }} footer {{ display: none !important; }}")

        # Refuse to record anything but the sample data.
        if "Sample data (demo mode)" not in page.content():
            sys.exit("The app is not in demo mode. Start it with run_app.py --demo.")

        page.wait_for_timeout(1500)
        page.get_by_role("tab", name="📊 Observability").click()
        page.wait_for_timeout(1800)
        page.get_by_role("button", name="Run metrics now").click()
        # Wait for Gradio to finish (its progress overlay disappears), then hold on the KPIs.
        page.wait_for_timeout(1000)
        page.wait_for_function(
            "() => !document.querySelector('.progress-text, .eta-bar, .wrap.pending')",
            timeout=180_000,
        )
        page.wait_for_timeout(4000)
        page.mouse.wheel(0, 500)  # show the charts under the KPI row
        page.wait_for_timeout(3500)
        video = page.video
        ctx.close()
        browser.close()
        dest = OUT / "shot3.webm"
        Path(video.path()).replace(dest)
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"Wrote {dest}")


if __name__ == "__main__":
    main()
