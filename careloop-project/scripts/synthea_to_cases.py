"""
Turn Synthea's CSV export into CareLoop discharge cases.

For every inpatient stay:
  home medicines      = prescriptions active when the patient was admitted
  discharge medicines = prescriptions active when the patient left (including ones started in hospital)
  conditions          = active "(disorder)" diagnoses at discharge
  allergies           = active allergies at discharge
  eGFR                = most recent creatinine-based eGFR (LOINC 33914-3) before discharge, if any

ASSUMPTION (be honest about it): Synthea records the drug and strength but not the dosing schedule,
so the "frequency" field is assigned from typical use. It is NOT taken from Synthea.

Usage:
    python scripts/synthea_to_cases.py /path/to/synthea/output/csv data/synthea_cohort/cohort.jsonl.gz [--max 400]
"""
from __future__ import annotations

import argparse
import csv
import gzip
import json
import random
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path

TYPICAL_FREQ = {
    "warfarin": "once daily", "amoxicillin": "three times daily", "penicillin": "four times daily",
    "metformin": "twice daily", "simvastatin": "once daily at bedtime", "atorvastatin": "once daily at bedtime",
    "acetaminophen": "as needed for pain", "ibuprofen": "as needed for pain", "naproxen": "twice daily",
    "nitroglycerin": "as needed for chest pain", "epinephrine": "as needed for severe allergic reaction",
    "albuterol": "as needed for wheeze", "insulin": "twice daily", "furosemide": "once daily",
    "metoprolol": "twice daily", "clopidogrel": "once daily", "hydrochlorothiazide": "once daily",
    "ibuprofen": "as needed for pain", "oxycodone": "as needed for pain", "tramadol": "as needed for pain",
    "cephalexin": "four times daily", "azithromycin": "once daily", "ciprofloxacin": "twice daily",
    "prednisone": "once daily", "levothyroxine": "once daily",
}


def parse_dt(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).replace(tzinfo=None) if "T" in s else datetime.fromisoformat(s)


def strength(desc: str) -> str:
    m = re.search(r"\d[\d.,]*\s*(?:MG|MCG|UNT|G|MEQ)(?:/\s*(?:\d+\s*)?(?:ML|HR|ACTUAT|MG|L))?", desc, re.I)
    return m.group(0).strip() if m else ""


def frequency(desc: str) -> str:
    d = desc.lower()
    for key, f in TYPICAL_FREQ.items():
        if key in d:
            return f
    if "extended release" in d or "24 hr" in d:
        return "once daily"
    return "once daily"


def clean_name(s: str) -> str:
    return re.sub(r"\d+", "", s).strip()


