"""Refresh Sophtron accounts: ask the aggregator to re-pull fresh data from the bank.

Reading from Sophtron only returns what it last pulled. When a bank login stops syncing
(typically because the bank wants a fresh MFA check), transactions silently stop. A
refresh starts an asynchronous job at Sophtron; the bank may answer with an MFA
challenge that only the account owner can complete, so this is interactive by design.

Job lifecycle (from Sophtron's official sample, github.com/sophtron/Sophtron-Integration):
    RefreshUserInstitutionAccount -> JobID -> poll GetJobInformationByID until
    SuccessFlag is true (done) or false with LastStatus != "Completed" (failed), answering
    any challenge the job raises: SecurityQuestion, TokenMethod (where to send a code),
    TokenSentFlag (enter the code), TokenRead (a phone call), CaptchaImage.

Security: answers and codes are read without echo (getpass) and never logged or stored.
"""
from __future__ import annotations

import base64
import getpass
import json
import sys
import time
from dataclasses import dataclass, field


class NeedsInteraction(Exception):
    """The bank asked for MFA, but there is no terminal to ask the user in."""


@dataclass
class Prompter:
    """How challenges reach the user. The default asks in the terminal; tests inject fakes."""

    interactive: bool = field(default_factory=lambda: sys.stdin.isatty())

    def _need(self, what: str):
        if not self.interactive:
            raise NeedsInteraction(what)

    def choose(self, title: str, options: list[str]) -> str:
        self._need(title)
        print(f"\n{title}")
        for i, opt in enumerate(options, 1):
            print(f"  {i}. {opt.strip()}")
        while True:
            pick = input(f"Choose 1-{len(options)}: ").strip()
            if pick.isdigit() and 1 <= int(pick) <= len(options):
                return options[int(pick) - 1]

    def secret(self, label: str) -> str:
        self._need(label)
        return getpass.getpass(f"{label}: ")

    def confirm(self, message: str) -> None:
        self._need(message)
        input(f"{message} Press Enter when done. ")

    def show_file(self, path: str, label: str) -> None:
        print(f"{label}: {path}")


def _as_list(value) -> list[str]:
    """Sophtron sends question/option lists as a JSON-encoded string."""
    if isinstance(value, list):
        return [str(v) for v in value]
    try:
        parsed = json.loads(value)
        return [str(v) for v in parsed] if isinstance(parsed, list) else [str(parsed)]
    except (TypeError, ValueError):
        return [str(value)]


def refresh_account(client, account_id: str, prompter: Prompter | None = None, *, poll_s: float = 5.0,
                    timeout_s: float = 300.0, sleep=time.sleep, captcha_path: str | None = None) -> dict:
    """Run one refresh job to completion. Returns {"status", "detail"}.

    status: success | failed | needs_mfa | timeout
    """
    prompter = prompter or Prompter()
    started = client.refresh_account(account_id) or {}
    job_id = started.get("JobID") or started.get("JobId")
    if not job_id:
        return {"status": "failed", "detail": "Sophtron did not start a refresh job"}

    handled: set[tuple[str, str]] = set()  # a challenge stays on the job until processed
    # Bounded by a poll COUNT, not elapsed sleep: a zero poll interval must still terminate.
    max_polls = max(1, int(timeout_s / poll_s)) if poll_s > 0 else 60
    for _ in range(max_polls):
        job = client.get_job(job_id)
        if not job:
            return {"status": "failed", "detail": "refresh job not found"}
        last = job.get("LastStatus") or ""
        if job.get("SuccessFlag") is True:
            return {"status": "success", "detail": last or "completed"}
        if job.get("SuccessFlag") is False and last != "Completed":
            return {"status": "failed", "detail": last or "the bank rejected the refresh"}
        try:
            if job.get("SecurityQuestion") and ("q", job["SecurityQuestion"]) not in handled:
                questions = _as_list(job["SecurityQuestion"])
                answers = [prompter.secret(f"Security question: {q}") for q in questions]
                client.answer_security_questions(job_id, json.dumps(answers))
                handled.add(("q", job["SecurityQuestion"]))
            elif job.get("TokenMethod") and ("m", job["TokenMethod"]) not in handled:
                choice = prompter.choose("Where should the bank send your verification code?",
                                         _as_list(job["TokenMethod"]))
                client.choose_token_method(job_id, choice)
                handled.add(("m", job["TokenMethod"]))
            elif job.get("TokenSentFlag") and ("t", job_id) not in handled:
                client.submit_token(job_id, prompter.secret("Verification code from your bank"))
                handled.add(("t", job_id))
            elif job.get("TokenRead") and ("r", job["TokenRead"]) not in handled:
                prompter.confirm(f"Your bank will call you. When asked, enter or say: {job['TokenRead']}.")
                client.confirm_phone(job_id)
                handled.add(("r", job["TokenRead"]))
            elif job.get("CaptchaImage") and ("c", job["CaptchaImage"][:64]) not in handled:
                if captcha_path:
                    with open(captcha_path, "wb") as f:
                        f.write(base64.b64decode(job["CaptchaImage"]))
                    prompter.show_file(captcha_path, "Captcha image saved to")
                client.submit_captcha(job_id, prompter.secret("Captcha text"))
                handled.add(("c", job["CaptchaImage"][:64]))
        except NeedsInteraction as need:
            return {"status": "needs_mfa", "detail": f"the bank asked for verification ({need}); "
                    "run this in a terminal: scripts/run_sophtron.py --refresh"}
        sleep(poll_s)
    return {"status": "timeout", "detail": f"no result after {int(timeout_s)} s; it may still finish at Sophtron"}
