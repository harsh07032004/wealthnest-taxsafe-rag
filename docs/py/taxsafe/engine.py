"""Deterministic tax calculator. The ONLY component allowed to produce a number."""
from __future__ import annotations

from dataclasses import dataclass, field, replace

from . import rules as R


@dataclass(frozen=True)
class Person:
    name: str
    age: int = 30
    regime: str = "new"            # "new" | "old"
    salary: float = 0.0            # gross salary (standard deduction applied)
    other_income: float = 0.0      # interest (incl. FD), rent net, etc. - slab rate
    savings_interest: float = 0.0  # savings-account interest (80TTA/80TTB)
    fd_interest: float = 0.0       # FD interest already included in other_income
    used_80c: float = 0.0          # 80C investments already made
    ltcg_equity: float = 0.0       # s.112A gains
    stcg_equity: float = 0.0       # s.111A gains
    relation: str = "self"         # relation to the account holder


def _slab_tax(income: float, slabs) -> float:
    tax, lower = 0.0, 0.0
    for upper, rate in slabs:
        if income > lower:
            tax += (min(income, upper) - lower) * rate
        lower = upper
    return tax


def _age_band(age: int) -> str:
    return "80plus" if age >= 80 else "60to80" if age >= 60 else "below60"


def taxable_slab_income(p: Person) -> tuple[float, dict]:
    """Slab-rate income after deductions, plus a deduction breakdown."""
    gross = (p.salary - min(p.salary, R.STD_DEDUCTION[p.regime])) + p.other_income + p.savings_interest
    ded = {"std_deduction": min(p.salary, R.STD_DEDUCTION[p.regime]), "80C": 0.0, "80TTA": 0.0, "80TTB": 0.0}
    if p.regime == "old":
        ded["80C"] = min(p.used_80c, R.LIMIT_80C)
        if p.age >= 60:
            ded["80TTB"] = min(p.savings_interest + p.fd_interest, R.LIMIT_80TTB)
        else:
            ded["80TTA"] = min(p.savings_interest, R.LIMIT_80TTA)
    income = max(0.0, gross - ded["80C"] - ded["80TTA"] - ded["80TTB"])
    return income, ded


def _base_tax(slab_income: float, special: float, p: Person) -> tuple[float, float, float]:
    slabs = R.NEW_SLABS if p.regime == "new" else R.OLD_SLABS[_age_band(p.age)]
    slab_tax = _slab_tax(slab_income, slabs)
    ltcg_taxable = max(0.0, p.ltcg_equity - R.LTCG_EXEMPT)
    special_tax = ltcg_taxable * R.LTCG_RATE + p.stcg_equity * R.STCG_RATE
    total_income = slab_income + special
    limit, max_rebate = R.REBATE[p.regime]
    rebate = 0.0
    if total_income <= limit:
        rebate = min(slab_tax, max_rebate)
    elif p.regime == "new" and slab_income + special - limit < slab_tax:
        # marginal relief: tax may not exceed the income above the rebate limit
        rebate = slab_tax - max(0.0, total_income - limit)
    return slab_tax - rebate, special_tax, rebate


def _surcharge_rate(income: float, regime: str) -> float:
    for threshold, rate in R.SURCHARGE:
        if income > threshold:
            return min(rate, R.NEW_REGIME_SURCHARGE_CAP) if regime == "new" else rate
    return 0.0


def compute_tax(p: Person) -> dict:
    slab_income, ded = taxable_slab_income(p)
    special = p.ltcg_equity + p.stcg_equity
    total_income = slab_income + special
    slab_tax, special_tax, rebate = _base_tax(slab_income, special, p)
    rate = _surcharge_rate(total_income, p.regime)
    surcharge = slab_tax * rate + special_tax * min(rate, R.SPECIAL_RATE_SURCHARGE_CAP)
    if rate > 0:
        # marginal relief: tax+surcharge may exceed the liability at the threshold just
        # crossed by at most the income above that threshold (slab income reduced first)
        threshold = max(t for t, _ in R.SURCHARGE if total_income > t)
        excess = total_income - threshold
        p_t = replace(p, other_income=max(0.0, p.other_income - excess))
        s_t, sp_t, _ = _base_tax(max(0.0, slab_income - excess), special, p_t)
        r_t = _surcharge_rate(threshold, p.regime)
        at_t = s_t * (1 + r_t) + sp_t * (1 + min(r_t, R.SPECIAL_RATE_SURCHARGE_CAP))
        surcharge = min(surcharge, max(0.0, at_t + excess - slab_tax - special_tax))
    cess = (slab_tax + special_tax + surcharge) * R.CESS
    total = round(slab_tax + special_tax + surcharge + cess)
    return {
        "regime": p.regime, "taxable_income": round(total_income), "slab_tax": round(slab_tax),
        "special_rate_tax": round(special_tax), "rebate_87a": round(rebate), "surcharge": round(surcharge),
        "cess": round(cess), "total_tax": total, "deductions": {k: round(v) for k, v in ded.items()},
    }


