"""Tests the LLM agent loop with a scripted fake client, so no API key or network is needed."""
import sys
import types
from pathlib import Path

from careloop.models import Case
from careloop.pipeline import analyze

CASE = Path(__file__).parent.parent / "data" / "sample_cases" / "case_02_rahul.json"


class Block:
    def __init__(self, type, **kw):
        self.type = type
        self.__dict__.update(kw)


class FakeResp:
    def __init__(self, content):
        self.content = content


def install_fake(monkeypatch, script):
    calls = {"n": 0}

    class FakeMessages:
        def create(self, **kwargs):
            step = script[min(calls["n"], len(script) - 1)]
            calls["n"] += 1
            return FakeResp(step)

    class FakeClient:
        def __init__(self, *a, **k):
            self.messages = FakeMessages()

    mod = types.ModuleType("anthropic")
    mod.Anthropic = FakeClient
    monkeypatch.setitem(sys.modules, "anthropic", mod)


def test_llm_loop_runs_tools_and_guard_cleans_output(monkeypatch):
    script = [
        [Block("tool_use", id="1", name="get_case_overview", input={}),
         Block("tool_use", id="2", name="reconcile_medications", input={})],
        [Block("tool_use", id="3", name="check_allergies", input={}),
         Block("tool_use", id="4", name="check_patient_risks", input={}),
         Block("tool_use", id="5", name="check_interactions", input={}),
         Block("tool_use", id="6", name="build_schedule", input={}),
         Block("tool_use", id="7", name="get_warning_signs", input={})],
        # the "model" misbehaves: gives dosing advice and forgets to escalate
        [Block("tool_use", id="8", name="submit_plan", input={
            "summary_plain": "Rahul, your antibiotic may be a problem. Stop taking amoxicillin now. Bring this list.",
            "questions_for_doctor": ["Is amoxicillin safe with my allergy?", "Should I stop taking metformin?"]})],
    ]
    install_fake(monkeypatch, script)
    res = analyze(Case.load(CASE), mode="llm")
    assert res.mode == "llm"
    names = [t["tool"] for t in res.toolbox.trace]
    assert names[0] == "get_case_overview" and "submit_plan" in names
    assert "Stop taking" not in res.markdown                # guard removed dosing advice
    assert res.toolbox.state["escalations"]                  # guard escalated for the forgetful model
    assert any("Guard" in n for n in res.guard_notes)


def test_llm_failure_falls_back_to_rules(monkeypatch):
    class Boom:
        def __init__(self, *a, **k):
            raise RuntimeError("no network")
    mod = types.ModuleType("anthropic")
    mod.Anthropic = Boom
    monkeypatch.setitem(sys.modules, "anthropic", mod)
    res = analyze(Case.load(CASE), mode="llm")
    assert res.mode.startswith("rules")
    assert res.toolbox.state["escalations"]


def test_model_that_never_submits_still_yields_a_plan(monkeypatch):
    install_fake(monkeypatch, [[Block("text", text="hmm, let me think")]])
    res = analyze(Case.load(CASE), mode="llm")
    assert res.toolbox.state["plan"] and "fallback" in res.toolbox.trace[-1]["tool"]
