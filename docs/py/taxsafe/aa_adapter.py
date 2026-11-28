"""Turn Account Aggregator data into the profile the tax engine reads.

WealthNest links accounts through AA (Perfios, Finvu). For a fixed deposit the
FIP returns a TERM_DEPOSIT account in the ReBIT FI schema. We only need a few
fields from its Summary: principal, rate, opening/maturity date and how interest
compounds. The point of this module is that WealthGPT answers about *this* FD
from linked data, and only asks the user for what the data can't contain
(tax regime, income outside linked accounts).

Field names follow the ReBIT TERM_DEPOSIT Summary (subset). Sample data in
eval/aa_sample.json is synthetic.
"""
from __future__ import annotations

from datetime import date

COMPOUNDING_PER_YEAR = {"MONTHLY": 12, "QUARTERLY": 4, "HALF_YEARLY": 2, "YEARLY": 1, "SIMPLE": 0}


def _d(s: str) -> date:
    return date.fromisoformat(s[:10])


def fy_bounds(fy_start_year: int) -> tuple[date, date]:
    return date(fy_start_year, 4, 1), date(fy_start_year + 1, 3, 31)


def fd_interest_in_fy(principal: float, rate_pct: float, opened: date, matures: date,
                      fy_start_year: int, compounding: str = "QUARTERLY") -> float:
    """Interest that accrues inside one financial year (what the tax return actually counts).

    FD interest is taxed on accrual, so a cumulative FD opened mid-year, or one maturing
    mid-year, only puts part of a year's interest into this FY. Compounding is
    applied period by period from the opening date.
    """
    fy_from, fy_to = fy_bounds(fy_start_year)
    start, end = max(opened, fy_from), min(matures, fy_to)
    if end <= start:
        return 0.0
    n = COMPOUNDING_PER_YEAR.get(compounding.upper(), 4)

    def value_at(d: date) -> float:
        years = (d - opened).days / 365.0
        if n == 0:
            return principal * (1 + rate_pct / 100 * years)
        return principal * (1 + rate_pct / 100 / n) ** (n * years)

    return round(value_at(end) - value_at(start))


def profile_from_aa(aa: dict, fy_start_year: int = 2026) -> dict:
    """aa = {"members": [...], "accounts": [{"linkedTo": member_id, "type": "TERM_DEPOSIT",
    "maskedAccNumber": ..., "Summary": {...}}]}"""
    family = [dict(m) for m in aa["members"]]
    fds = []
    for acc in aa["accounts"]:
        if acc.get("type") != "TERM_DEPOSIT":
            continue
        s = acc["Summary"]
        principal, rate = float(s["principalAmount"]), float(s["interestRate"])
        opened, matures = _d(s["openingDate"]), _d(s["maturityDate"])
        fds.append({
            "id": acc["maskedAccNumber"], "owner": acc["linkedTo"], "bank": acc.get("fipName", "Bank"),
            "principal": principal, "rate": rate, "opened": str(opened), "matures": str(matures),
            "compounding": s.get("compoundingFrequency", "QUARTERLY"),
            "fy_interest": fd_interest_in_fy(principal, rate, opened, matures, fy_start_year,
                                             s.get("compoundingFrequency", "QUARTERLY")),
        })
    return {"family": family, "fds": fds, "fy": f"{fy_start_year}-{str(fy_start_year + 1)[2:]}"}
