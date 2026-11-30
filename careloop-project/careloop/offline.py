"""
Rules mode: the same tools, called in a fixed order, with template-written prose.

It exists for three reasons: it works with no API key, it makes tests
deterministic, and it is the safety net when the API is down. It is also a
useful baseline: if the LLM agent can't beat this, the LLM isn't earning its keep.
"""
from __future__ import annotations

from .tools import SEV_RANK, ToolBox


def collect_findings(tb: ToolBox) -> list[dict]:
    out = []
    for key in ("allergies", "interactions", "risks"):
        out += (tb.state.get(key) or {}).get("findings", [])
    return sorted(out, key=lambda f: (-SEV_RANK[f["severity"]], "curated" not in f.get("sources", ["curated"])))


def default_plan(tb: ToolBox) -> dict:
    rec = tb.state["reconciliation"]
    first = tb.case.patient.get("first_name", "there")
    n_total = len(tb.case.discharge_meds)
    c = rec["counts"]
    findings = collect_findings(tb)
    majors = [f for f in findings if f["severity"] == "major"]

    parts = [f"Hi {first}. You are going home with {n_total} medicine{'s' if n_total != 1 else ''}."]
    bits = []
    if c["new"]: bits.append(f"{c['new']} new")
    if c["changed"]: bits.append(f"{c['changed']} with a changed dose")
    if c["continued"]: bits.append(f"{c['continued']} you already took before")
    if bits and not (c["new"] or c["changed"]):
        parts.append("None are new or changed, so these are the medicines you already know.")
    elif bits:
        parts.append("That is " + ", ".join(bits) + ".")
    if c["missing_from_discharge"]:
        names = ", ".join(m["name"] for m in rec["missing_from_discharge"])
        parts.append(f"You took {names} at home, but it is missing from your discharge list, so please ask whether it was meant to stop.")
    if majors:
        parts.append(f"We found {len(majors)} important safety issue{'s' if len(majors) != 1 else ''} that your care team should look at before you start everything. They are listed at the top of this plan.")
    else:
        parts.append("We did not find any major safety issues, but it is still worth showing this plan to your pharmacist.")
    parts.append("Use the daily timetable to stay on track, and keep the warning-signs list somewhere easy to find.")

    questions, seen = [], set()
    missing_keys = {m["key"]: m["name"] for m in rec["missing_from_discharge"]}
    home_partners: dict[str, list[str]] = {}          # missing home medicine -> medicines it clashes with
    order: list = []
    for f in findings:
        if f["severity"] not in ("major", "moderate"):
            continue
        home = next((d for d in f.get("drugs", []) if d in missing_keys and f.get("involves_unresolved_home_med")), None)
        if home:
            partners = [d.title() for d in f["drugs"] if d != home]
            if home not in home_partners:
                home_partners[home] = []
                order.append(("home", home))
            home_partners[home] += [p for p in partners if p not in home_partners[home]]
        else:
            q = f.get("question")
            if q and q not in seen:
                seen.add(q); order.append(("q", q))
    for kind, val in order:
        if kind == "q":
            questions.append(val)
        else:
            ps = home_partners[val]
            joined = ps[0] if len(ps) == 1 else ", ".join(ps[:-1]) + " and " + ps[-1]
            questions.append(f"I used to take {missing_keys[val]} at home and it is not on my discharge list. "
                             f"Should I keep taking it? It could clash with {joined}.")
    for k, name in missing_keys.items():
        if k not in home_partners:
            questions.append(f"I took {name} before the hospital. Should I carry on with it?")
    for m in rec["changed"]:
        questions.append(f"My {m['name']} changed from '{m['from']}' to '{m['to']}'. What was the reason, and what should I watch for?")
    followup = "When is my first follow-up appointment, and which blood tests do I need before it?"
    return {"summary_plain": " ".join(parts), "questions_for_doctor": questions[:11] + [followup], "notes": ""}


def run_rules_agent(case, verbose: bool = False) -> ToolBox:
    tb = ToolBox(case)
    for name in ("get_case_overview", "reconcile_medications", "check_interactions",
                 "check_allergies", "check_patient_risks", "build_schedule", "get_warning_signs"):
        tb.call(name)
        if verbose:
            print(f"  -> {name}: {tb.trace[-1]['summary']}")
    from .safety import make_escalations
    majors = [f for f in collect_findings(tb) if f["severity"] == "major"]
    for e in make_escalations(majors, "agent"):
        tb.call("escalate", {"reason": e["reason"], "severity": e["severity"]})
    tb.call("submit_plan", default_plan(tb))
    return tb
