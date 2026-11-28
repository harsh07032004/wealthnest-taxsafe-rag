"""Answer pipeline: parse -> resolve slots from the family profile -> clarify if needed
-> calculate -> retrieve rule cards -> compose -> verify every number -> answer."""
from __future__ import annotations

from dataclasses import replace

from . import rules as R
from .engine import Person, move_fd
from .knowledge import CARDS, INDEX, SOURCE_OF
from .parser import parse
from .verifier import verify_strict

LABEL = {"tax_saver_fd": "5-year tax-saver FD (80C)", "debt_mf": "debt mutual fund",
         "arbitrage_fund": "arbitrage fund (equity taxation)", "gift_to_family": "gift to a family member"}
CARD_BY_ID = {c["id"]: c for c in CARDS}


def inr(x: float) -> str:
    """Indian digit grouping: 1234567 -> 12,34,567"""
    n = int(round(abs(x)))
    s = str(n)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts + [tail])
    return ("-" if x < 0 else "") + "₹" + s


def _person(m: dict) -> Person:
    fields = {k: m[k] for k in ("name", "age", "regime", "salary", "other_income", "savings_interest",
                                 "fd_interest", "used_80c", "ltcg_equity", "stcg_equity", "relation") if k in m}
    return Person(**fields)


def _clarify(missing: list[str], slots: dict) -> dict:
    ask = {"regime": "Are you on the new or the old tax regime?",
           "income": "What is your total annual income apart from this FD (salary and other income)?",
           "principal": "How much is in the FD you want to move?",
           "rate": "What interest rate does this FD earn?",
           "which_fd": "You have more than one FD. Which one do you mean?",
           "recipient": "What is that family member's age, regime and annual income?"}
    return {"type": "clarify", "answer": " ".join(ask[m] for m in missing), "missing": missing,
            "verified": True, "numbers": {}, "citations": []}


