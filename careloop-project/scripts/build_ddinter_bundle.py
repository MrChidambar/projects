"""
Compact the public DDInter 2.0 drug-interaction data into the small files CareLoop ships with.

Source:  OpenMRS DDI knowledge base (MPL-2.0), a reformatting of DDInter 2.0
         https://github.com/pbiondich/openmrs-ddi-knowledge-base
Origin:  DDInter 2.0, Xiong G, et al. Nucleic Acids Res. 2025;53(D1):D1356-D1364 (https://ddinter2.scbdd.com/)

Usage:
    python scripts/build_ddinter_bundle.py                 # downloads the source (~35 MB)
    python scripts/build_ddinter_bundle.py path/to/ddi_knowledge_base.json
"""
from __future__ import annotations

import gzip
import json
import sys
import urllib.request
from pathlib import Path

URL = "https://raw.githubusercontent.com/pbiondich/openmrs-ddi-knowledge-base/main/out/ddi_knowledge_base.json"
OUT = Path(__file__).resolve().parent.parent / "careloop" / "knowledge" / "ddinter"
SEV = {"Unknown": 0, "Minor": 1, "Moderate": 2, "Major": 3}


def main() -> None:
    if len(sys.argv) > 1:
        raw = Path(sys.argv[1]).read_bytes()
    else:
        print("downloading source data ...")
        req = urllib.request.Request(URL, headers={"User-Agent": "careloop-build"})
        raw = urllib.request.urlopen(req, timeout=300).read()
    kb = json.loads(raw)

    # stable integer ids for drugs
    idx = {d["id"]: i for i, d in enumerate(kb["drugs"])}
    drugs = [{"i": idx[d["id"]], "name": d["name"], "rxcui": d.get("rxcui"),
              "atc": d.get("atc", []), "brands": d.get("brand_names", [])} for d in kb["drugs"]]

    # mechanisms: keep text once, reference by index
    mech_ids = {gid: n for n, gid in enumerate(kb["mechanisms"])}
    mech_text = [(kb["mechanisms"][g]["text"] or "") for g in kb["mechanisms"]]
    pairs = []
    for a, b, sev, gid in kb["interactions"]:
        pairs.append([idx[a], idx[b], SEV[sev], mech_ids.get(gid, -1)])

    notes = {k: v["text"] for k, v in kb["disease_notes"].items()}
    disease = [[idx[d], cond, SEV[sev], nid] for d, cond, sev, nid in kb["disease_interactions"]]

    OUT.mkdir(parents=True, exist_ok=True)
    def dump(name, obj):
        with gzip.open(OUT / name, "wt", encoding="utf-8", compresslevel=9) as f:
            json.dump(obj, f, separators=(",", ":"))
        print(f"  {name}: {(OUT / name).stat().st_size / 1e6:.2f} MB")
    dump("drugs.json.gz", drugs)
    dump("pairs.json.gz", {"mech": mech_text, "pairs": pairs})
    dump("drug_disease.json.gz", {"notes": notes, "rows": disease})
    print(f"done: {len(drugs)} drugs, {len(pairs):,} interaction pairs, {len(disease):,} drug-disease rows")


if __name__ == "__main__":
    main()
