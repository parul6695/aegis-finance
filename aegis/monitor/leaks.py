"""Find money leaks. Phase 1 = deterministic detectors + an optional LLM summary.

Phase 2 replaces this single function with a CrewAI / OpenAI Agents SDK team
(Planner -> Researcher -> Critic -> Notifier). The detectors below become tools
the agents call, so the grounding logic is reused, not thrown away.
"""
from __future__ import annotations

from collections import defaultdict

from aegis.llm import chat_completion
from aegis.config import SMART_MODEL, get_client
from aegis.models import Finding, Transaction
from aegis.observability.cost import log_llm_call
from aegis.observability.tracing import trace


@trace("monitor.find_leaks")
def find_leaks(transactions: list[Transaction]) -> list[Finding]:
    findings: list[Finding] = []
    findings += _duplicate_charges(transactions)
    findings += _subscription_hikes(transactions)
    return findings


def _duplicate_charges(txns: list[Transaction]) -> list[Finding]:
    seen: dict[tuple, int] = defaultdict(int)
    out: list[Finding] = []
    for t in txns:
        key = (t.date, t.description, t.amount)
        seen[key] += 1
        if seen[key] == 2:
            out.append(
                Finding(
                    kind="duplicate_charge",
                    title=f"Possible duplicate: {t.description}",
                    detail=f"Charged twice on {t.date} for ${t.amount:.2f} each.",
                    monthly_impact=t.amount,
                    evidence=[f"{t.date} {t.description} ${t.amount:.2f} (x2)"],
                )
            )
    return out


def _subscription_hikes(txns: list[Transaction]) -> list[Finding]:
    """Detect the same merchant charging more over time."""
    by_merchant: dict[str, list[Transaction]] = defaultdict(list)
    for t in txns:
        # Only positive charges count — credits/refunds must not look like hikes.
        if t.category == "Subscription" and t.amount > 0:
            # normalize "HULU 12.99" / "HULU 17.99" -> "hulu"
            merchant = t.description.lower().split()[0]
            by_merchant[merchant].append(t)

    out: list[Finding] = []
    for merchant, items in by_merchant.items():
        items.sort(key=lambda t: t.date)
        amounts = [t.amount for t in items]
        if len(set(amounts)) > 1 and amounts[-1] > amounts[0]:
            delta = amounts[-1] - amounts[0]
            out.append(
                Finding(
                    kind="price_hike",
                    title=f"Price increase: {merchant.title()}",
                    detail=f"Went from ${amounts[0]:.2f} to ${amounts[-1]:.2f} (+${delta:.2f}/mo).",
                    monthly_impact=delta,
                    evidence=[f"{t.date} {t.description} ${t.amount:.2f}" for t in items],
                )
            )
    return out


@trace("monitor.summarize")
def summarize(findings: list[Finding]) -> str:
    """Human-friendly summary. Uses the frontier model when available."""
    if not findings:
        return "No money leaks found this cycle. Nice."

    bullets = "\n".join(
        f"- {f.title}: {f.detail} (~${f.monthly_impact:.2f}/mo)" for f in findings
    )
    total = sum(f.monthly_impact for f in findings)
    client = get_client()
    if client is None:
        return f"Aegis found {len(findings)} items (~${total:.2f}/mo potential):\n{bullets}"

# The lower temperature value helps the LLM to produce more coherent and 
# consistent text and avoid irrelevant responses. By contrast, a high temperature 
# is preferable for creative outputs or creative tasks such as creative writing or 
# concept brainstorming.
    resp = chat_completion(client, 
        model=SMART_MODEL,
        temperature=0.3,
        messages=[
            {
                "role": "system",
                "content": (
                    "You are Aegis, a friendly personal-finance guardian. Summarize the "
                    "findings in 3-4 sentences, concrete and encouraging. Never invent "
                    "numbers beyond those given. End with the total monthly impact."
                ),
            },
            {"role": "user", "content": f"Findings (${total:.2f}/mo total):\n{bullets}"},
        ],
    )
    log_llm_call("monitor.summarize", SMART_MODEL, resp.usage)
    return resp.choices[0].message.content.strip()
