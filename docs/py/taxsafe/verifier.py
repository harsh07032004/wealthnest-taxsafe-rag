"""Numeric grounding verifier: every number in an answer must trace to evidence.

Evidence = calculator ledger + numbers the user typed + numbers inside the rule cards
that were actually retrieved and cited. Anything else is treated as a hallucination
and the answer is blocked before it reaches the user.
"""
from __future__ import annotations

import re

# numbers glued to identifiers (FY2026, s.112A, v1, 27-v1) are not amounts and are skipped
_NUM = re.compile(r"(?<![\w.\-])(?:(?:₹|rs\.?|inr)\s*)?(\d[\d,]*(?:\.\d+)?)"
                  r"(?:\s*(lakhs|lakh|lac|crore|cr|l|k)(?![A-Za-z])|\s*(%)|(?!\w|\.\d))", re.I)
_MULT = {"lakh": 1e5, "lakhs": 1e5, "lac": 1e5, "l": 1e5, "crore": 1e7, "cr": 1e7, "k": 1e3}
IGNORE = {2023, 2025, 2026, 2027}  # years used as dates, not amounts


def extract_numbers(text: str) -> list[tuple[str, float, bool]]:
    """Return (raw, value, is_percent) for every numeric mention."""
    out = []
    for m in _NUM.finditer(text):
        raw, unit = m.group(1).rstrip(","), (m.group(2) or m.group(3) or "").lower()
        try:
            v = float(raw.replace(",", ""))
        except ValueError:
            continue
        if unit == "%":
            out.append((m.group(0).strip(), v, True))
            continue
        v *= _MULT.get(unit, 1)
        out.append((m.group(0).strip(), v, False))
    return out


def _close(a: float, b: float) -> bool:
    return abs(a - b) <= 1.0  # rupee rounding only: ledger values are already rounded


def verify(answer: str, evidence: list[float], allow_small: int = 12) -> dict:
    """allow_small: integers <= this (e.g. '5-year', '12 months') pass as non-monetary."""
    unsupported = []
    for raw, v, pct in extract_numbers(answer):
        is_money = bool(re.match(r"(₹|rs|inr)", raw, re.I))
        if not pct and not is_money and (v in IGNORE or (v <= allow_small and v == int(v))):
            continue
        if not any(_close(v, e) for e in evidence):
            unsupported.append(raw)
    return {"ok": not unsupported, "unsupported": unsupported}


_FROM_TO = re.compile(r"from (₹[\d,]+) to (₹[\d,]+),? saving (₹[\d,]+)")


def arithmetic_ok(answer: str) -> list[str]:
    """'from A to B, saving C' must satisfy A - B == C (catches swapped/shifted figures)."""
    bad = []
    for m in _FROM_TO.finditer(answer):
        a, b, c = (float(x[1:].replace(",", "")) for x in m.groups())
        if not _close(a - b, c):
            bad.append(m.group(0))
    return bad


def verify_strict(answer: str, ledger: dict, user_numbers: list[float]) -> dict:
    """For personalised answers: amounts may ONLY come from the calculator ledger or the user's
    own numbers (rule-card figures are not allowed to masquerade as results), and every
    before/after/saving triple must add up."""
    res = verify(answer, [float(v) for v in ledger.values()] + list(user_numbers))
    arith = arithmetic_ok(answer)
    return {"ok": res["ok"] and not arith, "unsupported": res["unsupported"], "arithmetic_errors": arith}


def evidence_from(ledger: dict, user_numbers: list[float], cards: list[dict]) -> list[float]:
    ev = [float(v) for v in ledger.values()] + list(user_numbers)
    for c in cards:
        ev += [v for _, v, _ in extract_numbers(c["text"])]
    return ev