def answer(question: str, profile: dict | None = None, composer=None) -> dict:
    parsed = parse(question)
    intent, slots = parsed["intent"], parsed["slots"]
    trace = {"intent": intent, "slots": slots}

    if intent == "out_of_scope":
        return {"type": "refuse", "verified": True, "numbers": {}, "citations": [], "trace": trace,
                "answer": "I can only explain tax on your family's holdings using your WealthNest data. "
                          "I can't recommend specific products or predict markets; please talk to your advisor."}

    retrieved = INDEX.search(question + " " + expand_query(slots), k=4 if "option" in slots else 6)
    if intent == "general_tax_info":
        cards = retrieved[:2]
        text = " ".join(c["text"] for c in cards) or "I couldn't find a rule for that in my tax library."
        return {"type": "info", "answer": text, "verified": True, "numbers": {},
                "citations": [SOURCE_OF[c["id"]] for c in cards], "trace": trace}

    family = (profile or {}).get("family", [])
    me = next((m for m in family if m.get("relation") == "self"), None)
    missing = []
    holder = _person(me) if me else None
    if holder is None:
        if "regime" not in slots:
            missing.append("regime")
        if "income" not in slots:
            missing.append("income")
        if not missing:
            holder = Person("You", age=slots.get("age", 30), regime=slots["regime"], other_income=slots["income"])
    elif "regime" in slots:
        holder = replace(holder, regime=slots["regime"])

    principal, rate, fy_interest, fd_meta = slots.get("principal"), slots.get("rate"), None, None
    fds = [f for f in (profile or {}).get("fds", []) if me and f["owner"] == me["id"]]
    if principal is None or rate is None:
        match = [f for f in fds if principal is None or abs(f["principal"] - principal) < 1]
        if len(match) == 1:
            principal = principal or match[0]["principal"]
            rate = rate or match[0]["rate"]
            fy_interest, fd_meta = match[0].get("fy_interest"), match[0]
        elif len(match) > 1:
            missing.append("which_fd")
        else:
            if principal is None:
                missing.append("principal")
            if rate is None:
                missing.append("rate")

    options = [slots["option"]] if "option" in slots else ["tax_saver_fd", "debt_mf", "arbitrage_fund"]
    recipients = []
    if "gift_to_family" in options:
        rel = slots.get("relation", "")
        rel_alias = {"mother": "parent", "father": "parent", "parent": "parent", "wife": "spouse",
                     "husband": "spouse", "spouse": "spouse"}.get(rel, rel)
        want_gender = {"mother": "female", "father": "male", "wife": "female", "husband": "male"}.get(rel)
        cand = [m for m in family if m.get("relation") in (rel, rel_alias)
                and (want_gender is None or m.get("gender", want_gender) == want_gender)]
        if cand:
            recipients = [_person(cand[0])]
        elif rel in R.CLUBBED_RELATIONS or rel_alias == "spouse":
            recipients = [Person("your " + rel, relation=rel)]
        else:
            missing.append("recipient")
    elif "option" not in slots:
        for m in family:
            if m.get("relation") not in ("self",) and m.get("relation") not in R.CLUBBED_RELATIONS and m.get("relation") != "spouse":
                options.append("gift_to_family")
                recipients.append(_person(m))
                break
    if missing:
        out = _clarify(missing, slots)
        out["trace"] = trace
        return out

    results = []
    for opt in options:
        if opt == "gift_to_family":
            results.append(move_fd(holder, principal, rate, opt, recipients[0], fy_interest=fy_interest))
        else:
            results.append(move_fd(holder, principal, rate, opt, fy_interest=fy_interest))

    cited_ids = sorted({c for r in results for c in r.citations})
    cards = [CARD_BY_ID[c] for c in cited_ids if c in CARD_BY_ID]
    ledger = {"principal": principal, "rate": rate}
    for r in results:
        ledger.update({f"{r.option}.{k}": v for k, v in r.ledger().items()})

    text = compose_template(results, principal, rate, holder, fd_meta)
    if composer is not None:
        try:
            draft = composer(question, results, principal, rate, holder)
            if verify_strict(draft, ledger, slots["user_numbers"])["ok"]:
                text = draft
            else:
                trace["llm_draft_rejected"] = True
        except Exception as e:  # LLM is optional; template is the safe fallback
            trace["llm_error"] = str(e)
    check = verify_strict(text, ledger, slots["user_numbers"])
    if not check["ok"]:  # never ship an ungrounded number
        return {"type": "blocked", "answer": "I couldn't verify every number in this answer, so I'm not showing "
                "it. Please ask your WealthNest advisor.", "verified": False, "numbers": ledger,
                "citations": [], "trace": {**trace, "unsupported": check["unsupported"]}}
    best = max(results, key=lambda r: r.saving)
    return {"type": "answer", "answer": text, "verified": True, "numbers": ledger,
            "citations": [SOURCE_OF.get(c, R.SOURCES.get(c, c)) for c in cited_ids],
            "best_option": best.option if best.saving > 0 else None,
            "retrieved": [c["id"] for c in retrieved], "required_cards": cited_ids,
            "decision_cards": [c for c in cited_ids if c not in ALWAYS_ATTACHED], "trace": trace}


ALWAYS_ATTACHED = {"cess", "slabs_new", "slabs_old"}  # chosen from the profile, not the query

EXPANSION = {
    "tax_saver_fd": "section 80C tax-saver 5-year fixed deposit deduction limit",
    "debt_mf": "debt mutual fund slab rate redemption no indexation",
    "arbitrage_fund": "arbitrage equity fund LTCG 112A exemption",
    "gift_to_family": "gift clubbing spouse minor child relative parents senior 80TTB",
}


def expand_query(slots: dict) -> str:
    """Intent-aware query rewriting: user words rarely name the rule that decides the answer."""
    terms = ["fixed deposit FD interest taxed slab"]
    terms.append(EXPANSION.get(slots.get("option"), " ".join(EXPANSION.values())))
    if slots.get("regime"):
        terms.append(f"{slots['regime']} regime slabs")
    return " ".join(terms)


