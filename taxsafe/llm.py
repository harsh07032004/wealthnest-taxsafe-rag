"""Optional LLM composer. The model only writes prose around placeholders;
it never sees a place to put its own number. Rendered output still goes through
verify_strict(), so a model that ignores the instruction is caught and the
deterministic template is shown instead."""
from __future__ import annotations

import os
import re

from .pipeline import LABEL, inr

PROMPT = """You are WealthNest's tax assistant. Rewrite the facts below as a short, friendly answer
for an Indian family investor. RULES: never write a digit yourself. Refer to every amount ONLY with
its placeholder exactly as given, e.g. {{{{saving.tax_saver_fd}}}}. Keep every caveat. No product advice.

Question: {question}
Facts (placeholder -> meaning):
{facts}
"""


def llm_composer(model: str | None = None):
    """Uses the Anthropic Messages API. Set ANTHROPIC_API_KEY and TAXSAFE_LLM_MODEL."""
    import anthropic  # optional dependency

    model = model or os.environ["TAXSAFE_LLM_MODEL"]
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

    def compose(question, results, principal, rate, holder):
        values = {"principal": inr(principal), "rate": f"{rate:g}%",
                  "interest": inr(results[0].annual_interest)}
        facts = ["{{principal}} = FD amount", "{{rate}} = FD interest rate", "{{interest}} = yearly interest"]
        for r in results:
            for k in ("tax_before", "tax_after", "saving"):
                values[f"{k}.{r.option}"] = inr(getattr(r, k))
                facts.append(f"{{{{{k}.{r.option}}}}} = {k.replace('_', ' ')} if moved to {LABEL[r.option]} ({r.kind})")
            facts += [f"note: {a}" for a in r.assumptions]
        msg = client.messages.create(model=model, max_tokens=600, messages=[{"role": "user", "content":
                                     PROMPT.format(question=question, facts="\n".join(dict.fromkeys(facts)))}])
        draft = msg.content[0].text
        return re.sub(r"\{\{([\w.]+)\}\}", lambda m: values.get(m.group(1), m.group(0)), draft)

    return compose
