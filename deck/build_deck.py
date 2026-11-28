"""Builds deck.html (16:9 slides) from live eval results, then prints it to PDF with headless Edge/Chrome."""
import base64
import io
import json
import pathlib
import subprocess
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

D = pathlib.Path(__file__).resolve().parent
ROOT = D.parent
sys.path.insert(0, str(ROOT))
from taxsafe.pipeline import answer, inr  # noqa: E402

R = json.loads((ROOT / "eval/results.json").read_text(encoding="utf-8"))
PROFILE = json.loads((ROOT / "eval/family_profile.json").read_text(encoding="utf-8"))
REPO = "github.com/harsh07032004/wealthnest-taxsafe-rag"
INK, MUTED, ACC, ACC2, BG, OK, BAD = "#14213d", "#5c677d", "#0f766e", "#e9c46a", "#f7f7f2", "#2a9d8f", "#c0392b"


def png(fig) -> str:
    b = io.BytesIO()
    fig.savefig(b, format="png", dpi=200, bbox_inches="tight", transparent=True)
    plt.close(fig)
    return "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()


def chart_kinds():
    kinds = R["catch_rate_by_kind"]
    names = {"drift_1pct": "1% drift", "drift_10pct": "10% drift", "x10": "off by 10x", "lakh_crore": "lakh↔crore",
             "digit_swap": "digit swap", "rounded_nearest_10k": "rounded to 10k", "invented_figure": "invented figure"}
    labels = [names[k] for k in kinds]
    vals = [int(v.split("/")[0]) / int(v.split("/")[1]) * 100 for v in kinds.values()]
    fig, ax = plt.subplots(figsize=(6.4, 3.4))
    bars = ax.barh(labels[::-1], vals[::-1], color=ACC, height=0.6)
    for b_, v, raw in zip(bars, vals[::-1], list(kinds.values())[::-1]):
        ax.text(v - 2, b_.get_y() + b_.get_height() / 2, f"{raw}", va="center", ha="right", color="white", fontsize=9, weight="bold")
    ax.set_xlim(0, 100)
    ax.set_xlabel("% of injected errors blocked", color=MUTED)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=INK)
    return png(fig)


def chart_compare():
    fig, ax = plt.subplots(figsize=(4.6, 3.2))
    vals = [R["baseline_bag_of_numbers_catch_rate"] * 100, R["mutant_catch_rate"] * 100]
    bars = ax.bar(["Bag-of-numbers\ncheck", "TaxSafe strict\nverifier"], vals, color=["#adb5bd", ACC], width=0.55)
    for b_, v in zip(bars, vals):
        ax.text(b_.get_x() + b_.get_width() / 2, v + 1, f"{v:.1f}%", ha="center", color=INK, weight="bold")
    ax.set_ylim(0, 110)
    ax.set_ylabel("hallucinated numbers caught", color=MUTED)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    return png(fig)


SITE = "harsh07032004.github.io/wealthnest-taxsafe-rag"
from taxsafe.aa_adapter import profile_from_aa  # noqa: E402
from taxsafe.insights import scan  # noqa: E402
AA = profile_from_aa(json.loads((ROOT / "eval/aa_sample.json").read_text(encoding="utf-8")))
aa_fd = AA["fds"][0]
demo_q = "How much tax will I save if I move this FD into a debt fund?"
demo = answer(demo_q, PROFILE)
demo2_q = "How much tax will I save if I move this FD?"
demo2 = answer(demo2_q, PROFILE)["answer"].split("\n")
clar = answer("How much tax will I save if I move my FD to a tax saver FD?")
hing = answer("FD 5 lakh 7% hai, tax saver FD mein daalu toh kitna tax bachega? old regime, income 15 lakh")
cliff = answer("New regime, income 12 lakh. How much tax will I save if I move my 5 lakh FD at 7% to a debt fund?")
cl = cliff["numbers"]
priya = scan({"family": [{"id": "a", "name": "Priya", "relation": "self", "age": 30, "regime": "new", "salary": 1_275_000}],
              "fds": [{"id": "f", "owner": "a", "principal": 600_000, "rate": 7.0}]})
