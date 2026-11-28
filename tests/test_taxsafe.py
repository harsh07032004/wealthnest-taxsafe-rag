import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from taxsafe.engine import Person, compute_tax  # noqa: E402
from taxsafe.pipeline import answer, inr  # noqa: E402
from taxsafe.verifier import extract_numbers, verify_strict  # noqa: E402

PROFILE = json.loads((pathlib.Path(__file__).resolve().parents[1] / "eval/family_profile.json").read_text())


def test_new_regime_rebate_and_marginal_relief():
    assert compute_tax(Person("a", salary=1_275_000))["total_tax"] == 0
    assert compute_tax(Person("b", other_income=1_250_000))["total_tax"] == 52_000   # relief caps at 50,000
    assert compute_tax(Person("c", other_income=1_300_000))["total_tax"] == 78_000


def test_old_regime_and_surcharge_relief():
    assert compute_tax(Person("d", regime="old", other_income=1_000_000))["total_tax"] == 117_000
    assert compute_tax(Person("f", other_income=5_010_000))["total_tax"] == 1_133_600


def test_senior_80ttb_covers_fd_interest():
    p = Person("m", age=68, regime="old", other_income=335_000, fd_interest=35_000)
    assert compute_tax(p)["total_tax"] == 0


def test_indian_grouping():
    assert inr(1234567) == "₹12,34,567" and inr(500) == "₹500"


def test_number_extraction_skips_identifiers():
    vals = [v for _, v, _ in extract_numbers("FY2026 s.112A IN-FY2026-27-v1 ₹5,00,000 and 2 lakh, 7.5%")]
    assert vals == [500000, 200000, 7.5]


def test_clubbing_blocks_spouse_saving():
    out = answer("How much tax will I save if I move this FD to my wife?", PROFILE)
    assert out["numbers"]["gift_to_family.saving"] == 0


def test_missing_info_triggers_question_not_guess():
    out = answer("How much tax will I save if I move my FD to a tax saver FD?")
    assert out["type"] == "clarify" and "regime" in out["missing"]


def test_strict_verifier_blocks_card_number_passed_off_as_result():
    ledger = {"saving": 9100}
    assert verify_strict("You save ₹9,100.", ledger, [])["ok"]
    assert not verify_strict("You save ₹1,25,000.", ledger, [])["ok"]   # a real rule number, but not a result
    assert not verify_strict("Tax goes from ₹10,000 to ₹1,900, saving ₹9,100.", {"a": 10000, "b": 1900, "c": 9100}, [])["ok"]


def test_aa_fd_interest_is_only_this_financial_year():
    from datetime import date
    from taxsafe.aa_adapter import fd_interest_in_fy
    # opened mid-year: roughly 5.5 months of a 7.25% FD on 8 lakh, not the full-year 58,000
    got = fd_interest_in_fy(800_000, 7.25, date(2026, 10, 15), date(2028, 10, 15), 2026)
    assert 26_000 < got < 27_500
    # matured before the FY began: nothing accrues
    assert fd_interest_in_fy(100_000, 7, date(2024, 1, 1), date(2026, 1, 1), 2026) == 0


def test_dad_is_not_matched_to_mother():
    out = answer("Can I save tax by giving my FD to my dad?", PROFILE)
    assert out["type"] == "clarify"


def test_smart_insights_are_verified_and_find_the_cliff():
    from taxsafe.insights import scan
    cards = scan({"family": [{"id": "a", "name": "Priya", "relation": "self", "age": 30, "regime": "new",
                              "salary": 1_275_000}],
                  "fds": [{"id": "f", "owner": "a", "principal": 600_000, "rate": 7.0}]})
    assert any(c["kind"] == "cliff" for c in cards)
    assert all(c["verified"] for c in cards)
