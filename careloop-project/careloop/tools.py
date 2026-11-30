"""
The agent's toolbox.

Design rule #1 of this project: the language model never gets to *invent*
medical facts. Every interaction, allergy conflict and risk flag comes out of
a function in this file, backed by the JSON files in knowledge/. The model's
job is to decide what to look at, in what order, what to escalate, and how to
explain it to a worried human in plain words.
"""
from __future__ import annotations

import itertools
import json
import re
from pathlib import Path
from typing import Any

from . import ddinter
from .models import Case, Med

dd_short = ddinter.short
KB = Path(__file__).parent / "knowledge"


def _load(name: str):
    return json.loads((KB / name).read_text(encoding="utf-8"))


DRUGS: dict = _load("drugs.json")
INTERACTIONS: list = _load("interactions.json")
WARNINGS: dict = _load("warning_signs.json")

SEV_RANK = {"minor": 1, "moderate": 2, "major": 3}

# allergy keyword -> which generics / classes it should block
ALLERGY_MAP = {
    "penicillin": {"classes": ["penicillin_antibiotic"], "drugs": []},
    "amoxicillin": {"classes": ["penicillin_antibiotic"], "drugs": []},
    "nsaid": {"classes": ["nsaid"], "drugs": ["aspirin"]},
    "aspirin": {"classes": [], "drugs": ["aspirin"]},
    "statin": {"classes": ["statin"], "drugs": []},
    "macrolide": {"classes": ["macrolide"], "drugs": []},
}

DUPLICATE_CLASSES = {"statin", "nsaid", "ppi", "ssri", "ace_inhibitor", "arb", "opioid", "anticoagulant", "beta_blocker", "benzodiazepine"}
USE_DDINTER = True   # set False to run on the small hand-curated knowledge base only


def _build_lookup() -> dict[str, str]:
    lk: dict[str, str] = {}
    for generic, info in DRUGS.items():
        lk[generic] = generic
        for brand in info.get("brands", []):
            lk[brand.lower()] = generic
    # longest names first so "potassium chloride" wins over anything shorter
    return dict(sorted(lk.items(), key=lambda kv: -len(kv[0])))


LOOKUP = _build_lookup()


def normalize_name(raw: str) -> str | None:
    """Brand or messy name -> generic name, or None if we don't recognise it."""
    cleaned = re.sub(r"[^a-z\s\-]", " ", raw.lower())
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    for key, generic in LOOKUP.items():
        if re.search(rf"\b{re.escape(key)}\b", cleaned):
            return generic
    return None


def identify(raw: str) -> list[str]:
    """Every generic ingredient mentioned in a medicine name. Curated names first, then DDInter's 2,283."""
    found: list[str] = []
    first = normalize_name(raw)
    if first:
        found.append(first)
    if USE_DDINTER:
        dd = ddinter.get()
        for i in dd.find_drugs(raw):
            n = dd.name(i)
            if n not in found:
                found.append(n)
    return found


def _drug_class(generic: str) -> str | None:
    cls = DRUGS.get(generic, {}).get("class")
    if cls or not USE_DDINTER:
        return cls
    dd = ddinter.get()
    i = dd.by_name.get(generic)
    return dd.family(i) if i is not None else None


def _matches(token: str, generic: str) -> bool:
    if token.startswith("class:"):
        return _drug_class(generic) == token[6:]
    return token == generic


def _conditions_text(case: Case) -> str:
    return " ".join(case.patient.get("conditions", [])).lower()


def parse_frequency(freq: str):
    s = freq.lower()
    if "as needed" in s or "prn" in s:
        return "prn"
    if "week" in s:
        return "weekly"
    if re.search(r"four times|qid|every 6", s):
        return 4
    if re.search(r"three times|tid|every 8", s):
        return 3
    if re.search(r"twice|bid|every 12|two times", s):
        return 2
    if "bedtime" in s or "night" in s:
        return "bedtime"
    return 1