cliff_card = next(c for c in priya if c["kind"] == "cliff")
fam_card = next(c for c in scan(PROFILE) if c["kind"] == "family")
miss = R["mutants"] - R["mutants_caught"]

S = []


def slide(title, body, kicker=""):
    S.append(f'<section><div class="kicker">{kicker}</div><h2>{title}</h2>{body}'
             f'<div class="foot">TaxSafe for WealthGPT · Team Harsh · Track 2, Sub-track C (AI)</div></section>')


def chat(q, lines):
    return (f"<p class='mono small'>Q: {q}</p><div class='chat'>" +
            "".join(f"<p>{'• ' + l[2:] if l.startswith('- ') else l}</p>" for l in lines if l.strip()) + "</div>")


S.append(f"""<section class="title"><div class="kicker">WealthNest National Case Study Challenge 2026 · Track 2: Product Engineering &amp; AI · Sub-track C: AI · Problem 2: WealthGPT reliability</div>
<h1>TaxSafe for WealthGPT</h1><p class="sub">Tax answers that use the family's own data and <b>cannot</b> make up a number.<br>“How much tax will I save if I move this FD into a debt fund?” answered exactly, or not at all.</p>
<div class="who">Team Harsh · Harsh Kumar · Birla Institute of Technology, Mesra (B.Tech CSE, AI/ML)<br>Live demo: <b>{SITE}</b> · Code: <b>{REPO}</b></div></section>""")

slide("The honest answer to the brief's question is usually ₹0", """
<div class="cols"><div><p class="lead">Since April 2023 debt-fund gains are taxed at slab rate. Moving an FD into one saves nothing; it only postpones the tax. A fluent chatbot that says “you'll save about 30%” is worse than no chatbot.</p>
<p>When I worked the question by hand for a few families, the right number depended on things text prediction is bad at:</p><ul class="tight">
<li><b>Regime:</b> a tax-saver FD saves real money in the old regime and ₹0 in the new one.</li>
<li><b>Cliffs:</b> just above ₹12 lakh, marginal relief taxes almost every extra rupee of interest.</li>
<li><b>Dates:</b> FD interest is taxed on accrual. An FD opened in October puts only part of a year's interest into this FY.</li>
<li><b>Family:</b> in a spouse's name the interest is clubbed back; with a senior parent on the old regime it may be tax-free.</li></ul></div>
<div class="card warn"><h3>Why WealthNest should care</h3><p>WealthNest is a SEBI-registered adviser, and its 4-I promise includes <b>Income Tax</b>. A confidently wrong tax figure from WealthGPT is a trust problem and an advisory-risk problem at the same time.</p><p><b>My design rule:</b> the model may explain, but only code may produce a number, and nothing reaches the user unchecked.</p></div></div>""", "The problem")

slide("What I learned about the product, and where I learned it", """
<div class="cols"><div><ul>
<li><b>The data is already there.</b> Accounts are linked through Account Aggregator (Perfios, Finvu) or a CAS import, and v3.0.0 added PDF imports for PPF, NPS and post-office schemes. An FD therefore arrives with principal, rate and dates, so WealthGPT can answer about <i>“this FD”</i> without asking the user to retype it.</li>
<li><b>Tax is a premium promise.</b> “Smart tax insights” ship with WealthNest Ascent (30-day trial, up to 10 family members). The people asking tax questions are the ones closest to paying, which is exactly where a wrong number costs most.</li>
<li><b>The assistant isn't named in the store listing or on wealthnest.ai.</b> Users will judge WealthGPT on its first few answers, so every answer should show where its numbers came from.</li>
<li><b>It is built around families,</b> and reviewers mention exactly that: a family portfolio in one place, a mutual fund with no nominee. Tax answers should be family-level too.</li></ul></div>
<div class="card"><h3>Sources, stated plainly</h3><p>The official case brief, the App Store listing (v3.0.2, 17 Nov 2026) with its user reviews, and wealthnest.ai. I didn't get a long hands-on session with live WealthGPT, so I tested my design against the brief's own question rather than claiming bugs I haven't seen.</p></div></div>""", "Product audit")

