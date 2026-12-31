"""Sophtron REST ingestion — automated, multi-user-ready (Model 2).

Pulls transactions directly from the Sophtron aggregator API using your
developer credentials (`SOPHTRON_USER_ID` / `SOPHTRON_ACCESS_KEY`), so there's no
manual statement download and no files on disk. Requests are signed with
HMAC-SHA256, mirroring Sophtron's official client.

Data model: User -> UserInstitution (a linked login) -> Account -> Transactions.

This reuses the same redact + normalize pipeline as the file sources via
`ApiStatementSource`, so everything downstream (categorize, monitor, crew,
dashboard) is unchanged.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
import urllib.request
from datetime import UTC, datetime, timedelta

from aegis.config import SOPHTRON_ACCESS_KEY, SOPHTRON_API_BASE, SOPHTRON_USER_ID
from aegis.models import Transaction
from aegis.observability.tracing import trace
from aegis.sources.api_source import ApiStatementSource


def _auth_code(user_id: str, access_key: str, url: str, method: str) -> str:
    """Port of Sophtron's HMAC-SHA256 signing (signs METHOD + last path segment)."""
    auth_path = url[url.rfind("/"):].lower()
    plain = f"{method.upper()}\n{auth_path}"
    key = base64.b64decode(access_key)
    sig = hmac.new(key, plain.encode("ascii"), hashlib.sha256).digest()
    sig_b64 = base64.b64encode(sig).decode("ascii")
    return f"FIApiAUTH:{user_id}:{sig_b64}:{auth_path}"


# Extra tries for a read that gets no answer. The daily check raises this; assistants keep 0, so an
# answer in Claude is never held up.
READ_RETRIES = 0
RETRY_WAIT_S = 10.0


class SophtronClient:
    def __init__(self, base_url: str | None = None, user_id: str | None = None, access_key: str | None = None):
        self.base = (base_url or SOPHTRON_API_BASE).rstrip("/") + "/"
        self.user_id = user_id or SOPHTRON_USER_ID
        self.access_key = access_key or SOPHTRON_ACCESS_KEY
        if not (self.user_id and self.access_key):
            raise RuntimeError("Sophtron credentials missing: set SOPHTRON_USER_ID / SOPHTRON_ACCESS_KEY.")

    def _post(self, path: str, payload: dict):
        url = self.base + path
        data = json.dumps(payload).encode()
        req = urllib.request.Request(
            url,
            data=data,
            method="POST",
            headers={
                "Authorization": _auth_code(self.user_id, self.access_key, url, "POST"),
                "Content-Type": "application/json",
            },
        )
        # Only reads are repeated; sending a refresh or a bank answer twice could have side effects.
        retries = READ_RETRIES if path.split("/")[-1].startswith("Get") else 0
        for attempt in range(retries + 1):
            try:
                with urllib.request.urlopen(req, timeout=45) as resp:
                    body = resp.read().decode()
                return json.loads(body) if body else None
            except OSError as exc:  # no connection, no reply, or an HTTP error
                if attempt == retries or getattr(exc, "code", 500) < 500:
                    raise
                time.sleep(RETRY_WAIT_S)

    def get_user_institutions(self) -> list[dict]:
        return self._post("UserInstitution/GetUserInstitutionsByUser", {"UserID": self.user_id}) or []

    def get_accounts(self, user_institution_id: str) -> list[dict]:
        return self._post(
            "UserInstitution/GetUserInstitutionAccounts",
            {"UserInstitutionID": user_institution_id},
        ) or []

    def get_transactions(self, account_id: str, start: str, end: str) -> list[dict]:
        return self._post(
            "Transaction/GetTransactionsByTransactionDate",
            {"AccountID": account_id, "StartDate": start, "EndDate": end},
        ) or []

    def institution_name(self, institution_id: str) -> str | None:
        """Bank name for an InstitutionID (read-only lookup)."""
        try:
            r = self._post("Institution/GetInstitutionByID", {"InstitutionID": institution_id}) or {}
        except Exception:  # noqa: BLE001 - a missing name must never break a listing
            return None
        return r.get("InstitutionName") if isinstance(r, dict) else None

    # --- Refresh: ask Sophtron to re-pull an account from the bank (asynchronous job) ------
    # Endpoints and payloads as in Sophtron's official sample client
    # (github.com/sophtron/Sophtron-Integration, js/lib/serviceClient.js).

    def refresh_account(self, account_id: str) -> dict:
        """Start a refresh job for one account. Returns at least {"JobID": ...}."""
        return self._post("UserInstitutionAccount/RefreshUserInstitutionAccount", {"AccountID": account_id}) or {}

    def get_job(self, job_id: str) -> dict | None:
        return self._post("Job/GetJobInformationByID", {"JobID": job_id})

    def answer_security_questions(self, job_id: str, answers_json: str):
        return self._post("Job/UpdateJobSecurityAnswer", {"JobID": job_id, "SecurityAnswer": answers_json})

    def choose_token_method(self, job_id: str, choice: str):
        return self._post("Job/UpdateJobTokenInput",
                          {"JobID": job_id, "TokenChoice": choice, "TokenInput": None, "VerifyPhoneFlag": None})

    def submit_token(self, job_id: str, token: str):
        return self._post("Job/UpdateJobTokenInput",
                          {"JobID": job_id, "TokenChoice": None, "TokenInput": token, "VerifyPhoneFlag": None})

    def confirm_phone(self, job_id: str):
        return self._post("Job/UpdateJobTokenInput",
                          {"JobID": job_id, "TokenChoice": None, "TokenInput": None, "VerifyPhoneFlag": True})

    def submit_captcha(self, job_id: str, text: str):
        return self._post("Job/UpdateJobCaptcha", {"JobID": job_id, "CaptchaInput": text})


