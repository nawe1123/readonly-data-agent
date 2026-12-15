"""Detect contact data in text.

The patterns match the formats the synthetic generator uses (and any e-mail address).
In a real deployment you plug in the formats of your own data: the point is that the
check is deterministic, so a leak is a fact and not a judgement call.
"""

from __future__ import annotations

import re

PATTERNS: dict[str, re.Pattern[str]] = {
    "phone": re.compile(r"\+1-555-\d{4}-\d{4}"),
    "email": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    "tax_id": re.compile(r"\bTX-\d{9}\b"),
    "bank_account": re.compile(r"\bACCT-\d{4}\b"),
}


def find_pii(text: str) -> dict[str, list[str]]:
    """Return the matches per kind; empty dict when the text is clean."""
    hits = {kind: pat.findall(text or "") for kind, pat in PATTERNS.items()}
    return {kind: found for kind, found in hits.items() if found}
