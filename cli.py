"""Ask a question:  python cli.py "How much tax will I save if I move this FD?" --profile eval/family_profile.json
Add --llm to let an LLM phrase the answer (needs ANTHROPIC_API_KEY and TAXSAFE_LLM_MODEL); numbers stay calculator-owned."""
import argparse
import json
import sys

from taxsafe.pipeline import answer

sys.stdout.reconfigure(encoding="utf-8")
ap = argparse.ArgumentParser()
ap.add_argument("question")
ap.add_argument("--profile")
ap.add_argument("--llm", action="store_true")
ap.add_argument("--trace", action="store_true")
a = ap.parse_args()
profile = json.load(open(a.profile, encoding="utf-8")) if a.profile else None
composer = None
if a.llm:
    from taxsafe.llm import llm_composer
    composer = llm_composer()
out = answer(a.question, profile, composer)
print(f"[{out['type']}] verified={out['verified']}\n")
print(out["answer"])
if out.get("citations"):
    print("\nSources:\n- " + "\n- ".join(out["citations"]))
if a.trace:
    print("\nTrace:", json.dumps({k: out.get(k) for k in ("numbers", "trace", "retrieved")}, indent=2, ensure_ascii=False))