def _first(d: dict, *keys, default=None):
    for k in keys:
        if d.get(k) not in (None, ""):
            return d[k]
    return default


def _collapse_mirror_pairs(rows: list[dict]) -> list[dict]:
    """Drop mirror DEBIT/CREDIT postings within one account.

    Some Sophtron accounts post each purchase *twice* — once as DEBIT and once as
    a matching CREDIT with the same date, description, and amount (both POSTED).
    Those cancel to $0 and surface as duplicate rows. For each such pair we drop
    the mirror CREDIT and keep the DEBIT (the real spend). A genuine refund is a
    CREDIT with no matching same-day/-amount DEBIT, so it is preserved.

    Order is preserved so the caller still sees transactions in API order.
    """
    from collections import defaultdict

    debit_budget: dict[tuple, int] = defaultdict(int)
    for r in rows:
        if r["_type"] == "DEBIT":
            debit_budget[(r["date"], r["name"], r["_abs"])] += 1

    out: list[dict] = []
    for r in rows:
        key = (r["date"], r["name"], r["_abs"])
        if r["_type"] != "DEBIT" and debit_budget.get(key, 0) > 0:
            debit_budget[key] -= 1  # cancel this CREDIT against a mirror DEBIT
            continue
        out.append(r)
    return out


def make_sophtron_fetch(client: SophtronClient, account_ids: list[str] | None = None, days: int = 90):
    """Return a fetch() for ApiStatementSource: transactions across the user's accounts."""
    end = datetime.now(UTC).date()
    start = end - timedelta(days=days)
    start_s, end_s = start.isoformat(), end.isoformat()

    def fetch() -> list[dict]:
        rows: list[dict] = []
        for inst in client.get_user_institutions():
            uiid = _first(inst, "UserInstitutionID", "userInstitutionID")
            if not uiid:
                continue
            for acct in client.get_accounts(uiid):
                aid = _first(acct, "AccountID", "accountID")
                if not aid or (account_ids and aid not in account_ids):
                    continue
                acct_rows: list[dict] = []
                for t in client.get_transactions(aid, start_s, end_s):
                    amount_abs = abs(float(_first(t, "Amount", default=0) or 0))
                    # Purchases are DEBIT (spend, positive); payments/refunds are
                    # CREDIT — force them negative so they don't count as spend.
                    ttype = str(_first(t, "Type", default="")).upper()
                    acct_rows.append(
                        {
                            "date": str(_first(t, "TransactionDate", "Date", "PostDate", default=""))[:10],
                            "name": _first(t, "Merchant", "Description", "Memo", default=""),
                            "amount": -amount_abs if ttype == "CREDIT" else amount_abs,
                            "category": _first(t, "Category"),
                            "_type": ttype,
                            "_abs": amount_abs,
                        }
                    )
                # Collapse per-account so identical (date, name, amount) on two
                # different cards is never wrongly merged.
                rows.extend(_collapse_mirror_pairs(acct_rows))

        for r in rows:  # strip internal helper fields before returning
            r.pop("_type", None)
            r.pop("_abs", None)
        return rows

    return fetch


class SophtronSource:
    """TransactionSource backed by the Sophtron API.

    `spend_is_positive` normalizes the sign convention so spending is positive.
    Verify against live data once and set accordingly (credit-card feeds vary).
    """

    def __init__(self, account_ids: list[str] | None = None, days: int = 90, spend_is_positive: bool = True):
        self.account_ids = account_ids
        self.days = days
        self.spend_is_positive = spend_is_positive

    @trace("sources.sophtron.load")
    def load(self) -> list[Transaction]:
        client = SophtronClient()
        fetch = make_sophtron_fetch(client, self.account_ids, self.days)
        return ApiStatementSource(fetch, spend_is_positive=self.spend_is_positive).load()


def dedupe_cards(accts: list[dict], include_all: bool = False) -> list[dict]:
    """Two links of the same card show up twice; keep the freshest per name."""
    seen: dict[str, dict] = {}
    for a in accts:
        if not include_all and a.get("type") != "Credit_Card":
            continue
        key = f"{a.get('name')}|{a.get('type')}"
        cur = seen.get(key)
        if cur is None or str(a.get("last_updated") or "") > str(cur.get("last_updated") or ""):
            seen[key] = a
    return list(seen.values())


def list_accounts() -> list[dict]:
    """Flat list of the user's accounts with balances/due dates (for summaries/UX)."""
    client = SophtronClient()
    out: list[dict] = []
    banks: dict[str, str | None] = {}
    for inst in client.get_user_institutions():
        uiid = _first(inst, "UserInstitutionID", "userInstitutionID")
        if not uiid:
            continue
        iid = _first(inst, "InstitutionID", "institutionID")
        if iid and iid not in banks:
            banks[iid] = client.institution_name(iid)
        for a in client.get_accounts(uiid):
            out.append(
                {
                    "account_id": _first(a, "AccountID", "accountID"),
                    "name": _first(a, "AccountName", default="(account)"),
                    "bank": banks.get(iid),
                    "type": _first(a, "AccountType", default=""),
                    # Stable across re-links of the same physical account (display
                    # names can change between syncs); used to dedup double-links.
                    "account_number": _first(a, "AccountNumber", "AccountMask", "Last4"),
                    "balance": _first(a, "Balance"),
                    "available_balance": _first(a, "AvailableBalance"),
                    "due_date": _first(a, "DueDate"),
                    "last_updated": _first(a, "LastUpdated"),
                }
            )
    return out
