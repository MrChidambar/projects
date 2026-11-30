# Data sources

CareLoop uses **real public drug knowledge** and **realistic synthetic patients**. It does not contain, and was never given, real patient records.

| What | Where it comes from | Size | Licence |
|---|---|---|---|
| Drug-drug interactions, with severity and mechanism text | **DDInter 2.0**, via the OpenMRS DDI knowledge base | 2,283 drugs, 295,184 interaction pairs | MPL-2.0 (packaging); underlying facts per DDInter's terms |
| Drug-disease cautions ("use with care in kidney disease") | DDInter 2.0, same source | 8,346 rows, 3,942 monograph notes | same |
| Synthetic patients and hospital stays | **Synthea** | 800 patients, 474 with a hospital stay, 653 discharges | Apache-2.0 |
| Plain-language medicine tips, warning signs, extra interaction rules | Hand-written (`careloop/knowledge/*.json`) | 23 drugs, 18 rules | MIT (this project) |

## Citations

- **DDInter 2.0:** Xiong G, et al. *DDInter 2.0: an enhanced drug interaction resource with expanded data coverage, new interaction types, and improved user interface.* Nucleic Acids Research. 2025;53(D1):D1356-D1364. https://ddinter2.scbdd.com/
- **OpenMRS DDI knowledge base** (the reformatted JSON used as the source): https://github.com/pbiondich/openmrs-ddi-knowledge-base (MPL-2.0)
- **Synthea:** Walonoski J, et al. *Synthea: An approach, method, and software mechanism for generating synthetic patients and the synthetic electronic health care record.* JAMIA. 2018;25(3):230-238. https://github.com/synthetichealth/synthea

The upstream project notes that DDInter is an academic database rather than a government-agency product, and asks anyone reusing the data to confirm DDInter's current terms of use fit their own context. **Please do that before using this data for anything beyond learning or a portfolio.**

## How the data was built (reproducible)

```bash
# 1. Interaction knowledge -> compact bundle shipped in careloop/knowledge/ddinter/ (2.3 MB total)
python scripts/build_ddinter_bundle.py          # downloads the source file and compacts it

# 2. Synthetic patients (needs Java 11+)
curl -L -o synthea.jar https://github.com/synthetichealth/synthea/releases/download/master-branch-latest/synthea-with-dependencies.jar
java -jar synthea.jar -s 42 -p 800 -a 55-90 \
     --exporter.csv.export=true --exporter.fhir.export=false \
     --generate.only_alive_patients=true --exporter.baseDirectory=./synthea_out

# 3. Turn Synthea stays into CareLoop discharge cases
python scripts/synthea_to_cases.py synthea_out/csv data/synthea_cohort/cohort.jsonl.gz
```

Synthea output depends on the Synthea version at download time (it is a moving "latest" build), so a fresh run may differ slightly from the cohort shipped here. The shipped `cohort.jsonl.gz` is the exact data every number in the README comes from.

## What the converter does, and the assumptions it makes

For each Synthea inpatient stay: *home medicines* are the prescriptions active at admission, *discharge medicines* are those active at discharge (including ones started during the stay), *conditions* and *allergies* are those active at discharge, and *eGFR* is the most recent creatinine-based value before discharge (when one exists).

Three things to know:

1. **Dosing schedules are assumed.** Synthea records the drug and strength, not "twice daily". The converter assigns a typical frequency by drug. Those entries carry `"note": "frequency assumed"`.
2. **Documentation discrepancies are simulated.** Synthea records are very tidy. Real discharge lists are not. With a fixed seed, the converter silently drops one continuing home medicine from ~12% of discharge lists and doubles one dose in ~8%, and records exactly what it did in each case's `injected` field. The batch run then checks whether CareLoop caught them (68/68 and 43/43). **That checks that the pipeline works, not that it is clinically accurate**, because the check is deterministic. See [docs/LIMITATIONS.md](docs/LIMITATIONS.md).
3. **Synthea is a simulation.** It produces plausible medical histories, not true ones. Some of its prescribing patterns are odd (it sometimes gives two statins at once, for instance). CareLoop flags exactly those, which makes for a fun demo and a bad guide to real prescribing habits.