slide("Architecture: the LLM talks, the calculator counts, the checker decides", """
<div class="flow">
<div class="box">1 · Read the question<br><small>intent + details: amount, rate, regime, target, relation (English or Hinglish)</small></div><div class="arr">→</div>
<div class="box hl">2 · Fill from the family's data<br><small>AA term deposits (rate, dates) + profile (incomes, regimes, ages)</small></div><div class="arr">→</div>
<div class="box">3 · Ask if needed<br><small>only for what is still missing; never assume a regime</small></div><div class="arr">→</div>
<div class="box hl">4 · Tax engine<br><small>versioned rules file → a ledger of numbers</small></div></div>
<div class="flow">
<div class="box">5 · Retrieve rule cards<br><small>BM25 + intent-based query expansion, for citations</small></div><div class="arr">→</div>
<div class="box">6 · Write<br><small>template, or an LLM using only <code>&#123;&#123;saving.debt_mf&#125;&#125;</code>-style placeholders</small></div><div class="arr">→</div>
<div class="box hl">7 · Check<br><small>every number ∈ ledger ∪ user input; before − after = saving</small></div><div class="arr">→</div>
<div class="box ok">Answer + sources<br><small>or block → safe version</small></div></div>
<p class="note">Two side effects worth having: in placeholder mode the model never sees the family's amounts, and number questions need no LLM call at all, so they are fast and cheap.</p>""", "Solution")

slide("Real data in, rules as data, one owner for every number", f"""
<div class="cols"><div><h3>“This FD” comes from Account Aggregator</h3><p>The adapter reads the ReBIT term-deposit summary (principal, rate, opening and maturity dates, compounding) and works out the interest that accrues <b>inside this financial year</b>.</p>
<p>Example: a {inr(aa_fd['principal'])} FD at {aa_fd['rate']:g}% opened in October 2026 adds <b>{inr(aa_fd['fy_interest'])}</b> to FY 2026-27, not the {inr(aa_fd['principal'] * aa_fd['rate'] / 100)} you get from rate × principal. The answer, and the tax it postpones, follow from that.</p></div>
<div class="card"><h3>The engine</h3><ul class="tight"><li>Old and new regime slabs, including senior and super-senior</li><li>87A rebate with marginal relief at ₹12 lakh</li><li>Surcharge with marginal relief, 4% cess</li><li>80C (tax-saver FD), 80TTA, 80TTB for seniors</li><li>Debt funds (s.50AA), equity and arbitrage LTCG (s.112A)</li><li>Gifts within the family, with s.64 clubbing</li></ul>
<p class="small">Every value sits in one file with a ruleset id, an effective date and a source. Rule cards for retrieval are generated from that same file, so what the bot cites and what it computes can't disagree. A Budget change becomes a reviewed diff plus a green test run.</p></div></div>""", "Under the hood")

slide("The ₹12 lakh cliff, and turning it into a Smart Insight", f"""
<div class="cols"><div class="big"><div class="num">₹{cl['debt_mf.tax_deferred']:,}</div><div>tax caused by <b>₹{cl['debt_mf.annual_interest']:,}</b> of FD interest for someone whose other income is exactly ₹12 lakh (new regime). A “10% slab” answer would say ₹3,640.</div></div>
<div><p>The engine reproduces this exactly. The same engine also powers proactive cards, which go through the same checker as chat answers:</p>
<div class="chat"><p><b>{cliff_card['title']}</b></p><p class="small">{cliff_card['body']}</p></div>
<div class="chat" style="margin-top:10px"><p><b>{fam_card['title']}</b></p><p class="small">{fam_card['body']}</p></div></div></div>""", "Insight")

slide("What the user sees in WealthGPT", chat(demo_q, demo["answer"].split("\n")[:1]) +
      chat(demo2_q + " (no target named, so it compares the options)", demo2[:1] + demo2[3:6]) +
      "<div class='cols' style='margin-top:12px'><div class='chat'><p class='mono small'>Q: How much tax will I save if I move my FD to a tax saver FD? (nothing linked)</p><p>" + clar["answer"] + "</p></div>" +
      "<div class='chat'><p class='mono small'>Q: FD 5 lakh 7% hai, tax saver FD mein daalu toh kitna tax bachega? old regime, income 15 lakh</p><p>" +
      hing["answer"].split("\n")[0] + "</p></div></div>" +
      "<p class='note'>Live PoC output · synthetic family: Arjun (new regime, ₹5L FD at 7%) and his mother Kamala, 68 · every figure engine-made and checked</p>", "Demo")

