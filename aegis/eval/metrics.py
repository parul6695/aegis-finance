"""LLM/agent quality metrics beyond accuracy.

Two complementary checks on the monitor's summary:
- groundedness_score: deterministic — every dollar figure in the summary must trace
  to a real finding/transaction. Catches the LLM inventing or deriving numbers.
- llm_judge_summary: LLM-as-judge — rates faithfulness + clarity 1-5.

Together with categorization accuracy and cost/latency, these form the scorecard
that answers "how do you measure the success of an LLM product?".
"""
from __future__ import annotations

import json
import re

from aegis.llm import chat_completion, json_schema_format
from aegis.config import JUDGE_MODEL, SMART_MODEL, get_client
from aegis.models import Finding
from aegis.observability.cost import log_llm_call

_AMOUNT_RE = re.compile(r"\$?\s*(\d+(?:\.\d{1,2})?)")


def _amounts(text: str) -> set[float]:
    return {round(float(m), 2) for m in _AMOUNT_RE.findall(text)}


def groundedness_score(summary: str, findings: list[Finding]) -> dict:
    """Fraction of dollar figures in the summary that trace to real data.

    Allowed figures = each finding's monthly_impact, any amount in its evidence,
    and the overall total. Derived/invented numbers count as ungrounded — that is
    intentional and surfaces exactly the class of bug the guardrail exists to stop.
    """
    allowed: set[float] = set()
    for f in findings:
        allowed.add(round(f.monthly_impact, 2))
        for e in f.evidence:
            # allowed |= _amounts(e) — this is the densest line. 
            # _amounts(e) (line 23) regex-extracts all dollar numbers 
            # from that evidence string and returns them as a
            #  set. allowed |= <set> is in-place set 
            #  union — shorthand for allowed = allowed | <set>, 
            #  i.e. "add every amount from the evidence into allowed." 
            #  It's the set equivalent of +=.
            allowed |= _amounts(e)
    allowed.add(round(sum(f.monthly_impact for f in findings), 2))

    mentioned = _amounts(summary)
    if not mentioned:
        return {"score": 1.0, "mentioned": [], "ungrounded": []}

    ungrounded = sorted(m for m in mentioned if m not in allowed)
    score = round((len(mentioned) - len(ungrounded)) / len(mentioned), 3)
    return {"score": score, "mentioned": sorted(mentioned), "ungrounded": ungrounded}


JUDGE_SCHEMA = {
    "type": "object",
    "properties": {
        "score": {"type": "integer", "enum": [1, 2, 3, 4, 5]},
        "rationale": {"type": "string"},
    },
    "required": ["score", "rationale"],
    "additionalProperties": False,
}


def llm_judge_summary(summary: str, findings: list[Finding]) -> dict:
    """LLM-as-judge faithfulness + clarity score (1-5). Returns score + rationale."""
    client = get_client()
    if client is None:
        return {"score": None, "rationale": "no OpenAI client (offline)"}

    # Recorded with every score so a self-graded run is visible on the dashboard.
    meta = {"judge_model": JUDGE_MODEL, "self_judged": JUDGE_MODEL == SMART_MODEL}
    facts = "\n".join(
        f"- {f.title}: {f.detail} (${f.monthly_impact:.2f}/mo)" for f in findings
    )
    resp = chat_completion(client, 
        model=JUDGE_MODEL,
        temperature=0,
        messages=[
            {
                "role": "system",
                "content": (
                    "You are a strict evaluator. Given the ground-truth FACTS and a "
                    "SUMMARY, rate the summary 1-5 on faithfulness (no invented or "
                    "contradictory numbers) and clarity. Respond as JSON "
                    '{"score": <int 1-5>, "rationale": "<one sentence>"}.'
                ),
            },
            {"role": "user", "content": f"FACTS:\n{facts}\n\nSUMMARY:\n{summary}"},
        ],
        # Strict structured output: the score can only be an integer 1-5.
        response_format=json_schema_format("judge_verdict", JUDGE_SCHEMA),
    )
    log_llm_call("eval.judge", JUDGE_MODEL, resp.usage)
    try:
        data = json.loads(resp.choices[0].message.content)
        return {**meta, "score": int(data["score"]), "rationale": data.get("rationale", "")}
    except (json.JSONDecodeError, KeyError, ValueError):
        return {**meta, "score": None, "rationale": "judge returned unparseable output"}
