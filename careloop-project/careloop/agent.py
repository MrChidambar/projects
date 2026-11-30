"""
LLM mode: Claude drives the toolbox through the standard tool-use loop.

What the model decides: which tools to call and when, what to escalate, how to
phrase the plan, and which extra questions are worth asking.
What the model does NOT decide: any medical fact. Those only come from tools.
"""
from __future__ import annotations

import json
import os

from .offline import default_plan
from .tools import TOOL_SCHEMAS, ToolBox

DEFAULT_MODEL = os.environ.get("CARELOOP_MODEL", "claude-sonnet-4-6")

SYSTEM = """You are CareLoop, a care-transition assistant that helps a patient understand their hospital discharge medicines.

Hard rules:
1. Every medical fact (interaction, allergy conflict, risk) must come from a tool result. Never add facts from memory.
2. You never tell the patient to start, stop, skip, increase or decrease any medicine. You can only say "ask your doctor/pharmacist".
3. For ANY major finding (interaction, allergy, risk) you MUST call escalate before finishing.
4. Medicines the system does not recognise must be mentioned as "ask a pharmacist to verify".
5. Write for a worried, tired adult at about a 12-year-old reading level. Warm, calm, concrete. No jargon without a plain explanation.

Suggested approach: get_case_overview, reconcile_medications, then the checks (interactions, allergies, patient risks), build_schedule, get_warning_signs, escalate where needed, then finish with submit_plan.
In submit_plan, put the MOST dangerous issue first in the summary, and order the doctor questions by importance. Do not repeat the full lists the report already shows; the summary should be 5-10 sentences."""


def run_llm_agent(case, model: str = DEFAULT_MODEL, max_steps: int = 14, verbose: bool = False) -> ToolBox:
    import anthropic  # imported lazily so rules mode needs no SDK

    client = anthropic.Anthropic()
    tb = ToolBox(case)
    messages = [{
        "role": "user",
        "content": f"A new discharge case ({case.case_id}) is ready for review. Work through it with your tools and finish with submit_plan.",
    }]
    for _ in range(max_steps):
        resp = client.messages.create(
            model=model, max_tokens=2500, system=SYSTEM, tools=TOOL_SCHEMAS, messages=messages,
        )
        messages.append({"role": "assistant", "content": resp.content})
        uses = [b for b in resp.content if b.type == "tool_use"]
        if verbose:
            for b in resp.content:
                if b.type == "text" and b.text.strip():
                    print(f"  [agent] {b.text.strip()[:160]}")
        if not uses:
            break
        results = []
        for u in uses:
            out = tb.call(u.name, dict(u.input))
            if verbose:
                print(f"  -> {u.name}: {tb.trace[-1]['summary']}")
            results.append({"type": "tool_result", "tool_use_id": u.id, "content": json.dumps(out)})
        messages.append({"role": "user", "content": results})
        if tb.state["plan"]:
            break

    if not tb.state["plan"]:
        # The model wandered off without finishing. Make sure the patient still gets a plan.
        for name in ("reconcile_medications", "check_interactions", "check_allergies",
                     "check_patient_risks", "build_schedule", "get_warning_signs"):
            if tb.state[{"reconcile_medications": "reconciliation", "check_interactions": "interactions",
                         "check_allergies": "allergies", "check_patient_risks": "risks",
                         "build_schedule": "schedule", "get_warning_signs": "warning_signs"}[name]] is None:
                tb.call(name)
        tb.state["plan"] = default_plan(tb)
        tb.trace.append({"tool": "(fallback)", "args": {}, "summary": "agent did not submit a plan; template plan used"})
    return tb
