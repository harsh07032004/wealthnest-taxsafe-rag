# TaxSafe for WealthGPT

**Try it in the browser:** https://harsh07032004.github.io/wealthnest-taxsafe-rag/
**Deck:** [`deck/TeamHarsh_Tech.pdf`](deck/TeamHarsh_Tech.pdf)

My entry for the WealthNest National Case Study Challenge 2026, Track 2 (Product Engineering & AI), Sub-track C (AI), Problem 2: WealthGPT reliability.

> A user asks, "How much tax will I save if I move this FD into a debt fund?" Design a RAG and evaluation workflow so the answer uses the user's real data and doesn't make up numbers.

## The short version

For most people the honest answer to that question is **₹0**: since April 2023, debt-fund gains are taxed at slab rate. Getting the number right in general depends on several things:
- the tax regime;
- the ₹12 lakh rebate cliff;
- when the FD was opened (interest is taxed on accrual);
- who in the family holds it (clubbing rules, seniors' 80TTB).

That is arithmetic over rules, and it shouldn't be left to text prediction.

So in TaxSafe the language model writes sentences, **code produces every number**, and **a checker blocks any answer containing a number the code didn't produce.**

## How it works

1. **Read the question.** Extract the intent and details: amount, rate, regime, target, family relation. Common Hinglish works ("kitna tax bachega").
2. **Fill gaps from the family's data.**
   - An Account Aggregator adapter reads the term-deposit summary: principal, rate, dates and compounding.
   - It works out the interest that falls **inside this financial year**.
   - Incomes, regimes and ages come from the family profile.
   - Anything still missing is asked for, never assumed.
3. **Compute** with a plain, versioned tax engine. The rules live in `taxsafe/rules.py`, with a source and an effective date for every value. It covers:
   - old and new regime slabs (senior and super-senior included);
   - the 87A rebate with marginal relief;
   - surcharge with marginal relief, and cess;
   - 80C, 80TTA and 80TTB;
   - s.50AA debt funds and s.112A equity/arbitrage gains;
   - gifts within the family, with s.64 clubbing.
4. **Retrieve rule cards** for citations, using BM25 plus query expansion based on the intent. The cards are generated from the same rules file, so they can't disagree with the maths.
5. **Write the answer** from a template, or with an optional LLM that may only use `{{placeholders}}`. In placeholder mode the model never sees the family's amounts.
6. **Check** before showing:
   - every number must exist in the calculator's ledger or in the user's own message;
   - every "from A to B, saving C" must add up;
   - otherwise the answer is blocked and the safe version is shown.

The same engine and checker drive **Smart Insights**, proactive cards such as "FD interest is pushing Priya past the rebate limit" or "this FD would be taxed less in Kamala's name".

## Results

Run `python eval/run_eval.py`.

| | |
|---|---|
| Golden set (hand-worked; exact to ±₹1, or must ask / refuse / explain) | **28 / 28** |
| Deliberately broken answers blocked (547, seven kinds of number errors) | **99.3%** (simple "number appears in context" check: 89.2%) |
| Correct answers wrongly blocked | **0%** |
| Decision-rule recall from the question: plain → with query expansion | **78% → 96%** |

The golden set covers:
- the rebate cliff and surcharge relief;
- a 65-year-old on 80TTB;
- clubbing;
- two FDs with no hint which one is meant;
- a father who isn't in the profile;
- Hinglish;
- an FD that arrives through Account Aggregator.

Each case has its working written next to it in `eval/golden.jsonl`.

The few broken answers that slip through happen to equal another real figure in the same answer. Tying each number to its exact ledger entry is the next step.

## Run it

```bash
pip install -r requirements.txt
python cli.py "How much tax will I save if I move this FD into a debt fund?" --profile eval/family_profile.json
python cli.py "New regime, income 12 lakh. How much tax will I save if I move my 5 lakh FD at 7% to a debt fund?"
python cli.py "FD 5 lakh 7% hai, tax saver FD mein daalu toh kitna tax bachega? old regime, income 15 lakh"
pytest -q
python eval/run_eval.py
python deck/build_deck.py   # rebuilds the deck from live results
python site/build_site.py   # rebuilds the website into docs/
```

`--llm` lets an LLM phrase the answer. It needs `ANTHROPIC_API_KEY` and `TAXSAFE_LLM_MODEL`. Drafts that fail the checker are thrown away.

## Layout

```
taxsafe/rules.py       versioned ruleset: values, sources, effective date
taxsafe/engine.py      tax calculator and FD-move scenarios (the only thing that makes numbers)
taxsafe/aa_adapter.py  Account Aggregator term deposits -> profile, with interest for this FY
taxsafe/knowledge.py   rule cards built from rules.py, plus a small BM25 retriever
taxsafe/parser.py      intent and detail extraction (offline, testable)
taxsafe/pipeline.py    fill -> ask -> compute -> retrieve -> write -> check
taxsafe/verifier.py    number grounding and arithmetic checks
taxsafe/insights.py    Smart Insights scanner
taxsafe/llm.py         optional placeholder-only LLM writer
eval/                  golden set, synthetic family + AA sample, evaluation, results.json
site/                  website source (built into docs/ for GitHub Pages)
deck/                  deck builder and PDF
```

## Limits

- The test set is small and synthetic. It covers each rule path, not real traffic.
- The rules are Finance Act 2025 rates carried into FY 2026-27 and need a CA's review before real use.
- One financial year is compared, and the new option is assumed to earn the FD's rate. Every answer says so.
- My product notes come from the brief, the App Store listing and wealthnest.ai, not a long session with live WealthGPT.
- All people and amounts are made up. No real financial data is used anywhere.

Harsh Kumar, B.Tech CSE (AI/ML), BIT Mesra
