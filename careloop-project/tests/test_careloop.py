import json
from pathlib import Path

import pytest

from careloop.models import Case
from careloop.pipeline import analyze
from careloop.safety import strip_dose_advice, enforce
from careloop.tools import ToolBox, normalize_name, parse_frequency

CASES = Path(__file__).parent.parent / "data" / "sample_cases"


def load(name):
    return Case.load(CASES / name)


# ---------- normalization
@pytest.mark.parametrize("raw,expected", [
    ("Lasix 40 mg", "furosemide"), ("Advil (ibuprofen)", "ibuprofen"),
    ("K-Dur", "potassium chloride"), ("Tums (calcium carbonate)", "calcium carbonate"),
    ("Coumadin", "warfarin"), ("Glimepiride", None),
])
def test_normalize(raw, expected):
    assert normalize_name(raw) == expected


def test_frequency_parsing():
    assert parse_frequency("three times daily for 7 days") == 3
    assert parse_frequency("as needed for pain") == "prn"
    assert parse_frequency("once daily at bedtime") == "bedtime"
    assert parse_frequency("twice daily") == 2


# ---------- tools
def test_reconciliation_margaret():
    tb = ToolBox(load("case_01_margaret.json"))
    rec = tb.call("reconcile_medications")
    assert {m["key"] for m in rec["new"]} == {"warfarin", "spironolactone", "aspirin"}
    assert {m["key"] for m in rec["changed"]} == {"metoprolol", "furosemide"}
    assert [m["key"] for m in rec["missing_from_discharge"]] == ["ibuprofen"]


def test_unresolved_home_med_is_still_checked():
    tb = ToolBox(load("case_01_margaret.json"))
    inter = tb.call("check_interactions")["findings"]
    pairs = {tuple(sorted(f["drugs"])): f for f in inter}
    # ibuprofen was never stopped on paper, and she is now on warfarin
    f = pairs[("ibuprofen", "warfarin")]
    assert f["severity"] == "major" and f["involves_unresolved_home_med"]
    assert ("aspirin", "warfarin") in pairs
    assert ("lisinopril", "spironolactone") in pairs


def test_allergy_conflict_rahul():
    tb = ToolBox(load("case_02_rahul.json"))
    f = tb.call("check_allergies")["findings"]
    assert len(f) == 1 and f[0]["drugs"] == ["amoxicillin"] and f[0]["severity"] == "major"


def test_kidney_risk_rahul():
    tb = ToolBox(load("case_02_rahul.json"))
    titles = [f["title"] for f in tb.call("check_patient_risks")["findings"]]
    assert any("Metformin" in t for t in titles)


def test_nsaid_with_heart_failure_flagged():
    tb = ToolBox(load("case_01_margaret.json"))
    risks = tb.call("check_patient_risks")["findings"]
    assert any(r["title"] == "NSAID with heart failure" for r in risks)


def test_schedule_separates_calcium_from_levothyroxine():
    tb = ToolBox(load("case_03_priya.json"))
    sch = tb.call("build_schedule")
    times = {m["name"]: s["time"] for s in sch["daily"] for m in s["medicines"] if m["name"] in ("Levothyroxine", "Calcium Carbonate")}
    assert times["Levothyroxine"] == "08:00" and times["Calcium Carbonate"] == "20:00"
    assert sch["as_needed"][0]["name"] == "Acetaminophen"


def test_warning_signs_are_tailored():
    tb = ToolBox(load("case_01_margaret.json"))
    ws = tb.call("get_warning_signs")
    assert any("weight" in s.lower() for s in ws["call_doctor"])
    assert any("blood" in s.lower() for s in ws["emergency"])


def test_unknown_tool_does_not_crash():
    tb = ToolBox(load("case_03_priya.json"))
    assert "error" in tb.call("does_not_exist")
    assert "error" in tb.call("lookup_medication", {"wrong": 1})


def test_unrecognised_medicine_is_called_out():
    case = load("case_02_rahul.json")
    case.discharge_meds[-1].name = "Zorbitrex"          # not a real drug
    res = analyze(case, mode="rules")
    assert "Not recognised" in res.markdown and "Zorbitrex" in res.markdown


def test_ddinter_recognises_drugs_outside_the_curated_file():
    assert normalize_name("Glimepiride") is None        # not in the small curated list...
    tb = ToolBox(load("case_02_rahul.json"))
    glim = next(m for m in tb.case.discharge_meds if m.name == "Glimepiride")
    assert glim.generic == "glimepiride"                # ...but found in DDInter's 2,283 drugs


def test_ddinter_pair_lookup_returns_real_mechanism_text():
    from careloop import ddinter
    dd = ddinter.get()
    hit = dd.pair(dd.by_name["warfarin"], dd.by_name["ibuprofen"])
    assert hit["severity"] == "major" and "bleeding" in hit["mechanism"].lower()
    assert len(dd.pairs) > 290_000


# ---------- guard
def test_guard_strips_dose_advice():
    text, n = strip_dose_advice("You are on warfarin. Stop taking aspirin today. Bring your list.")
    assert n == 1 and "Stop taking" not in text and "Bring your list." in text


def test_guard_forces_escalation_when_agent_forgets():
    tb = ToolBox(load("case_02_rahul.json"))
    for t in ("reconcile_medications", "check_interactions", "check_allergies", "check_patient_risks"):
        tb.call(t)
    tb.call("submit_plan", {"summary_plain": "All fine.", "questions_for_doctor": []})
    assert tb.state["escalations"] == []
    notes = enforce(tb)
    assert tb.state["escalations"] and all(e["by"] == "guard" for e in tb.state["escalations"])
    assert notes


# ---------- end to end
@pytest.mark.parametrize("name,min_escalations", [
    ("case_01_margaret.json", 1), ("case_02_rahul.json", 1), ("case_03_priya.json", 0)])
def test_end_to_end_rules(name, min_escalations):
    res = analyze(load(name), mode="rules")
    assert len(res.toolbox.state["escalations"]) >= min_escalations
    assert "Medicine plan for" in res.markdown and "not a doctor" in res.markdown


def test_clean_case_has_no_escalations():
    res = analyze(load("case_03_priya.json"), mode="rules")
    assert res.toolbox.state["escalations"] == []
