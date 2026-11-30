"""
Loader for the bundled DDInter 2.0 data: 2,283 drugs, 295,184 interaction pairs, 8,346 drug-disease rows.

Source: DDInter 2.0 (Xiong G, et al. Nucleic Acids Res. 2025;53(D1):D1356-D1364), via the OpenMRS
DDI knowledge base (MPL-2.0). See DATA_SOURCES.md for attribution and caveats.

Loading takes about a second, so it only happens the first time something asks for it.
"""
from __future__ import annotations

import gzip
import json
import re
from functools import lru_cache
from pathlib import Path

DIR = Path(__file__).parent / "knowledge" / "ddinter"
SEV_NAME = {0: "unknown", 1: "minor", 2: "moderate", 3: "major"}

# ATC prefixes -> plain family names, used for "two of the same kind" checks on drugs
# that are not in the small hand-curated file.
ATC_FAMILIES = [
    ("M01A", "nsaid"), ("C10AA", "statin"), ("N06AB", "ssri"), ("A02BC", "ppi"),
    ("N02A", "opioid"), ("C09A", "ace_inhibitor"), ("C09C", "arb"), ("C07A", "beta_blocker"),
    ("B01AC", "antiplatelet"), ("B01A", "anticoagulant"), ("C08C", "ccb"), ("N05BA", "benzodiazepine"),
    ("A10B", "oral_antidiabetic"), ("C03", "diuretic"),
]

# patient condition keyword -> DDInter condition names it should be checked against
CONDITION_MAP = {
    "kidney": ["Kidney Diseases", "Renal Insufficiency"], "renal": ["Kidney Diseases", "Renal Insufficiency"],
    "diabet": ["Diabetes Mellitus"], "heart failure": ["Heart Failure"], "hypertension": ["Hypertension"],
    "asthma": ["Asthma"], "epilep": ["Epilepsy", "Seizures"], "seizure": ["Seizures"],
    "depress": ["Depressive Disorder"], "hypothyroid": ["Hypothyroidism"], "ulcer": ["Peptic Ulcer"],
    "glaucoma": ["Glaucoma"], "atrial fib": ["Arrhythmias, Cardiac"], "arrhythm": ["Arrhythmias, Cardiac"],
    "coronary": ["Cardiovascular Diseases", "Heart Diseases"], "myocardial": ["Cardiovascular Diseases", "Heart Diseases"],
    "cardiac": ["Heart Diseases"], "liver": ["Liver Diseases", "Hepatic Insufficiency"],
    "hepat": ["Liver Diseases", "Hepatic Insufficiency"], "hyperlipid": ["Hyperlipidemias"],
    "hypercholesterol": ["Hyperlipidemias"], "copd": ["Lung Diseases", "Respiratory Insufficiency"],
    "pulmonary": ["Lung Diseases"], "gout": ["Gout"], "anemia": ["Hematologic Diseases"],
    "stroke": ["Cardiovascular Diseases"], "colitis": ["Colitis"], "psychosis": ["Psychotic Disorders"],
    "schizophren": ["Psychotic Disorders"], "myasthenia": ["Myasthenia Gravis"], "hypotension": ["Hypotension"],
}


# names clinicians and pharmacy systems use that DDInter files under a different name
ALIASES = {
    "penicillin v": "phenoxymethylpenicillin", "penicillin g": "benzylpenicillin",
    "ferrous sulfate": "iron", "ferrous sulphate": "iron", "vitamin b12": "cyanocobalamin",
    "vitamin b-12": "cyanocobalamin", "clavulanate": "clavulanic acid", "paracetamol": "acetaminophen",
    "epinephrine": "epinephrine", "adrenaline": "epinephrine", "salbutamol": "albuterol",
}


class DDInter:
    def __init__(self):
        with gzip.open(DIR / "drugs.json.gz", "rt", encoding="utf-8") as f:
            self.drugs = json.load(f)
        with gzip.open(DIR / "pairs.json.gz", "rt", encoding="utf-8") as f:
            raw = json.load(f)
        self.mech = raw["mech"]
        self.pairs: dict[tuple[int, int], tuple[int, int]] = {}
        for a, b, sev, m in raw["pairs"]:
            self.pairs[(a, b) if a < b else (b, a)] = (sev, m)
        with gzip.open(DIR / "drug_disease.json.gz", "rt", encoding="utf-8") as f:
            dd = json.load(f)
        self.notes = dd["notes"]
        self.disease_by_drug: dict[int, list] = {}
        for d, cond, sev, nid in dd["rows"]:
            self.disease_by_drug.setdefault(d, []).append((cond, sev, nid))

        self.by_name: dict[str, int] = {}
        for d in self.drugs:
            self.by_name[d["name"].lower()] = d["i"]
        for d in self.drugs:                      # brand names never override a real generic name
            for b in d["brands"]:
                self.by_name.setdefault(b.lower(), d["i"])
        for alias, target in ALIASES.items():
            if target in self.by_name:
                self.by_name.setdefault(alias, self.by_name[target])
        names = sorted(self.by_name, key=lambda n: -len(n))
        self._rx = re.compile(r"(?<![a-z])(" + "|".join(re.escape(n) for n in names if len(n) >= 4) + r")(?![a-z])")

    # ---- lookups -------------------------------------------------------------
    def find_drugs(self, text: str) -> list[int]:
        """All drugs mentioned in a free-text medicine name (combination pills give several)."""
        seen, out = set(), []
        for m in self._rx.finditer(text.lower()):
            i = self.by_name[m.group(1)]
            if i not in seen:
                seen.add(i)
                out.append(i)
        return out

    def name(self, i: int) -> str:
        return self.drugs[i]["name"].lower()

    def pair(self, a: int, b: int):
        hit = self.pairs.get((a, b) if a < b else (b, a))
        if not hit:
            return None
        sev, m = hit
        return {"severity": SEV_NAME[sev], "mechanism": self.mech[m] if m >= 0 else ""}

    def family(self, i: int) -> str | None:
        for atc in self.drugs[i]["atc"]:
            for prefix, fam in ATC_FAMILIES:
                if atc.startswith(prefix):
                    return fam
        return None

    def disease_rows(self, i: int, patient_conditions: str):
        """Drug-disease cautions that match a condition the patient actually has."""
        wanted = set()
        for key, names in CONDITION_MAP.items():
            if key in patient_conditions:
                wanted.update(names)
        for cond, sev, nid in self.disease_by_drug.get(i, []):
            if cond in wanted and sev >= 2:
                yield cond, SEV_NAME[sev], self.notes.get(str(nid), "")


@lru_cache(maxsize=1)
def get() -> DDInter:
    return DDInter()


def short(text: str, limit: int = 280) -> str:
    """First sentence or two of a long monograph paragraph."""
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(". "), cut.rfind("; "))
    return (cut[: end + 1] if end > 80 else cut.rsplit(" ", 1)[0] + "...")