slide("How I tested it", f"""
<div class="cols3"><div class="card"><h3>1 · Golden set</h3><p>{R['golden_cases']} hand-worked questions, each checked to the rupee or expected to <b>ask</b>, <b>refuse</b> or <b>explain</b>: rebate cliff, surcharge relief, a 65-year-old on 80TTB, clubbing, two FDs with no hint which one is meant, a father who isn't in the profile, Hinglish, and AA data.</p></div>
<div class="card"><h3>2 · Hallucination stress test</h3><p>Each verified answer is broken on purpose, the way models really slip: 1% or 10% drift, off by 10×, lakh read as crore, digits reversed, rounding, an invented extra figure. That gave <b>{R['mutants']}</b> bad answers.</p><p>Measured: share blocked, and share of correct answers wrongly blocked.</p></div>
<div class="card"><h3>3 · Retrieval</h3><p>Recall of the <b>decision rules</b> (the ones that change the answer) from the question alone, with and without query expansion based on the intent.</p></div></div>
<p class="note">Reproduce with <code>python eval/run_eval.py</code> and <code>pytest</code> (11 unit tests). The golden set's working is written next to each case.</p>""", "Evaluation")

slide("Results", f"""
<div class="cols"><div><div class="kpis">
<div class="kpi"><b>{R['golden_passed']}/{R['golden_cases']}</b><span>golden cases correct</span></div>
<div class="kpi"><b>{R['mutant_catch_rate']*100:.1f}%</b><span>of {R['mutants']} broken answers blocked</span></div>
<div class="kpi"><b>{R['verifier_false_block_rate_on_clean']*100:.0f}%</b><span>correct answers wrongly blocked</span></div>
<div class="kpi"><b>{R['decision_card_recall_raw_question']*100:.0f}% → {R['decision_card_recall_with_intent_expansion']*100:.0f}%</b><span>decision-rule recall with expansion</span></div></div>
<img src="{chart_compare()}" style="height:240px"></div>
<div><img src="{chart_kinds()}" style="width:100%"><p class="note">The {miss} that get through equal another real figure in the same answer (e.g. ₹15,000 × 10 = the ₹1,50,000 80C limit). Next fix: tie each number to the exact ledger entry it claims to be.</p></div></div>""", "Results")

slide("Shipping it, and what it can't do yet", """
<div class="cols"><div><h3>Rollout</h3><ul class="tight"><li><b>Week 1-2:</b> wrap WealthGPT's tax intents with the engine and checker, behind a flag</li><li><b>Week 3:</b> shadow mode: log the checker's verdicts on live answers without blocking</li><li><b>Week 4:</b> turn blocking on; send blocked and clarify cases to an adviser hand-off</li></ul>
<h3>What I'd watch</h3><ul class="tight"><li><b>Unsupported-number rate</b> (target 0), plus block and clarify rates by intent</li><li>Adviser hand-offs, and thumbs up/down</li><li>CI runs the golden set and stress test on every ruleset change; a CA signs off each version</li></ul></div>
<div><h3>Limits</h3><ul class="tight"><li>The golden set is small and synthetic. It covers rule paths, not real traffic.</li><li>The rules are Finance Act 2025 rates carried into FY 2026-27 and need a CA's review.</li><li>It compares one year and assumes the new option earns the FD rate, and every answer says so.</li><li>The parser is rule-based. Unusual wording falls back to a question, not a guess.</li><li>Next: claim binding, an LLM parser behind the same slots, more intents (HRA, regime switch, capital-gains harvesting).</li></ul></div></div>""", "Plan")

S.append(f"""<section class="title"><h1 style="font-size:54px">Thank you</h1><p class="sub">The model explains. The calculator counts. The checker refuses to guess.</p>
<div class="who">Try it in the browser: <b>{SITE}</b><br>Code, tests and evaluation: <b>{REPO}</b><br>Harsh Kumar · BIT Mesra</div></section>""")

