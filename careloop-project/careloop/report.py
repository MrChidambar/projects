"""Turn the toolbox state into a document a human would actually want to read."""
from __future__ import annotations

from datetime import date

from .offline import collect_findings
from .tools import ToolBox

MAX_MODERATE = 8
ICON = {"major": "🔴", "moderate": "🟠", "minor": "🟡"}
DISCLAIMER = (
    "CareLoop is a learning and decision-support prototype. It is not a doctor or a pharmacist, "
    "its knowledge base is a small teaching subset, and it can miss things. Never start, stop or change "
    "a medicine because of this document. Talk to your care team."
)


def _med_line(m: dict) -> str:
    return f"**{m['name']}**: {m.get('dose', '')} {m.get('frequency', '')}".strip()


def render_markdown(tb: ToolBox, guard_notes: list[str], mode: str) -> str:
    st, case = tb.state, tb.case
    p = case.patient
    rec = st["reconciliation"]
    plan = st["plan"]
    L: list[str] = []
    add = L.append

    add(f"# Medicine plan for {p.get('first_name', 'patient')}")
    add(f"*Case `{case.case_id}` · generated {date.today().isoformat()} · mode: {mode}*\n")

    # --- urgent
    if st["escalations"]:
        add("## 🚨 Call your care team before you start these")
        for e in st["escalations"]:
            add(f"- {e['reason']}")
        add("")

    add("## The short version")
    add(plan["summary_plain"] + "\n")
    if plan.get("notes"):
        add(f"> {plan['notes']}\n")

    # --- reconciliation
    add("## What changed in the hospital")
    groups = [("🆕 New", rec["new"]), ("✏️ Changed", rec["changed"]),
              ("✅ Same as before", rec["continued"]),
              ("❓ On your home list but missing from the discharge list", rec["missing_from_discharge"])]
    for title, items in groups:
        if not items:
            continue
        add(f"**{title}**")
        for m in items:
            if "from" in m:
                add(f"- **{m['name']}**: {m['from']}  →  {m['to']}")
            else:
                add(f"- {_med_line(m)}")
        add("")

    # --- findings
    findings = collect_findings(tb)
    add("## Safety checks")
    n_pairs = (st.get("interactions") or {}).get("pairs_examined", 0)
    sev_count = {k: sum(1 for f in findings if f["severity"] == k) for k in ("major", "moderate", "minor")}
    add(f"*{n_pairs} medicine pairs examined: {sev_count['major']} major, {sev_count['moderate']} moderate, {sev_count['minor']} minor.*\n")
    if not findings:
        add("No interactions, allergy conflicts or patient-specific risks were found in our knowledge base.\n")
    majors = [f for f in findings if f["severity"] == "major"]
    for f in majors:
        title = f.get("title") or " + ".join(d.title() for d in f["drugs"])
        add(f"### {ICON['major']} {title}")
        add(f["effect"])
        if f.get("advice"):
            add(f"*What to do:* {f['advice']}")
        if f.get("involves_unresolved_home_med"):
            add("*Note:* this involves a home medicine that was not on the discharge list.")
        if f.get("sources"):
            add(f"*Source: {', '.join(f['sources'])}*")
        add("")
    moderates = [f for f in findings if f["severity"] == "moderate"]
    if moderates:
        add("**Moderate (worth a pharmacist's eye):**")
        for f in moderates[:MAX_MODERATE]:
            title = f.get("title") or " + ".join(d.title() for d in f["drugs"])
            add(f"- {ICON['moderate']} **{title}**: {f['effect']}")
        if len(moderates) > MAX_MODERATE:
            add(f"- *...and {len(moderates) - MAX_MODERATE} more moderate findings (full list in the JSON output).*")
        add("")
    if sev_count["minor"]:
        add(f"*{sev_count['minor']} minor finding(s) not shown.*\n")
    unrec = [m.name for m in case.discharge_meds + case.home_meds if not m.generic]
    if unrec:
        add(f"⚠️ **Not recognised:** {', '.join(unrec)}. These were *not* checked. Please ask a pharmacist to verify them.\n")

    # --- schedule
    sch = st["schedule"]
    add("## Your daily timetable")
    for slot in sch["daily"]:
        add(f"**{slot['time']}**")
        for m in slot["medicines"]:
            extra = f" ({m['instruction']})" if m["instruction"] else ""
            add(f"- {m['name']} {m['dose']}{extra}")
        add("")
    if sch["as_needed"]:
        add("**Only when needed**")
        for m in sch["as_needed"]:
            add(f"- {m['name']} {m['dose']}: {m['instruction']}")
        add("")
    if sch["weekly"]:
        add("**Weekly**")
        for m in sch["weekly"]:
            add(f"- {m['name']} {m['dose']}")
        add("")

    # --- warning signs
    ws = st["warning_signs"]
    add("## Warning signs")
    add("**Call emergency services right away for:**")
    for s in ws["emergency"]:
        add(f"- {s}")
    add("\n**Call your doctor the same day for:**")
    for s in ws["call_doctor"]:
        add(f"- {s}")
    add("")

    # --- questions
    add("## Questions to bring to your next appointment")
    for i, q in enumerate(plan["questions_for_doctor"], 1):
        add(f"{i}. {q}")
    add("")
    if case.follow_ups:
        add("**Follow-ups already arranged:** " + "; ".join(case.follow_ups) + "\n")

    # --- footer
    add("---")
    if guard_notes:
        add("*Safety guard: " + " ".join(guard_notes) + "*\n")
    add(f"*{DISCLAIMER}*")
    return "\n".join(L)


def render_trace(tb: ToolBox) -> str:
    lines = ["| # | Tool | Result |", "|---|------|--------|"]
    for i, t in enumerate(tb.trace, 1):
        lines.append(f"| {i} | `{t['tool']}` | {t['summary']} |")
    return "\n".join(lines)
