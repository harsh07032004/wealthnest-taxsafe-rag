// Runs the real taxsafe package in the browser with Pyodide. Nothing leaves the page.
const $ = (id) => document.getElementById(id);
const SAMPLES = {
  family: [
    "How much tax will I save if I move this FD into a debt fund?",
    "How much tax will I save if I move this FD?",
    "How much tax will I save if I move this FD to my wife?",
    "How much tax will I save if I move this FD to my mother?",
    "Can I save tax by giving my FD to my dad?",
  ],
  aa: [
    "How much tax will I save if I move this FD into a debt fund?",
    "How much tax will I save if I move this FD?",
  ],
  none: [
    "New regime, income 12 lakh. How much tax will I save if I move my 5 lakh FD at 7% to a debt fund?",
    "Old regime, income 15 lakh. How much tax will I save if I move my 5 lakh FD at 7% to a tax saver FD?",
    "FD 5 lakh 7% hai, tax saver FD mein daalu toh kitna tax bachega? old regime, income 15 lakh",
    "How much tax will I save if I move my FD to a tax saver FD?",
    "Which stock should I buy to save tax instead of my FD?",
  ],
};

let py = null;

function esc(s) {
  return String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}

function renderChips() {
  const p = $("profile").value;
  $("chips").innerHTML = "";
  for (const q of SAMPLES[p]) {
    const b = document.createElement("button");
    b.className = "chip";
    b.textContent = q;
    b.onclick = () => { $("q").value = q; ask(); };
    $("chips").appendChild(b);
  }
}

async function boot() {
  renderChips();
  $("profile").onchange = () => { renderChips(); $("q").value = SAMPLES[$("profile").value][0]; };
  try {
    py = await loadPyodide();
    py.FS.mkdirTree("/home/pyodide/taxsafe");
    const files = await (await fetch("py/manifest.json")).json();
    for (const f of files) {
      const src = await (await fetch("py/taxsafe/" + f)).text();
      py.FS.writeFile("/home/pyodide/taxsafe/" + f, src);
    }
    for (const f of ["family_profile.json", "aa_sample.json"]) {
      py.FS.writeFile("/home/pyodide/" + f, await (await fetch("data/" + f)).text());
    }
    await py.runPythonAsync(`
import json, re, sys
sys.path.insert(0, "/home/pyodide")
from taxsafe.pipeline import answer, inr
from taxsafe.verifier import verify_strict
from taxsafe.insights import scan
from taxsafe.aa_adapter import profile_from_aa
PROFILES = {"family": json.load(open("/home/pyodide/family_profile.json")),
            "aa": profile_from_aa(json.load(open("/home/pyodide/aa_sample.json"))), "none": None}

def run(q, pkey, tamper):
    out = answer(q, PROFILES[pkey])
    res = {k: out.get(k) for k in ("type", "answer", "verified", "citations", "numbers")}
    if tamper and out["type"] == "answer":
        m = [x for x in re.finditer(r"₹[\\d,]+", out["answer"]) if int(x.group(0)[1:].replace(",", "")) >= 1000]
        if m:
            x = m[0]; v = int(x.group(0)[1:].replace(",", ""))
            bad = out["answer"][:x.start()] + inr(round(v * 1.12)) + out["answer"][x.end():]
            chk = verify_strict(bad, out["numbers"], out["trace"]["slots"]["user_numbers"])
            res["tamper"] = {"draft": bad, "ok": chk["ok"], "unsupported": chk["unsupported"],
                             "arith": chk["arithmetic_errors"]}
    return json.dumps(res, ensure_ascii=False)

def insights(pkey):
    return json.dumps(scan(PROFILES[pkey] or {"family": [], "fds": []}), ensure_ascii=False)
`);
    $("ask").disabled = false; $("ask").textContent = "Ask";
    $("insights").disabled = false;
    $("ask").onclick = ask;
    $("insights").onclick = showInsights;
  } catch (e) {
    $("ask").textContent = "Couldn't load Python";
    $("out").innerHTML = `<p class="err">The in-browser demo failed to load (${esc(e.message)}). The same code runs locally: <code>python cli.py "your question" --profile eval/family_profile.json</code></p>`;
  }
}

function answerHTML(r) {
  const label = { answer: "Answer", clarify: "Needs one more detail", refuse: "Out of scope", info: "Rule explained", blocked: "Blocked" }[r.type] || r.type;
  const lines = r.answer.split("\n").filter((l) => l.trim());
  let body = "";
  let list = [];
  const flush = () => { if (list.length) { body += "<ul>" + list.join("") + "</ul>"; list = []; } };
  for (const l of lines) {
    if (l.startsWith("- ")) list.push("<li>" + esc(l.slice(2)) + "</li>");
    else { flush(); body += "<p" + (l.startsWith("Worked out") ? ' class="muted small"' : "") + ">" + esc(l) + "</p>"; }
  }
  flush();
  let html = `<div class="badge ${r.verified ? "ok" : "bad"}">${label}${r.verified ? " · every number checked" : ""}</div>${body}`;
  if (r.citations && r.citations.length) {
    html += `<details><summary>Rules used (${r.citations.length})</summary><ul class="small">${r.citations.map((c) => "<li>" + esc(c) + "</li>").join("")}</ul></details>`;
  }
  if (r.numbers && Object.keys(r.numbers).length) {
    html += `<details><summary>Calculator ledger</summary><pre>${esc(JSON.stringify(r.numbers, null, 1))}</pre></details>`;
  }
  return html;
}

async function ask() {
  if (!py) return;
  const res = JSON.parse(py.globals.get("run")($("q").value, $("profile").value, $("tamper").checked));
  let html = "";
  if (res.tamper) {
    const t = res.tamper;
    const why = t.unsupported.length ? `${t.unsupported.map(esc).join(", ")} isn't in the calculator's ledger` : "the arithmetic doesn't add up";
    html += `<div class="tampered"><div class="badge bad">LLM draft rejected</div><p class="small">I changed one figure by 12% to imitate a model that “rounds creatively”. The checker refused it because ${why}. The user sees the verified version below instead.</p><p class="strike small">${esc(t.draft.split("\n")[0])}</p></div>`;
  }
  $("out").innerHTML = html + answerHTML(res);
}

function showInsights() {
  if (!py) return;
  const cards = JSON.parse(py.globals.get("insights")($("profile").value));
  if (!cards.length) {
    $("out").innerHTML = `<p class="muted">No tax insights for this family right now. That's a valid result too.</p>`;
    return;
  }
  $("out").innerHTML = cards.map((c) => `<div class="insight"><div class="badge ${c.verified ? "ok" : "bad"}">Smart Insight · ${esc(c.member)}</div><h4>${esc(c.title)}</h4><p>${esc(c.body)}</p></div>`).join("");
}

boot();
