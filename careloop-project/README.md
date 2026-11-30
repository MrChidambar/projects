# CareLoop 🩺

**An AI agent that reads hospital discharge medicines the way a careful pharmacist would, flags what looks dangerous, and explains the rest to the patient in plain words.**

![CareLoop cohort dashboard](docs/img/dashboard.png)

Here is the situation this project is about. Someone spends a few days in hospital. On the way out, a nurse hands them a stack of papers: new tablets, changed doses, a couple of old ones that quietly vanished from the list. They are tired, a bit scared, and possibly a bit confused. The next stop is a pharmacy and a kitchen table, with nobody around to explain any of it.

Medication problems around discharge are one of the better-documented reasons people end up back in hospital. (Search "medication reconciliation" and "readmission" for sources, and check them yourself before quoting any numbers.) CareLoop is my attempt at the small, boring, useful version of fixing that. It doesn't diagnose anything and it doesn't replace anyone. It does two things:

1. **Tells the care team what looks wrong**, loudly and at the top, before the patient starts taking everything.
2. **Tells the patient what's going on**, with a timetable, warning signs, and a list of questions worth asking.

> ⚠️ **A prototype for learning and demonstration.** It runs on real public drug-interaction data but *synthetic* patients. It is not medical advice and must not be used on real patients. See [docs/LIMITATIONS.md](docs/LIMITATIONS.md).

---

## What it looks like

**One patient, from the terminal:**

![One patient from the command line](docs/img/terminal_single.png)

**What the patient gets** (a self-contained HTML page that also prints cleanly). Margaret is 72, has atrial fibrillation, heart failure and kidney disease, and has just been started on warfarin:

![Patient report: alert and what changed](docs/img/report_top.png)

Look at the "Missing from discharge list" row. Ibuprofen isn't on her discharge list at all. It's something she takes at home for her knee, and a system that only reads the discharge list would never see it. That one case is the reason CareLoop reconciles first and checks second.

![Patient report: safety checks](docs/img/report_checks.png)

![Patient report: timetable, warning signs and questions](docs/img/report_bottom.png)

**A messier, more realistic case** from the synthetic hospital cohort: an 86-year-old on 18 medicines. Notice the escalation list is capped at five, with the rest rolled into one line, and the explanations are real monograph text from the interaction database:

![A real-world style case with 18 medicines](docs/img/real_world_case.png)

**A whole hospital's worth, in 4 seconds.** `careloop batch` screens an entire cohort and builds the dashboard at the top of this page:

![Batch run over 653 discharges](docs/img/terminal_batch.png)

---

## The data

I wanted this to run on something closer to real life than five hand-made patients, so:

| | |
|---|---|
| **Drug knowledge** | **DDInter 2.0**: 2,283 drugs, **295,184 interaction pairs** with severity and mechanism text, plus 8,346 drug-condition cautions. Real, published, public. |
| **Patients** | **Synthea**: 800 synthetic older adults (55-90), turned into **653 hospital discharges** from 474 patients, with real-style diagnoses, allergies, lab values (eGFR) and prescription histories. |
| **Hand-written layer** | Plain-language tips and warning signs for 23 common drugs, plus class-wide rules ("warfarin + *any* NSAID"). |

**I cannot give you real patient records**, and neither should anyone without proper approval. Real hospital data is protected by law and ethics rules. Synthea is the standard way to get realistic data without those problems.

Some honest notes about that data, because they matter:

- Synthea records the drug and strength but **not the dosing schedule**. The converter assigns a typical frequency, and each case marks it `"frequency assumed"`.
- Synthea's records are unrealistically tidy, so the converter **simulates documentation errors**: it silently drops a home medicine from ~12% of discharge lists and doubles a dose in ~8%, with a fixed seed, and logs what it did. Then the batch run checks whether CareLoop caught them (68/68 and 43/43). **That tests the plumbing, not clinical accuracy.** The check is deterministic code against discrepancies I created myself.
- Synthea is also quirky about prescriptions: about 28% of its discharges list one drug at several strengths at once (the old prescription is never ended). CareLoop flags these, and they inflate the moderate-finding counts below.
- Everything is documented, with citations and reproduction steps, in [DATA_SOURCES.md](DATA_SOURCES.md). The upstream project asks anyone reusing DDInter to confirm its terms fit their use. Please do that.

### What happened when I ran it on all 653 discharges

| | |
|---|---|
| Medicine pairs examined | **12,788** |
| Time for the whole cohort | **3.6 seconds** (about 5 ms per discharge) |
| Findings | 547 major · 3,407 moderate · 299 minor |
| Discharges with at least one major flag | **288 of 653 (44%)** |
| ...among discharges with 10+ medicines | **85 of 91 (93%)** |
| ...among discharges with 3 or fewer | 21 of 164 (13%) |
| Discharges with a home medicine missing from the list | 59 (9%) |
| Medicine lines recognised | 7,180 of 7,204 (99.7%) |

