"""Sophtron refresh job runner, against a scripted fake (no network, no bank)."""
import json

from aegis.sources.sophtron_refresh import NeedsInteraction, Prompter, refresh_account


class FakeSophtron:
    """Returns the scripted job states in order; records every call made to it."""

    def __init__(self, states, job_id="job-1"):
        self.states = list(states)
        self.job_id = job_id
        self.calls = []

    def refresh_account(self, account_id):
        self.calls.append(("refresh", account_id))
        return {"JobID": self.job_id} if self.job_id else {}

    def get_job(self, job_id):
        return self.states.pop(0) if len(self.states) > 1 else self.states[0]

    def answer_security_questions(self, job_id, answers_json):
        self.calls.append(("answers", answers_json))

    def choose_token_method(self, job_id, choice):
        self.calls.append(("choice", choice))

    def submit_token(self, job_id, token):
        self.calls.append(("token", token))

    def confirm_phone(self, job_id):
        self.calls.append(("phone",))

    def submit_captcha(self, job_id, text):
        self.calls.append(("captcha", text))


class ScriptedPrompter(Prompter):
    def __init__(self, secrets=(), pick=0):
        super().__init__(interactive=True)
        self.secrets = list(secrets)
        self.pick = pick
        self.asked = []

    def choose(self, title, options):
        self.asked.append(title)
        return options[self.pick]

    def secret(self, label):
        self.asked.append(label)
        return self.secrets.pop(0)

    def confirm(self, message):
        self.asked.append(message)


def _run(states, prompter=None, **kw):
    client = FakeSophtron(states, **{k: v for k, v in kw.items() if k == "job_id"})
    result = refresh_account(client, "acct-1", prompter or ScriptedPrompter(), poll_s=0, timeout_s=5,
                             sleep=lambda s: None)
    return result, client


def test_clean_refresh_succeeds():
    result, client = _run([{"LastStatus": "Started"}, {"SuccessFlag": True, "LastStatus": "Completed"}])
    assert result["status"] == "success" and client.calls[0] == ("refresh", "acct-1")


def test_bank_rejection_is_reported_as_failure():
    result, _ = _run([{"SuccessFlag": False, "LastStatus": "LoginFailed"}])
    assert result == {"status": "failed", "detail": "LoginFailed"}


def test_security_questions_are_answered_once_as_a_json_list():
    q = json.dumps(["First manager's name?", "Cat's name?"])
    states = [{"SecurityQuestion": q}, {"SecurityQuestion": q}, {"SuccessFlag": True}]
    p = ScriptedPrompter(secrets=["ann", "tom"])
    result, client = _run(states, p)
    assert result["status"] == "success"
    answers = [c for c in client.calls if c[0] == "answers"]
    assert answers == [("answers", json.dumps(["ann", "tom"]))]  # not re-asked on the next poll


def test_code_by_text_flow_chooses_a_method_then_submits_the_code():
    methods = json.dumps([": Text me at ***-1234", ": Email me at s***@x.com"])
    states = [{"TokenMethod": methods}, {"TokenSentFlag": True}, {"SuccessFlag": True}]
    result, client = _run(states, ScriptedPrompter(secrets=["482913"], pick=0))
    assert result["status"] == "success"
    assert ("choice", ": Text me at ***-1234") in client.calls and ("token", "482913") in client.calls


def test_phone_call_flow_confirms_after_the_user_answers():
    result, client = _run([{"TokenRead": "7731"}, {"SuccessFlag": True}])
    assert result["status"] == "success" and ("phone",) in client.calls


def test_mfa_without_a_terminal_says_so_instead_of_hanging():
    result, client = _run([{"TokenSentFlag": True}], Prompter(interactive=False))
    assert result["status"] == "needs_mfa" and "terminal" in result["detail"]
    assert not any(c[0] == "token" for c in client.calls)


def test_no_job_id_is_a_failure():
    result, _ = _run([{}], job_id=None)
    assert result["status"] == "failed"


def test_a_job_that_never_finishes_times_out():
    result, _ = _run([{"LastStatus": "Started"}])
    assert result["status"] == "timeout"


def test_non_interactive_prompter_raises_needs_interaction():
    import pytest

    with pytest.raises(NeedsInteraction):
        Prompter(interactive=False).secret("code")
