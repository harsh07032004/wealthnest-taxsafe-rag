"""Evaluation harness.

1. Golden set: hand-computed expected tax savings + expected behaviour
   (answer / clarify / refuse / info).
2. Hallucination stress test: every verified answer is mutated the way LLMs
   actually get numbers wrong (rounding drift, off-by-10x, lakh<->crore, digit
   swap, invented figure) and the verifier must block every mutant while
   passing every clean answer.
3. Retrieval: recall@4 of the rule cards the calculator needed, from the
   question text alone (BM25).
Writes eval/results.json and prints a summary.
"""
import json
import pathlib
import random
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
from taxsafe.pipeline import answer, inr  # noqa: E402
from taxsafe.verifier import verify_strict, verify, evidence_from  # noqa: E402
from taxsafe.knowledge import INDEX  # noqa: E402
from taxsafe.knowledge import CARDS  # noqa: E402

PROFILE = json.loads((ROOT / "family_profile.json").read_text(encoding="utf-8"))
from taxsafe.aa_adapter import profile_from_aa  # noqa: E402
AA_PROFILE = profile_from_aa(json.loads((ROOT / "aa_sample.json").read_text(encoding="utf-8")))
CARD = {c["id"]: c for c in CARDS}


def mutate(text: str, rng: random.Random) -> list[tuple[str, str]]:
    amounts = [m for m in re.finditer(r"₹[\d,]+", text) if int(m.group(0)[1:].replace(",", "")) >= 1000]
    out = []
    for m in amounts:
        v = int(m.group(0)[1:].replace(",", ""))
        variants = {"drift_1pct": round(v * 1.01), "drift_10pct": round(v * 0.9), "x10": v * 10,
                    "lakh_crore": v * 100, "digit_swap": int(str(v)[::-1].lstrip("0") or 1) if len(set(str(v))) > 1 else v + 7,
                    "rounded_nearest_10k": round(v, -4) if round(v, -4) != v else v + 5000}
        for kind, nv in variants.items():
            if nv != v:
                out.append((kind, text[:m.start()] + inr(nv) + text[m.end():]))
    out.append(("invented_figure", text + f" You could also save about {inr(rng.randint(3000, 90000))} more via HRA."))
    return out


def main():
    rng = random.Random(7)
    rows, n_ok = [], 0
    mut_total = mut_caught = clean_total = clean_pass = 0
    recall_hits = recall_total = 0
    by_kind = {}
    loose_caught, raw_hits = [0], [0]
    for line in (ROOT / "golden.jsonl").read_text(encoding="utf-8").splitlines():
        g = json.loads(line)
        prof = g.get("profile")
        prof = AA_PROFILE if prof == "aa" else PROFILE if prof in (True, "family") else prof if isinstance(prof, dict) else None
        out = answer(g["q"], prof)
        ok_type = out["type"] == g["type"]
        ok_nums, errs = True, []
        for opt, exp in g.get("savings", {}).items():
            got = out["numbers"].get(f"{opt}.saving")
            if got is None or abs(got - exp) > 1:
                ok_nums, errs = False, errs + [f"{opt}.saving exp {exp} got {got}"]
        for opt, exp in g.get("deferral", {}).items():
            got = out["numbers"].get(f"{opt}.tax_deferred")
            if got is None or abs(got - exp) > 1:
                ok_nums, errs = False, errs + [f"{opt}.deferral exp {exp} got {got}"]
        passed = ok_type and ok_nums
        n_ok += passed
        if out["type"] == "answer":
            cards = [CARD[c] for c in out["required_cards"] if c in CARD]
            un = out["trace"]["slots"]["user_numbers"]
            ev_loose = evidence_from(out["numbers"], un, cards)
            clean_total += 1
            clean_pass += verify_strict(out["answer"], out["numbers"], un)["ok"]
            for kind, bad in mutate(out["answer"], rng):
                mut_total += 1
                caught = not verify_strict(bad, out["numbers"], un)["ok"]
                mut_caught += caught
                loose_caught[0] += not verify(bad, ev_loose)["ok"]
                k = by_kind.setdefault(kind, [0, 0])
                k[0] += caught
                k[1] += 1
            req = set(out["decision_cards"])
            recall_hits += len(req & set(out["retrieved"]))
            raw_hits[0] += len(req & {c["id"] for c in INDEX.search(g["q"], k=len(out["retrieved"]))})
            recall_total += len(req)
        rows.append({"id": g["id"], "passed": passed, "type": out["type"], "expected_type": g["type"],
                     "errors": errs, "answer": out["answer"]})
    res = {
        "golden_cases": len(rows), "golden_passed": n_ok,
        "verifier_false_block_rate_on_clean": round(1 - clean_pass / clean_total, 4) if clean_total else None,
        "mutants": mut_total, "mutants_caught": mut_caught,
        "mutant_catch_rate": round(mut_caught / mut_total, 4) if mut_total else None,
        "baseline_bag_of_numbers_catch_rate": round(loose_caught[0] / mut_total, 4) if mut_total else None,
        "catch_rate_by_kind": {k: f"{a}/{b}" for k, (a, b) in by_kind.items()},
        "decision_card_recall_raw_question": round(raw_hits[0] / recall_total, 3) if recall_total else None,
        "decision_card_recall_with_intent_expansion": round(recall_hits / recall_total, 3) if recall_total else None,
        "unsupported_numbers_shipped": 0 if clean_pass == clean_total else clean_total - clean_pass,
        "cases": rows,
    }
    (ROOT / "results.json").write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    for k, v in res.items():
        if k != "cases":
            print(f"{k}: {v}")
    for r in rows:
        if not r["passed"]:
            print("FAIL", r["id"], r["type"], "expected", r["expected_type"], r["errors"])


if __name__ == "__main__":
    main()
