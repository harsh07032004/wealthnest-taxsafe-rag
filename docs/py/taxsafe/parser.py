"""Question -> intent + slots. Rule-based so it runs offline and is testable;
an LLM parser can be swapped in behind the same output shape."""
from __future__ import annotations

import re

from .verifier import _NUM, extract_numbers

OPTION_WORDS = {
    "tax_saver_fd": ["tax saver", "tax-saver", "taxsaver", "80c", "5 year fd", "5-year fd"],
    "debt_mf": ["debt fund", "debt mutual", "debt mf", "liquid fund", "bond fund"],
    "arbitrage_fund": ["arbitrage", "equity fund", "equity savings"],
}
RELATIONS = ["minor son", "minor daughter", "minor child", "adult child", "mother", "father", "parent", "parents",
             "wife", "husband", "spouse", "son", "daughter", "brother", "sister", "sibling", "mom", "dad"]
ALIASES = {"mom": "mother", "dad": "father", "parents": "parent"}
OUT_OF_SCOPE = ["which stock", "buy shares", "crypto", "best fund", "guarantee", "will market", "will the market",
                "market go", "nifty", "sensex"]


def parse(q: str) -> dict:
    t = q.lower()
    slots: dict = {"user_numbers": [v for _, v, _ in extract_numbers(q)]}
    if any(w in t for w in OUT_OF_SCOPE):
        return {"intent": "out_of_scope", "slots": slots}
    is_tax = any(w in t for w in ["tax", "save", "saving", "section", "80c", "80tt", "deduction", "regime", "itr", "bach"])
    is_fd = "fd" in t.split() or "fixed deposit" in t or " fd" in t
    # includes common Hinglish verbs: "bachega" (will save), "daalu" (put in)
    is_move = any(w in t for w in ["move", "shift", "switch", "gift", "giving", "give", "transfer", "save", "saving",
                                   "instead", "bach", "daal"])
    if not (is_tax and is_fd and is_move):
        return {"intent": "general_tax_info" if is_tax else "out_of_scope", "slots": slots}

    for opt, words in OPTION_WORDS.items():
        if any(w in t for w in words):
            slots["option"] = opt
    for rel in RELATIONS:
        if re.search(rf"\b{rel}\b", t):
            slots["option"] = "gift_to_family"
            slots["relation"] = ALIASES.get(rel, rel)
            break
    if "new regime" in t:
        slots["regime"] = "new"
    elif "old regime" in t:
        slots["regime"] = "old"

    for m_ in _NUM.finditer(q):
        raw, v, pct = extract_numbers(m_.group(0))[0]
        ctx = t[max(0, m_.start() - 15): m_.end() + 12]
        if pct:
            if "bracket" in ctx or "slab" in ctx:
                slots["bracket_pct"] = v
            elif "rate" not in slots:
                slots["rate"] = v
        elif v >= 10_000:
            if any(w in ctx for w in ["income", "salary", "earn", "ctc"]):
                slots["income"] = v
            elif "principal" not in slots:
                slots["principal"] = v
        m = re.search(r"\b(?:i am|i'm|age|aged)\s*(\d{2})\b", t)
        if m:
            slots["age"] = int(m.group(1))
    return {"intent": "fd_move_tax_saving", "slots": slots}