def rows(path: Path):
    with open(path, newline="", encoding="utf-8") as f:
        yield from csv.DictReader(f)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("csv_dir"); ap.add_argument("out"); ap.add_argument("--max", type=int, default=10_000)
    ap.add_argument("--inject", type=int, default=7, help="seed for simulated documentation discrepancies (0 = none)")
    a = ap.parse_args()
    d = Path(a.csv_dir)

    patients = {r["Id"]: r for r in rows(d / "patients.csv")}
    stays = defaultdict(list)
    for r in rows(d / "encounters.csv"):
        if r["ENCOUNTERCLASS"] == "inpatient" and r["STOP"] and r["PATIENT"] in patients:
            stays[r["PATIENT"]].append((parse_dt(r["START"]), parse_dt(r["STOP"]), r))
    meds, conds, allergies, egfr = defaultdict(list), defaultdict(list), defaultdict(list), defaultdict(list)
    for r in rows(d / "medications.csv"):
        if r["PATIENT"] in stays:
            meds[r["PATIENT"]].append((parse_dt(r["START"]), parse_dt(r["STOP"]) if r["STOP"] else None, r["DESCRIPTION"]))
    for r in rows(d / "conditions.csv"):
        if r["PATIENT"] in stays and r["DESCRIPTION"].endswith("(disorder)"):
            conds[r["PATIENT"]].append((parse_dt(r["START"]), parse_dt(r["STOP"]) if r["STOP"] else None, r["DESCRIPTION"][:-11]))
    for r in rows(d / "allergies.csv"):
        if r["PATIENT"] in stays and r["CATEGORY"] == "medication":
            allergies[r["PATIENT"]].append((parse_dt(r["START"]), parse_dt(r["STOP"]) if r["STOP"] else None, r["DESCRIPTION"]))
    for r in rows(d / "observations.csv"):
        if r["CODE"] == "33914-3" and r["PATIENT"] in stays:
            try:
                egfr[r["PATIENT"]].append((parse_dt(r["DATE"]), float(r["VALUE"])))
            except ValueError:
                pass

    active = lambda items, t: [x for x in items if x[0] <= t and (x[1] is None or x[1] > t)]
    cases, n = [], 0
    for pid, ss in stays.items():
        p = patients[pid]
        for start, stop, enc in sorted(ss):
            home = active(meds[pid], start)
            dis = active(meds[pid], stop)
            if not dis:
                continue
            labs = [v for t, v in egfr[pid] if t <= stop]
            age = (stop - parse_dt(p["BIRTHDATE"])).days // 365
            seen_dis, seen_home = set(), set()
            n += 1
            home_l = [{"name": desc, "dose": strength(desc), "frequency": frequency(desc), "note": "frequency assumed"}
                      for _, _, desc in home if not (desc in seen_home or seen_home.add(desc))]
            dis_l = [{"name": desc, "dose": strength(desc), "frequency": frequency(desc), "note": "frequency assumed"}
                     for _, _, desc in dis if not (desc in seen_dis or seen_dis.add(desc))]
            injected = []
            if a.inject:
                rng = random.Random(a.inject * 100_003 + n)
                both = [m for m in dis_l if any(h["name"] == m["name"] for h in home_l)]
                if both and rng.random() < 0.12:           # a home medicine silently falls off the discharge list
                    m = rng.choice(both); dis_l.remove(m); both.remove(m)
                    injected.append({"type": "omitted_from_discharge", "medicine": m["name"]})
                dosed = [m for m in both if re.match(r"\d+(\.\d+)?", m["dose"])]
                if dosed and rng.random() < 0.08:          # a dose is changed on the discharge list
                    m = rng.choice(dosed)
                    num = float(re.match(r"\d+(\.\d+)?", m["dose"]).group(0))
                    new = m["dose"].replace(re.match(r"\d+(\.\d+)?", m["dose"]).group(0), f"{num * 2:g}", 1)
                    injected.append({"type": "dose_changed", "medicine": m["name"], "from": m["dose"], "to": new})
                    m["dose"] = new
            case = {
                "case_id": f"syn_{n:04d}",
                "patient": {
                    "first_name": clean_name(p["FIRST"]), "age": age, "sex": p["GENDER"],
                    "conditions": sorted({c[2] for c in active(conds[pid], stop)}),
                    "allergies": sorted({x[2] for x in active(allergies[pid], stop)}),
                    "egfr": round(labs[-1]) if labs else None,
                },
                "discharge_notes": f"Inpatient stay {start.date()} to {stop.date()} ({max((stop-start).days,1)} day(s)). "
                                   f"Reason: {enc['REASONDESCRIPTION'] or 'not recorded'}.",
                "home_medications": home_l,
                "discharge_medications": dis_l[:20],
                "follow_ups": ["Primary care review within 7 days"],
                "source": {"generator": "Synthea", "patient_id": pid},
                "injected": injected,
            }
            cases.append(case)
    cases = cases[: a.max]
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(a.out, "wt", encoding="utf-8") as f:
        for c in cases:
            f.write(json.dumps(c) + "\n")
    print(f"{len(cases)} discharge cases from {len(stays)} patients -> {a.out}")


if __name__ == "__main__":
    main()