The charts tell the story: the more medicines someone goes home on, the more problems appear, which is the whole polypharmacy problem in one picture.

<p>
<img src="docs/img/polypharmacy.png" width="49%">
<img src="docs/img/majors_per_case.png" width="49%">
</p>
<p>
<img src="docs/img/top_pairs.png" width="49%">
<img src="docs/img/top_drugs.png" width="49%">
</p>

A thing I learned the awkward way: **44% is a lot of alerts.** Real clinicians suffer from alert fatigue, and an agent that cries wolf is worse than useless. That's why CareLoop ranks findings, lists only the top five escalations and rolls the rest into one line, and says plainly how many pairs it checked. I haven't tuned that threshold with clinicians, and it would need it. More in [docs/DESIGN_DECISIONS.md](docs/DESIGN_DECISIONS.md).

---

## What it actually does

Give it a case (patient basics, home medicines, discharge medicines, notes) and it will:

- **Reconcile** the lists: what's new, changed, unchanged, and what *silently disappeared*. It groups by ingredient, so two strengths of the same drug aren't mistaken for one.
- **Check interactions** between every pair, including home medicines that went missing (a patient never told to stop ibuprofen will probably keep taking it), combination pills (every ingredient), and the same medicine written twice on one list.
- **Check allergies**, including family-wide ones (a penicillin allergy catches any "-cillin").
- **Check patient-specific risks**: age, kidney function, heart failure, and drug-condition cautions matched to the patient's own diagnoses.
- **Build a daily timetable**, with small practical touches (keep the calcium antacid away from the thyroid pill).
- **List warning signs** for the patient's conditions and medicines, split into "call an ambulance" and "call the doctor today".
- **Escalate** anything major and draft **questions for the doctor**, with repeated questions merged (one question about ibuprofen, not four).

---

## Why "agent", and not just a script?

The checks themselves are plain deterministic code. They *should* be. You don't want a language model improvising whether two drugs are dangerous together.

What the agent adds is the part around that. It **decides what to investigate and in what order** by calling tools in a loop, **decides what deserves an escalation**, **writes the explanation** for a particular person (leading with the most dangerous issue), and **picks which questions are worth a patient's limited appointment time**.

| The tools decide | The model decides |
|---|---|
| What interacts with what | Which tools to run, and when |
| Whether an allergy conflicts | What to escalate |
| What a safe timetable looks like | How to explain it to a worried person |

The model is never the source of a medical fact. That one rule shaped the whole design.

---

## Quick start

Python 3.10+. **No API key needed to try it.**

```bash
git clone <your-repo-url> careloop && cd careloop
python -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# One patient, with a patient-friendly HTML page
python -m careloop run data/sample_cases/case_01_margaret.json --mode rules --html --out outputs/demo

# The whole 653-discharge cohort + dashboard (opens outputs/batch/dashboard.html)
python -m careloop batch data/synthea_cohort/cohort.jsonl.gz --out outputs/batch

# Tests
pytest -q
```

Open `outputs/demo/case01_margaret_plan.html` in a browser, then `outputs/batch/dashboard.html`. The highest-risk discharges are written out in full to `outputs/batch/highest_risk/`.

### Using Claude as the agent

```bash
cp .env.example .env              # put your key in it, then:
export ANTHROPIC_API_KEY=sk-ant-...
python -m careloop run data/sample_cases/case_01_margaret.json --mode llm --html
```

`--mode auto` (the default) uses Claude if a key is set and rules mode if not. If the API fails, CareLoop falls back to rules mode, because a patient should always get *a* plan. In LLM mode the agent's tool calls print as it works.

**Privacy:** in LLM mode, case data is sent to the model provider. That's fine for synthetic data. Real patient data would need proper agreements, consent and de-identification. Please don't point this at real records.

### Regenerate the screenshots

```bash
sudo apt install wkhtmltopdf   # provides wkhtmltoimage
python scripts/make_screenshots.py
```

---

## How it's put together

```
            ┌──────────────┐
 case(s) ───▶   Agent      │  Claude (llm mode) or fixed order (rules mode)
            │  tool loop   │
            └──────┬───────┘
                   │ calls
     ┌─────────────▼──────────────────────────────┐      ┌───────────────────────────────┐
     │ ToolBox                                    │─────▶│ DDInter 2.0: 295k pairs       │
     │  reconcile · interactions · allergies      │      │ + hand-written plain-language │
     │  patient risks · schedule · warning signs  │      │ layer (the ONLY source of     │
     │  escalate · submit_plan                    │      │ medical facts)                │
     └─────────────┬──────────────────────────────┘      └───────────────────────────────┘
                   │ state
            ┌──────▼───────┐
            │ Safety guard │  forces escalations, strips dosing advice
            └──────┬───────┘
                   │
            ┌──────▼───────┐
            │   Reports    │  .md · .html · .json · dashboard
            └──────────────┘
```

