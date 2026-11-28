"""Versioned Indian income-tax rules used by the calculator.

Rules are *data*, not prompt text: the LLM never sees a rate it could misquote,
and a Budget change is a reviewed diff to this file (with an effective date),
not a re-prompt. Every value carries the source it was taken from.

Values: Finance Act 2025 rates, carried into FY 2026-27 under the Income-tax
Act, 2025 (in force from 1 Apr 2026). Section numbers below are the familiar
1961-Act references; the 2025 Act renumbers them but keeps the substance.
VERIFY against the current Finance Act before production use.
"""

RULESET_VERSION = "IN-FY2026-27-v1"
EFFECTIVE_FROM = "2026-04-01"

SOURCES = {
    "slabs_new": "Finance Act 2025, s.115BAC(1A) new-regime slabs",
    "slabs_old": "Income-tax Act 1961, First Schedule Part III (old regime)",
    "rebate_87a": "s.87A rebate (new regime: income <= 12,00,000, max 60,000; old: <= 5,00,000, max 12,500)",
    "std_ded": "s.16(ia) standard deduction (75,000 new / 50,000 old)",
    "s80c": "s.80C deduction limit 1,50,000 (old regime only); 5-year tax-saver FD qualifies",
    "s80tta": "s.80TTA savings-account interest, max 10,000 (old regime, non-senior; NOT FD interest)",
    "s80ttb": "s.80TTB deposit interest incl. FD, max 50,000 (old regime, resident senior 60+)",
    "debt_mf": "s.50AA: debt MF units bought on/after 1 Apr 2023 taxed at slab rate, no indexation",
    "ltcg_112a": "s.112A LTCG on equity-oriented funds: 12.5% above 1,25,000 exemption",
    "stcg_111a": "s.111A STCG on equity-oriented funds: 20%",
    "clubbing": "s.64(1)(iv) spouse and s.64(1A) minor child: income from gifted assets is clubbed with the donor",
    "gift_56": "s.56(2)(x) proviso: gifts from a 'relative' are not taxable in the recipient's hands",
    "cess": "Health and Education Cess 4% on tax plus surcharge",
    "surcharge": "Surcharge 10% (>50L), 15% (>1Cr), 25% (>2Cr), 37% (>5Cr, old regime only); 15% cap on 111A/112A",
}

NEW_SLABS = [(400_000, 0.00), (800_000, 0.05), (1_200_000, 0.10), (1_600_000, 0.15),
             (2_000_000, 0.20), (2_400_000, 0.25), (float("inf"), 0.30)]

OLD_SLABS = {
    "below60": [(250_000, 0.0), (500_000, 0.05), (1_000_000, 0.20), (float("inf"), 0.30)],
    "60to80": [(300_000, 0.0), (500_000, 0.05), (1_000_000, 0.20), (float("inf"), 0.30)],
    "80plus": [(500_000, 0.0), (1_000_000, 0.20), (float("inf"), 0.30)],
}

REBATE = {"new": (1_200_000, 60_000), "old": (500_000, 12_500)}
STD_DEDUCTION = {"new": 75_000, "old": 50_000}
LIMIT_80C = 150_000
LIMIT_80TTA = 10_000
LIMIT_80TTB = 50_000
LTCG_RATE, LTCG_EXEMPT = 0.125, 125_000
STCG_RATE = 0.20
CESS = 0.04
SURCHARGE = [(50_000_000, 0.37), (20_000_000, 0.25), (10_000_000, 0.15), (5_000_000, 0.10)]
NEW_REGIME_SURCHARGE_CAP = 0.25
SPECIAL_RATE_SURCHARGE_CAP = 0.15

CLUBBED_RELATIONS = {"spouse", "wife", "husband", "minor child", "minor son", "minor daughter"}
NON_CLUBBED_RELATIONS = {"parent", "mother", "father", "adult child", "son", "daughter", "sibling", "brother", "sister"}
