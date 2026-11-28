"""Builds the GitHub Pages site into docs/.

Every number in the page text is computed here from the engine or read from
eval/results.json, so the site can't drift from the code.
"""
import json
import pathlib
import shutil
import sys

SITE = pathlib.Path(__file__).resolve().parent
ROOT = SITE.parent
DOCS = ROOT / "docs"
sys.path.insert(0, str(ROOT))

from taxsafe.aa_adapter import profile_from_aa  # noqa: E402
from taxsafe.engine import Person, move_fd  # noqa: E402
from taxsafe.pipeline import inr  # noqa: E402

R = json.loads((ROOT / "eval/results.json").read_text(encoding="utf-8"))
AA = profile_from_aa(json.loads((ROOT / "eval/aa_sample.json").read_text(encoding="utf-8")))

# worked examples shown on the page
cliff = move_fd(Person("x", other_income=1_200_000), 500_000, 7, "debt_mf")
cliff_tax = cliff.detail["tax_deferred"]
naive_cliff = round(35_000 * 0.10 * 1.04)
aa_fd = AA["fds"][0]
full_year = round(aa_fd["principal"] * aa_fd["rate"] / 100)

vals = {
    "CLIFF_TAX": inr(cliff_tax), "CLIFF_NAIVE": inr(naive_cliff), "CLIFF_INTEREST": inr(35_000),
    "AA_PRINCIPAL": inr(aa_fd["principal"]), "AA_RATE": f"{aa_fd['rate']:g}%", "AA_FY": inr(aa_fd["fy_interest"]),
    "AA_FULL": inr(full_year),
    "GOLDEN": f"{R['golden_passed']}/{R['golden_cases']}", "MUTANTS": str(R["mutants"]),
    "CATCH": f"{R['mutant_catch_rate'] * 100:.1f}%", "BASELINE": f"{R['baseline_bag_of_numbers_catch_rate'] * 100:.1f}%",
    "FALSE_BLOCK": f"{R['verifier_false_block_rate_on_clean'] * 100:.0f}%",
    "RECALL_RAW": f"{R['decision_card_recall_raw_question'] * 100:.0f}%",
    "RECALL_EXP": f"{R['decision_card_recall_with_intent_expansion'] * 100:.0f}%",
    "MISSES": str(R["mutants"] - R["mutants_caught"]),
}
kinds = {"drift_1pct": "Off by 1%", "drift_10pct": "Off by 10%", "x10": "Off by 10×", "lakh_crore": "Lakh read as crore",
         "digit_swap": "Digits reversed", "rounded_nearest_10k": "Rounded to ₹10,000", "invented_figure": "Extra number made up"}
vals["KIND_ROWS"] = "".join(f"<tr><td>{kinds[k]}</td><td>{v}</td></tr>" for k, v in R["catch_rate_by_kind"].items())

html = (SITE / "index.template.html").read_text(encoding="utf-8")
for k, v in vals.items():
    html = html.replace("{{" + k + "}}", v)
assert "{{" not in html, "unfilled placeholder"

DOCS.mkdir(exist_ok=True)
for child in DOCS.iterdir():  # clear contents, keep the folder (a local server may hold it open)
    shutil.rmtree(child) if child.is_dir() else child.unlink()
(DOCS / "py/taxsafe").mkdir(parents=True)
(DOCS / "data").mkdir()
(DOCS / "index.html").write_text(html, encoding="utf-8")
for f in ("style.css", "app.js"):
    shutil.copy(SITE / f, DOCS / f)
files = sorted(p.name for p in (ROOT / "taxsafe").glob("*.py") if p.name != "llm.py")
for f in files:
    shutil.copy(ROOT / "taxsafe" / f, DOCS / "py/taxsafe" / f)
(DOCS / "py/manifest.json").write_text(json.dumps(files))
for f in ("family_profile.json", "aa_sample.json", "results.json"):
    shutil.copy(ROOT / "eval" / f, DOCS / "data" / f)
shutil.copy(ROOT / "deck/TeamHarsh_Tech.pdf", DOCS / "TeamHarsh_Tech.pdf")
(DOCS / ".nojekyll").write_text("")
print("built", DOCS, "files:", files)
