"""Smart Insights: tax findings WealthNest can show without being asked.

Each insight is produced by the same engine and checked by the same verifier as a
chat answer, so a card on the home screen can never show a number the calculator
didn't produce.
"""
from __future__ import annotations

from dataclasses import replace

from . import rules as R
from .engine import compute_tax, move_fd
from .pipeline import _person, inr
from .verifier import verify_strict


def _fd_interest(fd: dict) -> float:
    return float(fd.get("fy_interest", fd["principal"] * fd["rate"] / 100))


def scan(profile: dict) -> list[dict]:
    family = profile.get("family", [])
    fds = profile.get("fds", [])
    out = []
    for m in family:
        p = _person(m)
        mine = [f for f in fds if f["owner"] == m["id"]]
        interest = sum(_fd_interest(f) for f in mine)
        pf = replace(p, other_income=p.other_income + interest, fd_interest=p.fd_interest + interest)

        # 1. Regime check: is the other regime cheaper for this person this year?
        now = compute_tax(pf)["total_tax"]
        other = "old" if p.regime == "new" else "new"
        alt = compute_tax(replace(pf, regime=other))["total_tax"]
        if now - alt >= 1000:
            ledger = {"now": now, "alt": alt, "diff": now - alt}
            out.append(_card(m, "regime", f"{m['name']} may be on the wrong tax regime",
                             f"On the {p.regime} regime {m['name']} pays {inr(now)} this year; the {other} regime "
                             f"would be {inr(alt)}. That's {inr(now - alt)} less, before any new investment.", ledger))

        # 2. Rebate cliff: FD interest pushing a new-regime earner just past the 12 lakh rebate
        if p.regime == "new" and interest > 0:
            without = compute_tax(p)["total_tax"]
            limit = R.REBATE["new"][0]
            if without == 0 and now > 0:
                ledger = {"interest": round(interest), "tax": now, "limit": limit}
                out.append(_card(m, "cliff", f"{m['name']}'s FD interest is crossing the rebate limit",
                                 f"Without FD interest {m['name']} pays no tax. The {inr(interest)} of FD interest "
                                 f"takes income past {inr(limit)} and creates {inr(now)} of tax"
                                 + (", more than the interest itself. " if now >= interest else ". ")
                                 + "Moving it to an option taxed on redemption avoids that this year.",
                                 ledger))

        # 3. Family placement: would this FD be taxed less in a parent's or adult child's hands?
        for fd in mine:
            for r_m in family:
                if r_m is m or r_m.get("relation") not in ("parent", "adult child"):
                    continue
                res = move_fd(p, fd["principal"], fd["rate"], "gift_to_family", _person(r_m),
                              fy_interest=fd.get("fy_interest"))
                if res.saving >= 1000:
                    ledger = res.ledger()
                    out.append(_card(m, "family", f"This FD would be taxed less in {r_m['name']}'s name",
                                     f"{m['name']}'s {inr(fd['principal'])} FD at {fd['rate']:g}% is taxed in the "
                                     f"{m['regime']} regime. In {r_m['name']}'s hands family tax goes from "
                                     f"{inr(res.tax_before)} to {inr(res.tax_after)}, saving {inr(res.saving)} a year. "
                                     f"It only works as a real gift: the money becomes {r_m['name']}'s.",
                                     {**ledger, "principal": fd["principal"], "rate": fd["rate"]}))
                    break
    return out


def _card(member, kind, title, body, ledger) -> dict:
    check = verify_strict(body, ledger, [])
    return {"member": member["name"], "kind": kind, "title": title, "body": body,
            "verified": check["ok"], "unsupported": check["unsupported"]}
