"""
Guardrails that run AFTER the agent finishes, whichever agent it was.

The point: we do not rely on the model behaving. If it forgets to escalate a
major finding, we escalate for it. If it drifts into telling a patient to
change a dose, we cut that sentence out.
"""
from __future__ import annotations

import re

from .tools import ToolBox

DOSE_ADVICE = re.compile(
    r"\b(stop taking|stop the|stop your|skip (?:your|the|a) (?:dose|medicine|pill)|double (?:your|the)|"
    r"increase (?:your|the) dose|decrease (?:your|the) dose|reduce (?:your|the) dose|"
    r"take (?:more|less|extra)|don'?t take|do not take|no need to take)\b",
    re.IGNORECASE,
)
REMOVED = "[Removed: changes to medicines must come from your care team.]"


def strip_dose_advice(text: str) -> tuple[str, int]:
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    kept, removed = [], 0
    for s in sentences:
        if DOSE_ADVICE.search(s):
            removed += 1
        else:
            kept.append(s)
    if removed:
        kept.append(REMOVED)
    return " ".join(kept), removed


MAX_LISTED = 5   # real patients can have dozens of major flags; a wall of red is as bad as no flag


def finding_label(f: dict) -> str:
    who = " + ".join(d.title() for d in f.get("drugs", [])) or f.get("title", "patient risk")
    if f.get("title") and f.get("type") in ("patient_risk", "drug_condition"):
        who = f["title"]
    from .ddinter import short
    return f"{who}: {short(f['effect'], 170)}".strip(": ")


def make_escalations(majors: list[dict], by: str) -> list[dict]:
    """Top few majors listed individually, the rest rolled into one line so nothing is silently dropped."""
    out = [{"reason": finding_label(f), "severity": "urgent", "by": by} for f in majors[:MAX_LISTED]]
    if len(majors) > MAX_LISTED:
        out.append({"reason": f"{len(majors) - MAX_LISTED} more major findings. Please review the full Safety checks list.",
                    "severity": "urgent", "by": by})
    return out


def enforce(tb: ToolBox) -> list[str]:
    """Mutates tb.state and returns a human-readable list of what the guard did."""
    notes: list[str] = []
    st = tb.state

    # 1) Every major finding must be backed by an escalation.
    majors = []
    for key in ("interactions", "allergies", "risks"):
        block = st.get(key) or {}
        majors += [f for f in block.get("findings", []) if f["severity"] == "major"]
    if majors and not st["escalations"]:
        majors.sort(key=lambda f: "curated" not in f.get("sources", ["curated"]))
        st["escalations"].extend(make_escalations(majors, "guard"))
        notes.append(f"Guard added escalation(s) for {len(majors)} major finding(s): the agent had not escalated them.")

    # 2) No dosing instructions in anything patient-facing.
    plan = st.get("plan")
    if plan:
        plan["summary_plain"], n1 = strip_dose_advice(plan["summary_plain"])
        cleaned_q, n2 = [], 0
        for q in plan["questions_for_doctor"]:
            if DOSE_ADVICE.search(q):
                n2 += 1
            else:
                cleaned_q.append(q)
        plan["questions_for_doctor"] = cleaned_q
        if plan.get("notes"):
            plan["notes"], n3 = strip_dose_advice(plan["notes"])
        else:
            n3 = 0
        total = n1 + n2 + n3
        if total:
            notes.append(f"Guard removed {total} sentence(s) that looked like dosing advice.")
    return notes