CSS = f"""@page{{size:1280px 720px;margin:0}}*{{box-sizing:border-box}}body{{margin:0;font-family:'Segoe UI',Arial,sans-serif;color:{INK};background:{BG}}}
section{{width:1280px;height:720px;padding:46px 64px;position:relative;page-break-after:always;overflow:hidden;background:{BG}}}
section:before{{content:"";position:absolute;left:0;top:0;width:10px;height:100%;background:{ACC}}}
.kicker{{font-size:15px;letter-spacing:.06em;text-transform:uppercase;color:{ACC};font-weight:600}}
h1{{font-size:96px;margin:30px 0 10px}}h2{{font-size:36px;margin:6px 0 22px;line-height:1.15}}h3{{margin:0 0 8px;font-size:21px}}
.title{{display:flex;flex-direction:column;justify-content:center;background:{INK};color:#fff}}.title .kicker{{color:{ACC2}}}
.sub{{font-size:28px;line-height:1.4;color:#e8e8e8}}.who{{margin-top:36px;font-size:18px;color:#cfd8dc;line-height:1.6}}
p,li{{font-size:19px;line-height:1.45}}.lead{{font-size:21px}}ul{{padding-left:22px;margin:6px 0}}li{{margin:6px 0}}.tight li{{margin:2px 0;font-size:17px}}
.cols{{display:grid;grid-template-columns:1.15fr 1fr;gap:34px;align-items:start}}.cols3{{display:grid;grid-template-columns:1fr 1fr 1fr;gap:22px}}
.card{{background:#fff;border-radius:14px;padding:20px 22px;box-shadow:0 2px 10px rgba(0,0,0,.07)}}.card p,.card li{{font-size:17px}}
.warn{{border-top:5px solid {ACC2}}}.good{{border-top:5px solid {OK}}}
.flow{{display:flex;align-items:stretch;gap:10px;margin:14px 0}}.box{{flex:1;background:#fff;border-radius:12px;padding:14px;font-weight:600;font-size:17px;box-shadow:0 2px 8px rgba(0,0,0,.07);text-align:center}}
.box small{{display:block;font-weight:400;color:{MUTED};font-size:14px;margin-top:6px}}.hl{{background:#e6f4f1;border:2px solid {ACC}}}.ok{{background:{ACC};color:#fff}}.ok small{{color:#e0f2ef}}
.arr{{align-self:center;font-size:26px;color:{ACC}}}.note{{color:{MUTED};font-size:15px}}code{{background:#eef0f2;padding:1px 6px;border-radius:5px;font-size:.85em}}
.mono{{font-family:Consolas,monospace;font-size:15px}}.small{{font-size:15px}}.chat{{background:#fff;border-left:5px solid {ACC};border-radius:10px;padding:14px 22px}}.chat p{{font-size:17px;margin:6px 0}}
.big .num{{font-size:84px;font-weight:800;color:{BAD}}}.big div{{font-size:21px}}
.kpis{{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:8px}}.kpi{{background:#fff;border-radius:12px;padding:12px 14px;box-shadow:0 2px 8px rgba(0,0,0,.06)}}.kpi b{{display:block;font-size:30px;color:{ACC}}}.kpi span{{font-size:14px;color:{MUTED}}}
.title code{{background:#24324f;color:#e9c46a}}.foot{{position:absolute;bottom:18px;right:64px;font-size:12px;color:#9aa3ad}}"""

html = f"<!doctype html><html><head><meta charset='utf-8'><style>{CSS}</style></head><body>{''.join(S)}</body></html>"
(D / "deck.html").write_text(html, encoding="utf-8")
print("slides:", len(S))
out = D / "TeamHarsh_Tech.pdf"
for exe in [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Google\Chrome\Application\chrome.exe"]:
    if pathlib.Path(exe).exists():
        subprocess.run([exe, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={out}",
                        (D / "deck.html").as_uri()], check=False, timeout=120)
        break
print("pdf:", out.exists(), out)
