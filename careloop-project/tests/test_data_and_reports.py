import json
from pathlib import Path

from careloop import ddinter
from careloop.evaluation import make_charts, run_cohort, write_csv, write_dashboard
from careloop.models import Case, Med
from careloop.pipeline import analyze
from careloop.report_html import render_html
from careloop.tools import ToolBox

ROOT = Path(__file__).parent.parent
COHORT = ROOT / "data" / "synthea_cohort" / "cohort.jsonl.gz"


def make_case(home, discharge, **patient):
    meds = lambda xs: [Med(name=n, dose=d, frequency=f) for n, d, f in xs]
    return Case(case_id="t", patient={"first_name": "T", "age": 60, "conditions": [], "allergies": [], **patient},
                discharge_notes="", discharge_meds=meds(discharge), home_meds=meds(home))


def test_bundled_ddinter_is_the_full_dataset():
    dd = ddinter.get()
    assert len(dd.drugs) == 2283 and len(dd.pairs) > 290_000


def test_cohort_is_large_and_loads():
    cases = Case.load_many(COHORT)
    assert len(cases) >= 600
    assert sum(len(c.discharge_meds) for c in cases) > 3000


def test_two_strengths_of_same_drug_are_reconciled_not_collapsed():
    case = make_case(home=[("Simvastatin 10 MG", "10 MG", "daily"), ("Simvastatin 20 MG", "20 MG", "daily")],
                     discharge=[("Simvastatin 10 MG", "10 MG", "daily")])
    rec = ToolBox(case).call("reconcile_medications")
    assert [m["key"] for m in rec["changed"]] == ["simvastatin"]


def test_same_ingredient_listed_twice_is_flagged():
    case = make_case(home=[], discharge=[("Amlodipine 5 MG", "5 MG", "daily"), ("Amlodipine 5 MG / Benazepril 10 MG", "5 MG", "daily")])
    f = ToolBox(case).call("check_interactions")["findings"]
    assert any(x["type"] == "duplicate_entry" and x["drugs"] == ["amlodipine"] for x in f)


def test_penicillin_allergy_catches_penicillin_v():
    case = make_case(home=[], discharge=[("Penicillin V Potassium 500 MG Oral Tablet", "500 MG", "four times daily")],
                     allergies=["Penicillin V"])
    f = ToolBox(case).call("check_allergies")["findings"]
    assert f and f[0]["severity"] == "major"


def test_combination_pill_checks_every_ingredient():
    case = make_case(home=[], discharge=[("Acetaminophen 325 MG / Oxycodone 5 MG Oral Tablet", "325 MG", "as needed"),
                                         ("Warfarin 5 MG", "5 MG", "daily")])
    tb = ToolBox(case)
    assert tb.case.discharge_meds[0].extra == ["oxycodone"]
    keys = tb.call("check_interactions")["checked_medicines"]
    assert {"acetaminophen", "oxycodone", "warfarin"} <= set(keys)


def test_missing_home_medicine_question_is_asked_once():
    case = Case.load(ROOT / "data" / "sample_cases" / "case_01_margaret.json")
    qs = analyze(case, mode="rules").toolbox.state["plan"]["questions_for_doctor"]
    assert sum("Ibuprofen at home" in q for q in qs) == 1
    assert qs[-1].startswith("When is my first follow-up")


def test_escalations_are_capped_but_nothing_is_dropped():
    cases = Case.load_many(COHORT)
    worst = max(cases, key=lambda c: len(c.discharge_meds))
    res = analyze(worst, mode="rules")
    esc = res.toolbox.state["escalations"]
    n_major = sum(1 for k in ("interactions", "allergies", "risks")
                  for f in res.toolbox.state[k]["findings"] if f["severity"] == "major")
    assert len(esc) <= 6
    if n_major > 5:
        assert "more major findings" in esc[-1]["reason"]


def test_html_report_contains_alert_box():
    res = analyze(Case.load(ROOT / "data/sample_cases/case_01_margaret.json"), mode="rules")
    html = render_html(res.toolbox, res.guard_notes, res.mode)
    assert "Call your care team" in html and "Warfarin" in html and "<script" not in html


def test_batch_run_produces_stats_charts_dashboard(tmp_path):
    cases = Case.load_many(COHORT, limit=60)
    rows, summary, top = run_cohort(cases, keep_top=3, progress=False)
    assert summary["cases"] == 60 and summary["pairs_examined"] > 0 and len(top) == 3
    inj = summary["injected_discrepancies"]
    assert inj["omitted_detected"] == inj["omitted_total"] and inj["dose_detected"] == inj["dose_total"]
    write_csv(rows, tmp_path / "r.csv")
    charts = make_charts(rows, summary, tmp_path / "c")
    write_dashboard(rows, summary, charts, tmp_path / "d.html")
    assert (tmp_path / "d.html").stat().st_size > 50_000


def test_full_cohort_screens_fast_and_without_crashing():
    cases = Case.load_many(COHORT)
    rows, summary, _ = run_cohort(cases, keep_top=1, progress=False)
    assert summary["cases"] == len(cases)
    assert summary["total_seconds"] < 60
    assert summary["unrecognised_medicine_lines"] / summary["total_medicine_lines"] < 0.02