class ToolBox:
    """Holds one case plus everything the agent has learned about it so far."""

    def __init__(self, case: Case):
        self.case = case
        for m in case.discharge_meds + case.home_meds:
            ids = identify(m.name)
            m.generic = ids[0] if ids else None
            m.extra = ids[1:]
        self.state: dict[str, Any] = {
            "reconciliation": None,
            "interactions": None,
            "allergies": None,
            "risks": None,
            "schedule": None,
            "warning_signs": None,
            "escalations": [],
            "plan": None,
        }
        self.trace: list[dict] = []

    # ------------------------------------------------------------------ dispatch
    def call(self, name: str, args: dict | None = None) -> dict:
        args = args or {}
        fn = getattr(self, f"tool_{name}", None)
        if fn is None:
            out = {"error": f"unknown tool '{name}'"}
        else:
            try:
                out = fn(**args)
            except TypeError as e:
                out = {"error": f"bad arguments for {name}: {e}"}
        self.trace.append({"tool": name, "args": args, "summary": self._summarise(name, out)})
        return out

    @staticmethod
    def _summarise(name: str, out: dict) -> str:
        if "error" in out:
            return f"error: {out['error']}"
        if name == "check_interactions":
            n_major = sum(1 for f in out["findings"] if f["severity"] == "major")
            return f"{len(out['findings'])} findings ({n_major} major) from {out['pairs_examined']} pairs examined"
        if name in ("check_allergies", "check_patient_risks"):
            return f"{len(out['findings'])} findings"
        if name == "reconcile_medications":
            c = out["counts"]
            return ", ".join(f"{v} {k}" for k, v in c.items() if v)
        if name == "escalate":
            return f"{out['severity']} escalation logged"
        return "ok"

    # ------------------------------------------------------------------ helpers
    def _active(self) -> list[tuple[str, bool]]:
        """(generic_or_name, is_unresolved_home_med) for every medicine we should reason about."""
        rec = self.state["reconciliation"] or self.tool_reconcile_medications()
        out = []
        for m in self.case.discharge_meds:
            out += [(k, False) for k in [m.key, *m.extra]]
        for hm in self.case.home_meds:
            if any(x["key"] == hm.key for x in rec["missing_from_discharge"]):
                out += [(k, True) for k in [hm.key, *hm.extra]]
        seen, uniq = set(), []
        for k, h in out:
            if k not in seen:
                seen.add(k); uniq.append((k, h))
        return uniq

    # ------------------------------------------------------------------ tools
    def tool_get_case_overview(self) -> dict:
        p = self.case.patient
        return {
            "case_id": self.case.case_id,
            "patient": {k: p.get(k) for k in ("first_name", "age", "conditions", "allergies", "egfr")},
            "discharge_notes": self.case.discharge_notes,
            "follow_ups": self.case.follow_ups,
            "n_discharge_meds": len(self.case.discharge_meds),
            "n_home_meds": len(self.case.home_meds),
            "unrecognised_medicines": [m.name for m in self.case.discharge_meds + self.case.home_meds if not m.generic],
        }

    def tool_lookup_medication(self, name: str) -> dict:
        generic = normalize_name(name)
        if generic:
            info = DRUGS[generic]
            return {"found": True, "generic": generic, **{k: info[k] for k in ("class", "purpose", "tip", "food")}}
        ids = identify(name)
        if ids and USE_DDINTER:
            dd = ddinter.get(); d = dd.drugs[dd.by_name[ids[0]]]
            return {"found": True, "generic": ids[0], "atc": d["atc"], "brands": d["brands"][:6],
                    "note": "Interaction data available; no plain-language tip on file. Ask a pharmacist."}
        return {"found": False, "note": "Not in the knowledge base. Ask a pharmacist to verify."}

    def tool_reconcile_medications(self) -> dict:
        def group(meds):
            g: dict[str, list[Med]] = {}
            for m in meds:
                g.setdefault(m.key, []).append(m)
            return g
        home, dis = group(self.case.home_meds), group(self.case.discharge_meds)
        norm = lambda s: re.sub(r"\s+", "", s.lower())
        sig = lambda ms: sorted(norm(f"{m.dose} {m.frequency}") for m in ms)
        text = lambda ms: " + ".join(f"{m.dose} {m.frequency}".strip() for m in ms)
        label = lambda ms: ms[0].label
        new, continued, changed, missing = [], [], [], []
        for k, ms in dis.items():
            if k not in home:
                new.append({"key": k, "name": label(ms), "dose": ms[0].dose, "frequency": ms[0].frequency})
            elif sig(home[k]) != sig(ms):
                changed.append({"key": k, "name": label(ms), "from": text(home[k]), "to": text(ms)})
            else:
                continued.append({"key": k, "name": label(ms), "dose": ms[0].dose, "frequency": ms[0].frequency})
        for k, hs in home.items():
            if k not in dis:
                missing.append({"key": k, "name": label(hs), "dose": hs[0].dose, "frequency": hs[0].frequency})
        out = {
            "new": new, "continued": continued, "changed": changed,
            "missing_from_discharge": missing,
            "counts": {"new": len(new), "changed": len(changed), "continued": len(continued), "missing_from_discharge": len(missing)},
        }
        self.state["reconciliation"] = out
        return out

    def tool_check_interactions(self) -> dict:
        active = self._active()
        label = lambda k: k.title()
        dd = ddinter.get() if USE_DDINTER else None
        default_advice = {
            "major": "Ask the prescriber or pharmacist whether this combination is intended and how it will be monitored.",
            "moderate": "Mention it to your pharmacist. Monitoring or a dose change may be needed.",
            "minor": "Usually manageable. Just be aware of it.",
        }
        findings, seen = [], set()
        for (a, a_home), (b, b_home) in itertools.combinations(active, 2):
            pair = frozenset((a, b))
            if a == b or pair in seen:
                continue
            curated = next((r for r in INTERACTIONS
                            if (_matches(r["a"], a) and _matches(r["b"], b)) or (_matches(r["a"], b) and _matches(r["b"], a))), None)
            ref = None
            if dd:
                ia, ib = dd.by_name.get(a), dd.by_name.get(b)
                if ia is not None and ib is not None:
                    ref = dd.pair(ia, ib)
                    if ref and ref["severity"] == "unknown":
                        ref = None
            if not curated and not ref:
                continue
            seen.add(pair)
            sev = max([x for x in (curated and curated["severity"], ref and ref["severity"]) if x], key=SEV_RANK.get)
            sources = (["curated"] if curated else []) + (["DDInter 2.0"] if ref else [])
            unresolved = a_home or b_home
            if unresolved:
                home_med, other = (a, b) if a_home else (b, a)
                question = (f"I used to take {label(home_med)} at home and it is not on my discharge list. "
                            f"Should I keep taking it, given that I'm now on {label(other)}?")
            else:
                question = (f"I was prescribed both {label(a)} and {label(b)}. "
                            f"Is that combination intended, and how will I be monitored?")
            findings.append({
                "type": "interaction", "drugs": sorted((a, b)), "severity": sev,
                "effect": curated["effect"] if curated else dd_short(ref["mechanism"]),
                "mechanism": dd_short(ref["mechanism"]) if ref else "",
                "advice": curated["advice"] if curated else default_advice[sev],
                "sources": sources, "involves_unresolved_home_med": unresolved, "question": question,
            })
        # therapeutic duplication (two medicines of the same family)
        by_class: dict[str, list[str]] = {}
        for k, _ in active:
            c = _drug_class(k)
            if c in DUPLICATE_CLASSES:
                by_class.setdefault(c, []).append(k)
        for c, members in by_class.items():
            if len(members) > 1:
                names = " and ".join(label(m) for m in members)
                findings.append({
                    "type": "duplicate_therapy", "drugs": members, "severity": "moderate",
                    "effect": f"{names} are both in the same medicine family ({c.replace('_', ' ')}).",
                    "mechanism": "", "advice": "Doubling up on a family of medicines is rarely intended.",
                    "sources": ["curated"], "involves_unresolved_home_med": False,
                    "question": f"{names} seem to do a similar job. Do I really need both?",
                })
        # the same ingredient written on the discharge list more than once (two strengths, or inside a combination pill)
        entries: dict[str, list[str]] = {}
        for m in self.case.discharge_meds:
            for k in dict.fromkeys([m.key, *m.extra]):
                entries.setdefault(k, []).append(m.label + (f" {m.dose}" if m.dose else ""))
        for k, lines in entries.items():
            if len(lines) > 1 and k in DRUGS or (len(lines) > 1 and USE_DDINTER and k in ddinter.get().by_name):
                findings.append({
                    "type": "duplicate_entry", "drugs": [k], "severity": "moderate",
                    "effect": f"{k.title()} is listed {len(lines)} times ({'; '.join(lines)}). Risk of taking it twice.",
                    "mechanism": "", "advice": "Confirm which single entry is correct.", "sources": ["curated"],
                    "involves_unresolved_home_med": False,
                    "question": f"{k.title()} appears more than once on my list. Which one should I take?",
                })
        findings.sort(key=lambda f: (-SEV_RANK[f["severity"]], "curated" not in f["sources"]))
        out = {"findings": findings, "checked_medicines": [k for k, _ in active],
               "pairs_examined": len(active) * (len(active) - 1) // 2}
        self.state["interactions"] = out
        return out

    def tool_check_allergies(self) -> dict:
        findings = []
        allergies = [a.lower() for a in self.case.patient.get("allergies", [])]
        for allergy in allergies:
            blocked_classes, blocked_drugs = set(), set()
            for key, rule in ALLERGY_MAP.items():
                if key in allergy:
                    blocked_classes.update(rule["classes"])
                    blocked_drugs.update(rule["drugs"])
            allergen_ids = set(identify(allergy))            # "Penicillin V" -> phenoxymethylpenicillin, etc.
            penicillin_family = "penicillin" in allergy or any(a.endswith("cillin") for a in allergen_ids)
            for k, is_home in self._active():
                if (k in blocked_drugs or _drug_class(k) in blocked_classes or k in allergy or k in allergen_ids
                        or (penicillin_family and k.endswith("cillin"))):
                    findings.append({
                        "type": "allergy", "severity": "major", "drugs": [k], "allergy": allergy,
                        "effect": f"Recorded allergy to '{allergy}', and {k.title()} is on the list.",
                        "advice": "Do not start this one until the prescriber or pharmacist confirms it is safe.",
                        "question": f"My chart says I'm allergic to {allergy}. Is {k.title()} really safe for me?",
                    })
        out = {"findings": findings, "allergies_on_file": allergies}
        self.state["allergies"] = out
        return out

    def tool_check_patient_risks(self) -> dict:
        p = self.case.patient
        age = p.get("age") or 0
        egfr = p.get("egfr")
        cond = _conditions_text(self.case)
        keys = [k for k, _ in self._active()]
        classes = {_drug_class(k) for k in keys}
        findings = []

        def add(sev, title, detail, question):
            findings.append({"type": "patient_risk", "severity": sev, "title": title,
                             "effect": detail, "advice": "", "question": question, "drugs": []})

        if "nsaid" in classes and age >= 65:
            add("moderate", "Pain-relief tablets at an older age",
                "NSAIDs (like ibuprofen) raise the risk of stomach bleeding, kidney trouble and heart problems from about age 65.",
                "Is there a safer pain option for me than an anti-inflammatory like ibuprofen?")
        if "nsaid" in classes and "heart failure" in cond:
            add("major", "NSAID with heart failure",
                "NSAIDs make the body hold on to salt and water and can trigger heart failure to flare.",
                "I have heart failure. Should I avoid ibuprofen and similar medicines completely?")
        if "nsaid" in classes and egfr is not None and egfr < 60:
            add("major" if egfr < 30 else "moderate", "NSAID with reduced kidney function",
                f"Kidney function (eGFR {egfr}) is reduced, and NSAIDs can reduce it further.",
                "With my kidney function, is it safe to use anti-inflammatory pain tablets?")
        if "metformin" in keys and egfr is not None:
            if egfr < 30:
                add("major", "Metformin with very low kidney function",
                    f"eGFR is {egfr}. Metformin is generally not recommended below 30 because of a rare but serious acid build-up.",
                    f"My kidney number (eGFR) is {egfr}. Is metformin still right for me?")
            elif egfr < 45:
                add("moderate", "Metformin with reduced kidney function",
                    f"eGFR is {egfr}. The dose is usually reduced in this range.",
                    "Has my metformin dose been adjusted for my kidney function?")
        if "spironolactone" in keys and egfr is not None and egfr < 30:
            add("major", "Spironolactone with very low kidney function",
                "High risk of dangerously high potassium.",
                "With my kidney function, how often will my potassium be checked on spironolactone?")
        if "tramadol" in keys and age >= 65:
            add("moderate", "Tramadol at an older age",
                "Higher risk of dizziness, confusion and falls.",
                "Is the tramadol dose appropriate for my age, and how long should I take it?")
        if len(keys) >= 8:
            add("moderate", "Lots of medicines at once",
                f"{len(keys)} medicines are in play. The chance of mix-ups and side effects rises with each one.",
                "Could a pharmacist do a full review of my medicines within the next couple of weeks?")
        if USE_DDINTER:
            dd = ddinter.get()
            done = set()
            for k in keys:
                i = dd.by_name.get(k)
                if i is None:
                    continue
                for cond, sev, note in dd.disease_rows(i, cond):
                    if (k, cond) in done:
                        continue
                    done.add((k, cond))
                    findings.append({
                        "type": "drug_condition", "severity": sev, "drugs": [k],
                        "title": f"{k.title()} with {cond.lower()}", "effect": dd_short(note), "advice": "",
                        "sources": ["DDInter 2.0"],
                        "question": f"Because of my {cond.lower()}, is {k.title()} still the right choice for me?",
                    })
        findings.sort(key=lambda f: -SEV_RANK[f["severity"]])
        out = {"findings": findings}
        self.state["risks"] = out
        return out

    def tool_build_schedule(self) -> dict:
        slots: dict[str, list[dict]] = {}
        as_needed, weekly = [], []
        keys_present = {m.key for m in self.case.discharge_meds}

        def put(time: str, m: Med, extra: str = ""):
            info = DRUGS.get(m.key, {})
            bits = [b for b in [
                {"with food": "with food", "empty stomach": "on an empty stomach"}.get(info.get("food", "any"), ""),
                extra,
            ] if b]
            slots.setdefault(time, []).append({
                "name": m.label, "dose": m.dose, "instruction": ", ".join(bits),
            })

        for m in self.case.discharge_meds:
            f = parse_frequency(m.frequency)
            pref = DRUGS.get(m.key, {}).get("timing", "any")
            base = {"morning": "08:00", "evening": "20:00", "any": "08:00"}.get(pref, "08:00")
            if f == "prn":
                as_needed.append({"name": m.label, "dose": m.dose, "instruction": m.frequency})
            elif f == "weekly":
                weekly.append({"name": m.label, "dose": m.dose, "instruction": m.frequency})
            elif f == "bedtime":
                put("22:00", m)
            elif f == 1:
                if m.key == "calcium carbonate" and "levothyroxine" in keys_present:
                    put("20:00", m, "at least 4 hours after your thyroid pill")
                else:
                    put(base, m)
            elif f == 2:
                put("08:00", m); put("20:00", m)
            elif f == 3:
                put("08:00", m); put("14:00", m); put("20:00", m)
            elif f == 4:
                for t in ("08:00", "12:00", "16:00", "20:00"):
                    put(t, m)
        out = {
            "daily": [{"time": t, "medicines": slots[t]} for t in sorted(slots)],
            "as_needed": as_needed,
            "weekly": weekly,
        }
        self.state["schedule"] = out
        return out

    def tool_get_warning_signs(self) -> dict:
        cond = _conditions_text(self.case)
        classes = {_drug_class(m.key) for m in self.case.discharge_meds}
        emergency = list(WARNINGS["general"]["emergency"])
        call = list(WARNINGS["general"]["call_doctor"])
        for key, w in WARNINGS["conditions"].items():
            if key in cond:
                emergency += w["emergency"]; call += w["call_doctor"]
        for c in classes:
            w = WARNINGS["drug_classes"].get(c)
            if w:
                emergency += w["emergency"]; call += w["call_doctor"]
        dedup = lambda xs: list(dict.fromkeys(xs))
        out = {"emergency": dedup(emergency), "call_doctor": dedup(call)}
        self.state["warning_signs"] = out
        return out

    def tool_escalate(self, reason: str, severity: str = "urgent") -> dict:
        severity = severity if severity in ("urgent", "soon") else "urgent"
        entry = {"reason": reason, "severity": severity, "by": "agent"}
        self.state["escalations"].append(entry)
        return {"logged": True, "severity": severity,
                "note": "A clinician should be contacted before the patient starts the affected medicine(s)."}

    def tool_submit_plan(self, summary_plain: str, questions_for_doctor: list, notes: str = "") -> dict:
        self.state["plan"] = {
            "summary_plain": summary_plain,
            "questions_for_doctor": [q for q in questions_for_doctor if isinstance(q, str)],
            "notes": notes,
        }
        return {"accepted": True}


# --------------------------------------------------------------------------- schemas for the LLM
def _schema(name, desc, props=None, required=None):
    return {"name": name, "description": desc,
            "input_schema": {"type": "object", "properties": props or {}, "required": required or []}}


TOOL_SCHEMAS = [
    _schema("get_case_overview", "Patient basics, discharge notes, follow-ups and any medicines the system does not recognise. Call this first."),
    _schema("lookup_medication", "Plain-language purpose and practical tip for one medicine.",
            {"name": {"type": "string"}}, ["name"]),
    _schema("reconcile_medications", "Compare home medicines with the discharge list: new, changed, continued, and home medicines missing from the discharge list."),
    _schema("check_interactions", "Drug-drug interactions and duplicate therapy across the discharge list plus any home medicines not explicitly stopped."),
    _schema("check_allergies", "Check every medicine against the patient's recorded allergies."),
    _schema("check_patient_risks", "Risks that depend on the patient (age, kidney function, conditions)."),
    _schema("build_schedule", "Build a simple daily timetable from the discharge medicines."),
    _schema("get_warning_signs", "Tailored list of symptoms that mean 'call the doctor' vs 'call emergency services'."),
    _schema("escalate", "Flag that a clinician must be contacted before the patient proceeds. Use for anything major.",
            {"reason": {"type": "string"}, "severity": {"type": "string", "enum": ["urgent", "soon"]}}, ["reason"]),
    _schema("submit_plan", "Final step. Submit the plain-language summary and the questions for the doctor.",
            {"summary_plain": {"type": "string", "description": "5-10 sentences, reading level ~12 years old, no dosing advice."},
             "questions_for_doctor": {"type": "array", "items": {"type": "string"}},
             "notes": {"type": "string"}},
            ["summary_plain", "questions_for_doctor"]),
]