def _without_fd(p: Person, amount_interest: float) -> Person:
    return replace(p, other_income=max(0.0, p.other_income - amount_interest),
                   fd_interest=max(0.0, p.fd_interest - amount_interest))


@dataclass
class ScenarioResult:
    option: str
    annual_interest: float
    tax_before: float
    tax_after: float
    saving: float
    kind: str                       # "saving" | "deferral" | "none"
    assumptions: list[str] = field(default_factory=list)
    citations: list[str] = field(default_factory=list)
    detail: dict = field(default_factory=dict)

    def ledger(self) -> dict[str, float]:
        """Every number the answer is allowed to state."""
        base = {"annual_interest": self.annual_interest, "tax_before": self.tax_before,
                "tax_after": self.tax_after, "saving": self.saving}
        base.update({k: v for k, v in self.detail.items() if isinstance(v, (int, float))})
        return {k: round(v) for k, v in base.items()}


def move_fd(holder: Person, principal: float, rate_pct: float, option: str,
            recipient: Person | None = None, fy_interest: float | None = None) -> ScenarioResult:
    """Tax effect for one financial year of moving an FD of `principal` at `rate_pct`% p.a.
    fy_interest: interest actually accruing this FY (from AA dates); defaults to a full year."""
    interest = float(fy_interest) if fy_interest is not None else principal * rate_pct / 100
    # Ensure the FD interest is counted in the holder's baseline
    holder_b = holder if holder.fd_interest >= interest else replace(
        holder, other_income=holder.other_income + (interest - holder.fd_interest), fd_interest=interest)
    before = compute_tax(holder_b)["total_tax"]
    cites, assumptions = ["slabs_" + holder.regime, "cess"], [
        f"FD interest of {interest:,.0f} per year is taxed at slab rate in the holder's hands today",
        "One financial year is compared; returns of the new option are assumed equal to the FD rate"]

    if option == "tax_saver_fd":
        cites.append("s80c")
        if holder.regime == "new":
            return ScenarioResult(option, interest, before, before, 0, "none", assumptions + [
                "The new regime does not allow the 80C deduction"], cites)
        headroom = max(0.0, R.LIMIT_80C - holder.used_80c)
        eligible = min(principal, headroom)
        after = compute_tax(replace(holder_b, used_80c=holder.used_80c + eligible))["total_tax"]
        return ScenarioResult(option, interest, before, after, before - after, "saving" if before > after else "none",
                              assumptions + ["Tax-saver FD has a 5-year lock-in; its interest stays taxable"], cites,
                              {"80c_headroom": headroom, "80c_used_by_move": eligible})

    if option == "debt_mf":
        cites.append("debt_mf")
        after = compute_tax(_without_fd(holder_b, interest))["total_tax"]
        return ScenarioResult(option, interest, before, after, 0, "deferral", assumptions + [
            "Debt MF gains are taxed at slab rate on redemption: no rate saving, only deferral while unredeemed"],
            cites, {"tax_deferred": before - after})

    if option == "arbitrage_fund":
        cites += ["ltcg_112a"]
        p = _without_fd(holder_b, interest)
        after = compute_tax(replace(p, ltcg_equity=holder.ltcg_equity + interest))["total_tax"]
        return ScenarioResult(option, interest, before, after, before - after, "saving" if before > after else "none",
                              assumptions + ["Held over 12 months so gains are LTCG under s.112A",
                                             "Arbitrage-fund returns vary and are not guaranteed like an FD"], cites)

    if option == "gift_to_family":
        if recipient is None:
            raise ValueError("recipient required")
        cites += ["clubbing", "gift_56", "slabs_" + recipient.regime]
        rel = recipient.relation.lower()
        if rel in R.CLUBBED_RELATIONS:
            return ScenarioResult(option, interest, before, before, 0, "none", assumptions + [
                f"Income from an FD gifted to a {rel} is clubbed back with the giver, so tax does not change"], cites)
        r_before = compute_tax(recipient)["total_tax"]
        r_after_p = replace(recipient, other_income=recipient.other_income + interest,
                            fd_interest=recipient.fd_interest + interest)
        if recipient.age >= 60 and recipient.regime == "old":
            cites.append("s80ttb")
        r_after = compute_tax(r_after_p)["total_tax"]
        h_after = compute_tax(_without_fd(holder_b, interest))["total_tax"]
        fam_before, fam_after = before + r_before, h_after + r_after
        return ScenarioResult(option, interest, fam_before, fam_after, fam_before - fam_after,
                              "saving" if fam_before > fam_after else "none", assumptions + [
                                  f"The FD is gifted outright to {recipient.name} ({rel}); the money legally becomes theirs",
                                  "Family tax = holder tax + recipient tax"], cites,
                              {"holder_tax_after": h_after, "recipient_tax_before": r_before,
                               "recipient_tax_after": r_after})
    raise ValueError(f"unknown option {option}")