```
careloop/
  tools.py        the toolbox: every medical check lives here
  ddinter.py      loader + name matching for the 295k-pair interaction data
  agent.py        the Claude tool-use loop
  offline.py      rules mode: same tools, fixed order, template prose
  safety.py       guard that runs after any agent
  report.py / report_html.py   markdown and patient-friendly HTML
  evaluation.py   cohort screening, stats, charts, dashboard
  pipeline.py · cli.py
  knowledge/      hand-written layer + ddinter/ (2.3 MB, real data)
data/sample_cases/    3 hand-made patients with known problems
data/synthea_cohort/  653 realistic synthetic discharges
scripts/              build the data bundle, convert Synthea, make screenshots
tests/                38 tests
docs/                 architecture, design decisions, limitations, screenshots
```

### The safety guard (my favourite part)

The guard runs after the agent finishes, whichever agent it was:

1. **If there's a major finding and nobody escalated it, the guard escalates.** A forgetful model can't quietly let a dangerous combination through.
2. **If any patient-facing text tells someone to start, stop, skip or change a dose, that sentence is removed.** Dose changes are for clinicians.

Both are tested against a deliberately misbehaving fake model (`tests/test_llm_loop.py`). I wanted the safety to hold even when the model doesn't behave.

---

## Bugs the bigger data found

Running on 653 real-style discharges instead of 3 hand-made ones was humbling, in a useful way:

- **Reconciliation missed 9 of 53 omissions.** Patients with two strengths of the same drug collapsed into one entry, hiding the change. Fixed by comparing per ingredient (now 53/53), and the investigation produced a new check for the same medicine written twice on one list.
- **The same ibuprofen question appeared four times** in one report. The screenshot made it obvious. Now merged into one.
- **A penicillin allergy didn't catch "Penicillin V Potassium"**, because the database files it as phenoxymethylpenicillin. Fixed with ingredient resolution and family-wide matching.
- **Supplements** (iron, vitamin B12) weren't recognised under the names a hospital would use. Added an alias table.
- **180 of the 653 discharges (28%) list the same drug more than once**, for example Simvastatin 10 mg, 20 mg and 40 mg all "active". That is mostly a Synthea quirk (it doesn't end the old prescription when a dose changes), but it is exactly the sort of double-entry a real list can contain, and CareLoop now flags it. It also pads the moderate-finding counts, so read those numbers with that in mind.

---

## What I'd build next

1. **Evaluate with clinicians.** A set of cases with known problems, labelled by pharmacists, to measure real recall and precision instead of the plumbing check above.
2. **Tune alerting.** Decide with clinicians which "major" pairs are routinely intentional and should be downgraded in context (e.g. dual antiplatelets after a stent).
3. **Dose-level checks.** Renal dose adjustments, maximum daily doses, strength-dependent rules like simvastatin with amlodipine.
4. **Reading real discharge summaries** (PDFs, free text), with a verification step so a misread dose never goes unchecked. This is the hard part in practice.
5. **Friendlier wording everywhere.** Only 23 drugs have hand-written patient-friendly text; the rest show clinician-level monograph wording unless the LLM rephrases it.
6. **Multilingual, large-print output** and a **pharmacist review step** before anything reaches a patient.

---

## Tests

```bash
pytest -q        # 38 tests, no network needed
```

They cover name matching (brands, combination pills, aliases), reconciliation, allergies, kidney and condition rules, the schedule, the guard, the escalation cap, the HTML report, the full 653-case cohort run, and the whole LLM loop against a scripted fake client.

One honest caveat: the LLM path is tested with a fake client, not a live model, so the loop logic and the guard are verified, but the quality of Claude's prose is something you should judge yourself.

---

## Data, credits and licence

Interaction data: **DDInter 2.0** (Xiong et al., *Nucleic Acids Research* 2025), via the OpenMRS DDI knowledge base (MPL-2.0). Synthetic patients: **Synthea** (Walonoski et al., *JAMIA* 2018, Apache-2.0). Full citations and terms in [DATA_SOURCES.md](DATA_SOURCES.md).

CareLoop's own code is MIT-licensed (see `LICENSE`). The bundled DDInter files under `careloop/knowledge/ddinter/` remain under MPL-2.0.

Ideas, issues and criticism are welcome, especially from anyone with clinical or pharmacy experience who can tell me what I've got wrong.