def _line(r, holder) -> tuple[str, str]:
    """(headline fragment, detail bullet) for one option, in plain language."""
    if r.option == "tax_saver_fd":
        if holder.regime == "new":
            return "", "Tax-saver FD: saves ₹0. The new regime doesn't allow the 80C deduction."
        if r.saving > 0:
            return (f"a 5-year tax-saver FD saves {inr(r.saving)}",
                    f"Tax-saver FD: through 80C your tax goes from {inr(r.tax_before)} to {inr(r.tax_after)}, "
                    f"saving {inr(r.saving)}. The money is locked for 5 years and the interest is still taxed.")
        return "", "Tax-saver FD: saves ₹0. Your 80C limit is already used up."
    if r.option == "debt_mf":
        d = r.detail.get("tax_deferred", 0)
        if d > 0:
            return "", (f"Debt fund: saves ₹0. Since April 2023 debt-fund gains are taxed at your slab rate too. "
                        f"You'd only pay the {inr(d)} later, when you redeem.")
        return "", "Debt fund: saves ₹0, and there is no tax to postpone either. Your income is already below the taxable limit."
    if r.option == "arbitrage_fund":
        if r.saving > 0:
            return (f"an arbitrage fund saves about {inr(r.saving)}",
                    f"Arbitrage fund: held for over a year, your tax goes from {inr(r.tax_before)} to {inr(r.tax_after)}, saving "
                    f"{inr(r.saving)}, because the gain is then taxed as equity LTCG. Returns aren't fixed like an FD's.")
        return "", "Arbitrage fund: saves ₹0 for you this year."
    who = r.assumptions[-2].split("gifted outright to ")[-1].split(";")[0] if r.kind != "none" or r.saving else ""
    if r.kind == "none" and not who:
        return "", ("Gifting it to your spouse or a minor child: saves ₹0. The interest is added back to your "
                    "income under the clubbing rules.")
    if r.saving > 0:
        return (f"gifting it to {who.split(' (')[0]} cuts family tax by {inr(r.saving)}",
                f"Gift to {who}: family tax goes from {inr(r.tax_before)} to {inr(r.tax_after)}, saving "
                f"{inr(r.saving)}. Only do this if you mean it: the money legally becomes theirs.")
    return "", f"Gift to {who}: saves ₹0 for the family."


def compose_template(results, principal, rate, holder, fd_meta=None) -> str:
    parts = [(_line(r, holder), r) for r in sorted(results, key=lambda r: -r.saving)]
    wins = [h for (h, _), _ in parts if h]
    single = len(results) == 1
    if wins:
        text = ", and ".join(wins) + " this year."
        head = "Short answer: " + ("yes, " + text if single else text[0].upper() + text[1:])
    elif single and results[0].option == "debt_mf" and results[0].detail.get("tax_deferred", 0) > 0:
        head = ("Short answer: no. A debt fund won't lower your tax. It only postpones about "
                f"{inr(results[0].detail['tax_deferred'])} until you redeem.")
    else:
        head = ("Short answer: no, this doesn't lower your tax this year." if single
                else "Short answer: none of these moves lowers your tax this year.")
    if fd_meta and fd_meta.get("opened"):
        from datetime import date
        opened = date.fromisoformat(fd_meta["opened"]).strftime("%B %Y")
        para = (f"Your {inr(principal)} FD at {rate:g}% was opened in {opened}, so only "
                f"{inr(results[0].annual_interest)} of its interest falls in this financial year. That is what gets "
                f"taxed, at your slab rate under the {holder.regime} regime.")
    else:
        para = (f"Your {inr(principal)} FD at {rate:g}% adds {inr(results[0].annual_interest)} of interest to this "
                f"year's income, taxed at your slab rate under the {holder.regime} regime.")
    body = [head, "", para]
    if not (single and not wins):  # a one-line "no" already says everything
        body += ["- " + d for (_, d), _ in parts]
    body.append(f"Worked out by WealthNest's tax calculator (rules {R.RULESET_VERSION}), not estimated by the AI. "
                "It compares one financial year and assumes the new option earns what the FD does.")
    return "\n".join(body)
