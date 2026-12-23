"""Local Sophtron connections page: see every linked bank login, link new accounts, refresh.

Uses Sophtron's own hosted widget (github.com/sophtron/sophtron-widget-loader) with your
developer credentials from .env (SOPHTRON_USER_ID / SOPHTRON_ACCESS_KEY):

    uv run --no-config python scripts/sophtron_connect.py
    # then open the printed http://127.0.0.1:8765/?t=... link

How it works: this server asks Sophtron's API for a short-lived integration key
(User/GetUserIntegrationKey) each time you open the widget, and the page passes it to
`sophtron.init('Add' | 'Refresh', {...})`. Bank logins happen inside Sophtron's widget;
Aegis never sees bank passwords.

Safety: listens on 127.0.0.1 only; every request must carry the random token printed at
start-up and a localhost Host header (blocks other sites and DNS rebinding); integration
keys are fetched per launch and never logged or written to disk. Ctrl+C to stop.
"""
from __future__ import annotations

import argparse
import json
import secrets
import sys
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aegis.config import has_sophtron  # noqa: E402
from aegis.sources.sophtron_source import SophtronClient  # noqa: E402

WIDGET_LOADER = "https://cdn.sophtron.com/sophtron-widget-loader-0.0.0.6.min.js"
TOKEN = secrets.token_urlsafe(24)


