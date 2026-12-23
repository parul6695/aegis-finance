"""Merchant descriptor cleaning.

Real card descriptors are noisy: payment-processor prefixes (SQ*, TST*, PP*),
trailing store numbers, city/state, phone numbers. Cleaning them first makes the
duplicate/subscription detectors and categorizer far more reliable.

Rule-based here (fast, free, deterministic). For the long tail, an LLM pass can be
added — the seam is `normalize_merchant`.
"""
from __future__ import annotations

import re

_PROCESSOR_PREFIXES = ["SQ *", "SQ*", "TST* ", "TST*", "PP*", "PAYPAL *", "PAYPAL*",
                       "SP ", "AMZN MKTP US*", "AMZN MKTP*", "CKE*", "IN *"]
_STATE_SUFFIX = re.compile(r"\s+[A-Z]{2}$")
_STORE_NUM = re.compile(r"\s+#?\d{3,}\b")
_PHONE = re.compile(r"\b\d{3}[-.]?\d{3}[-.]?\d{4}\b")


def normalize_merchant(desc: str) -> str:
    s = desc.strip()
    upper = s.upper()
    for p in _PROCESSOR_PREFIXES:
        if upper.startswith(p):
            s = s[len(p):]
            break
    s = _PHONE.sub("", s)
    s = _STORE_NUM.sub("", s)
    s = _STATE_SUFFIX.sub("", s.strip())
    s = re.sub(r"\s{2,}", " ", s).strip(" *-")
    return s or desc.strip()
