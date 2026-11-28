"""Rule cards for retrieval, generated FROM rules.py so text and calculator can never disagree."""
import math
import re
from collections import Counter

from . import rules as R

_f = lambda n: f"{n:,.0f}".replace(",", ",")  # noqa: E731


def _cards() -> list[dict]:
    return [
        {"id": "slabs_new", "title": "New tax regime slabs (default regime)",
         "text": "New regime slab rates: up to 4,00,000 nil; 4-8 lakh 5%; 8-12 lakh 10%; 12-16 lakh 15%; "
                 "16-20 lakh 20%; 20-24 lakh 25%; above 24 lakh 30%. Rebate under 87A makes tax nil up to "
                 "12,00,000 of income (rebate up to 60,000). Deductions like 80C, 80TTA, 80TTB are not allowed. "
                 "Standard deduction for salary is 75,000."},
        {"id": "slabs_old", "title": "Old tax regime slabs",
         "text": "Old regime (below 60): up to 2,50,000 nil; 2.5-5 lakh 5%; 5-10 lakh 20%; above 10 lakh 30%. "
                 "Senior citizens 60-80: nil up to 3,00,000. 80 and above: nil up to 5,00,000. Rebate 87A up to "
                 "12,500 when income is up to 5,00,000. Standard deduction for salary 50,000. Allows 80C, 80TTA, 80TTB."},
        {"id": "s80c", "title": "Section 80C and the 5-year tax-saver FD",
         "text": "Section 80C allows a deduction of up to 1,50,000 a year under the old regime only. A 5-year "
                 "tax-saver fixed deposit qualifies, with a 5 year lock-in. Interest on the tax-saver FD is still "
                 "taxable every year at slab rate. PPF and ELSS also count toward the same 1,50,000 limit."},
        {"id": "s80tta", "title": "Section 80TTA savings interest",
         "text": "80TTA: deduction up to 10,000 on savings bank account interest for non-senior individuals in the "
                 "old regime. FD interest does NOT qualify for 80TTA."},
        {"id": "s80ttb", "title": "Section 80TTB senior citizen deposit interest",
         "text": "80TTB: resident senior citizens (60+) in the old regime may deduct up to 50,000 of interest on "
                 "deposits including fixed deposits and savings accounts. Not available in the new regime."},
        {"id": "fd_tax", "title": "How fixed deposit interest is taxed",
         "text": "FD interest is income from other sources, taxed every year on accrual at your slab rate, even if "
                 "it is reinvested or the FD has not matured. Banks deduct TDS but TDS is not the final tax."},
        {"id": "debt_mf", "title": "Debt mutual funds after April 2023",
         "text": "Debt mutual fund units bought on or after 1 April 2023 are taxed at slab rate on redemption with "
                 "no indexation (section 50AA). Moving an FD to a debt fund does not lower the tax rate; it only "
                 "defers tax until you redeem, because tax is due on sale rather than yearly accrual."},
        {"id": "ltcg_112a", "title": "Equity and arbitrage funds: LTCG and STCG",
         "text": "Equity-oriented funds, including arbitrage funds, held over 12 months: long-term gains taxed at "
                 "12.5% above an exemption of 1,25,000 a year (section 112A). Held 12 months or less: short-term "
                 "gains taxed at 20% (section 111A). Arbitrage fund returns are market-linked, not guaranteed."},
        {"id": "clubbing", "title": "Clubbing of income on gifts to spouse or minor child",
         "text": "If you gift money or an FD to your spouse or minor child, the interest it earns is clubbed with "
                 "your income (sections 64(1)(iv) and 64(1A)), so the family saves no tax. Gifts to adult "
                 "children or parents are not clubbed: the income is taxed in their hands."},
        {"id": "gift_56", "title": "Gifts from relatives are tax-free",
         "text": "Money gifted by a relative (parents, children, spouse, siblings) is not taxable for the receiver "
                 "under section 56(2)(x). The gifted money legally belongs to the receiver."},
        {"id": "cess", "title": "Health and Education Cess and surcharge",
         "text": "A 4% Health and Education Cess applies on income tax plus surcharge. Surcharge applies above "
                 "50 lakh income: 10%, 15% above 1 crore, 25% above 2 crore."},
    ]


CARDS = _cards()
SOURCE_OF = {c["id"]: R.SOURCES.get(c["id"], c["title"]) for c in CARDS}

_tok = lambda s: re.findall(r"[a-z0-9]+", s.lower())  # noqa: E731


class BM25:
    def __init__(self, docs: list[dict], k1: float = 1.5, b: float = 0.75):
        self.docs, self.k1, self.b = docs, k1, b
        self.toks = [_tok(d["title"] + " " + d["text"]) for d in docs]
        self.avg = sum(map(len, self.toks)) / len(self.toks)
        df = Counter(t for ts in self.toks for t in set(ts))
        n = len(docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def search(self, query: str, k: int = 4) -> list[dict]:
        q = _tok(query)
        scores = []
        for d, ts in zip(self.docs, self.toks):
            tf = Counter(ts)
            s = sum(self.idf.get(t, 0) * tf[t] * (self.k1 + 1) /
                    (tf[t] + self.k1 * (1 - self.b + self.b * len(ts) / self.avg)) for t in q)
            scores.append((s, d))
        return [d for s, d in sorted(scores, key=lambda x: -x[0])[:k] if s > 0]


INDEX = BM25(CARDS)
