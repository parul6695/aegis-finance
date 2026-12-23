"""The crew's savings guardrail: the true total must be stated, and nothing invented."""
from types import SimpleNamespace

from aegis.crew import guardrails


def _check(text):
    return guardrails.savings_total_guardrail(SimpleNamespace(raw=text))


def test_message_from_a_real_run_with_an_invented_total_is_rejected(statements_dir):
    # Sample data: one finding, Spotify +$2.00/mo. This exact message passed the old check.
    msg = ("Spotify's price has recently increased from $10.99 to $12.99, which will add an extra "
           "$2.00 to your monthly expenses. You could potentially save up to $28.98 each month!")
    ok, feedback = _check(msg)
    assert ok is False and "$28.98" in feedback


def test_grounded_message_with_the_true_total_passes(statements_dir):
    msg = ("Spotify went from $10.99 to $12.99, adding $2.00 a month. "
           "Total potential monthly savings: $2.00.")
    assert _check(msg)[0] is True


def test_message_missing_the_total_is_rejected(statements_dir):
    assert _check("Spotify got more expensive. Review your subscriptions.")[0] is False