def connections(client: SophtronClient) -> list[dict]:
    out = []
    for ui in client.get_user_institutions():
        accts = client.get_accounts(ui["UserInstitutionID"]) or []
        out.append({
            "bank": client.institution_name(ui.get("InstitutionID")) or "Unknown bank",
            "connection_id": ui["UserInstitutionID"],
            "institution_id": ui.get("InstitutionID"),
            "last_modified": str(ui.get("LastModified") or "")[:10],
            "data_updated": max((str(a.get("LastUpdated") or "")[:10] for a in accts), default=""),
            "accounts": [{"name": a.get("AccountName") or "(account)", "type": a.get("AccountType") or ""}
                         for a in accts],
        })
    return out


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Aegis: Sophtron connections</title>
<style>
 :root { --ink:#1d1d1f; --quiet:#6e6e73; --line:#e3e3e8; --bg:#fff; --accent:#2563eb; --warn:#b45309; }
 @media (prefers-color-scheme: dark) { :root { --ink:#f2f2f7; --quiet:#a1a1aa; --line:#3a3a3f; --bg:#161618; --accent:#60a5fa; --warn:#f59e0b; } }
 body { font: 15px/1.5 -apple-system, system-ui, sans-serif; color: var(--ink); background: var(--bg); margin: 0; padding: 24px 16px; }
 main { max-width: 820px; margin: 0 auto; }
 h1 { font-size: 22px; margin: 0 0 4px; } p.sub { color: var(--quiet); margin: 0 0 20px; }
 table { width: 100%; border-collapse: collapse; margin: 12px 0 20px; }
 th, td { text-align: left; padding: 10px 8px; border-bottom: 1px solid var(--line); vertical-align: top; }
 th { font-size: 12px; color: var(--quiet); text-transform: uppercase; letter-spacing: .04em; }
 .stale { color: var(--warn); font-weight: 600; } .muted { color: var(--quiet); font-size: 13px; }
 button { font: inherit; padding: 7px 14px; border-radius: 8px; border: 1px solid var(--line); background: transparent; color: var(--ink); cursor: pointer; }
 button.primary { background: var(--accent); border-color: var(--accent); color: #fff; }
 #status { margin-top: 12px; min-height: 1.5em; color: var(--quiet); }
 code { font-size: 12px; }
</style></head><body><main>
<h1>Sophtron connections</h1>
<p class="sub">Every bank login linked to your Sophtron developer account. Refresh one, or link a new account, through Sophtron's own widget. Bank sign-in happens inside Sophtron; Aegis never sees your bank password.</p>
<button class="primary" onclick="launch('Add')">+ Link a new account</button>
<table><thead><tr><th>Bank</th><th>Accounts</th><th>Data updated</th><th>Connection</th><th></th></tr></thead><tbody id="rows"><tr><td colspan="5" class="muted">Loading…</td></tr></tbody></table>
<div id="status"></div>
</main>
<script src="__LOADER__"></script>
<script>
const T = new URLSearchParams(location.search).get('t');
const status = (m) => document.getElementById('status').textContent = m;
function daysAgo(d) { if (!d) return null; return Math.round((Date.now() - Date.parse(d)) / 864e5); }
async function load() {
  const r = await fetch('/connections?t=' + encodeURIComponent(T));
  if (!r.ok) { status('Could not load connections (' + r.status + ').'); return; }
  const rows = await r.json(), tb = document.getElementById('rows'); tb.textContent = '';
  if (!rows.length) { tb.innerHTML = '<tr><td colspan="5" class="muted">No linked accounts yet.</td></tr>'; return; }
  for (const c of rows) {
    const tr = document.createElement('tr'), age = daysAgo(c.data_updated);
    const names = c.accounts.length ? c.accounts.map(a => a.name + (a.type ? ' (' + a.type.replace('_', ' ') + ')' : '')).join(', ') : 'No accounts (broken link)';
    const td0 = document.createElement('td'); td0.textContent = c.bank;
    const td1 = document.createElement('td'); td1.textContent = names;
    const td2 = document.createElement('td'); td2.textContent = c.data_updated || 'never';
    if (age === null || age > 14) td2.className = 'stale';
    const td3 = document.createElement('td'); td3.innerHTML = '<code></code>'; td3.firstChild.textContent = c.connection_id;
    const td4 = document.createElement('td'); const b = document.createElement('button'); b.textContent = 'Refresh';
    b.onclick = () => launch('Refresh', c.connection_id); td4.appendChild(b);
    tr.append(td0, td1, td2, td3, td4); tb.appendChild(tr);
  }
}
async function launch(action, connectionId) {
  status('Starting Sophtron…');
  const r = await fetch('/integration?t=' + encodeURIComponent(T), {method: 'POST'});
  if (!r.ok) { status('Could not get an integration key from Sophtron (' + r.status + ').'); return; }
  const info = await r.json();
  sophtron.init(action, {
    env: 'prod', partner: 'default',
    integration_key: info.integration_key, request_id: info.request_id,
    userInistitution_id: connectionId || '',
    onFinish: (e) => { status('Sophtron finished. Reloading the list…'); setTimeout(load, 2000); },
  }, true);
  sophtron.show();
  status(action === 'Add' ? 'Search for your bank in the Sophtron window.' : 'Follow the steps in the Sophtron window to refresh this connection.');
}
load();
</script></body></html>
""".replace("__LOADER__", WIDGET_LOADER)


class Handler(BaseHTTPRequestHandler):
    client: SophtronClient
    port: int

    def _allowed(self, url) -> bool:
        host = (self.headers.get("Host") or "").split(":")[0]
        token_ok = secrets.compare_digest(parse_qs(url.query).get("t", [""])[0], TOKEN)
        return host in ("127.0.0.1", "localhost") and token_ok

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urlparse(self.path)
        if not self._allowed(url):
            return self._send(403, b"Forbidden", "text/plain")
        if url.path == "/":
            return self._send(200, PAGE.encode(), "text/html; charset=utf-8")
        if url.path == "/connections":
            return self._send(200, json.dumps(connections(self.client)).encode(), "application/json")
        return self._send(404, b"Not found", "text/plain")

    def do_POST(self):
        url = urlparse(self.path)
        if not self._allowed(url) or url.path != "/integration":
            return self._send(403, b"Forbidden", "text/plain")
        r = self.client._post("User/GetUserIntegrationKey", {"Id": self.client.user_id}) or {}
        if not r.get("IntegrationKey"):
            return self._send(502, b"Sophtron returned no integration key", "text/plain")
        body = {"integration_key": r["IntegrationKey"], "request_id": str(uuid.uuid4())}
        return self._send(200, json.dumps(body).encode(), "application/json")

    def log_message(self, fmt, *args):  # keep tokens and keys out of the terminal
        pass


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true", help="print the link instead of opening it")
    args = ap.parse_args()
    if not has_sophtron():
        sys.exit("Set SOPHTRON_USER_ID / SOPHTRON_ACCESS_KEY in .env first.")
    Handler.client = SophtronClient()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    link = f"http://127.0.0.1:{args.port}/?t={TOKEN}"
    print(f"Sophtron connections page: {link}\n(only this machine can open it; Ctrl+C to stop)", flush=True)
    if not args.no_browser:
        webbrowser.open(link)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
