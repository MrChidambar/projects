from __future__ import annotations

import os
from dataclasses import dataclass

from . import safety
from .models import Case
from .offline import run_rules_agent
from .report import render_markdown, render_trace
from .tools import ToolBox


@dataclass
class Result:
    toolbox: ToolBox
    guard_notes: list[str]
    mode: str
    markdown: str
    trace_md: str


def analyze(case: Case, mode: str = "auto", verbose: bool = False) -> Result:
    """mode: 'rules', 'llm' or 'auto' (llm if ANTHROPIC_API_KEY is set, else rules)."""
    if mode == "auto":
        mode = "llm" if os.environ.get("ANTHROPIC_API_KEY") else "rules"

    tb = None
    if mode == "llm":
        try:
            from .agent import run_llm_agent
            tb = run_llm_agent(case, verbose=verbose)
        except Exception as e:  # network, auth, SDK missing... the patient still needs a plan
            print(f"  ! LLM mode failed ({type(e).__name__}: {e}). Falling back to rules mode.")
            case = Case.from_dict(_roundtrip(case))
            mode = "rules (fallback)"
    if tb is None:
        tb = run_rules_agent(case, verbose=verbose)

    notes = safety.enforce(tb)
    return Result(tb, notes, mode, render_markdown(tb, notes, mode), render_trace(tb))


def _roundtrip(case: Case) -> dict:
    """Fresh copy so a half-finished LLM run can't leak state into the fallback."""
    m = lambda ms: [{"name": x.name, "dose": x.dose, "frequency": x.frequency, "note": x.note} for x in ms]
    return {"case_id": case.case_id, "patient": case.patient, "discharge_notes": case.discharge_notes,
            "discharge_medications": m(case.discharge_meds), "home_medications": m(case.home_meds),
            "follow_ups": case.follow_ups}
