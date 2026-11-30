# Architecture

## The flow

1. `cli.py` loads a case JSON into a `Case` (`models.py`).
2. `pipeline.analyze()` picks a mode:
   - `llm`: `agent.run_llm_agent` runs Claude in a tool-use loop.
   - `rules`: `offline.run_rules_agent` calls the same tools in a fixed order.
   - `auto`: `llm` if `ANTHROPIC_API_KEY` is set, otherwise `rules`.
3. Both produce a `ToolBox` whose `.state` holds every result, and whose `.trace` records every call.
4. `safety.enforce()` runs on the finished state.
5. `report.render_markdown()` writes the human-readable plan. The CLI also dumps `state.json`.

## Knowledge layers

1. `knowledge/*.json`: small hand-written layer with plain-language tips, class rules (e.g. warfarin + *any* NSAID), and warning signs.
2. `knowledge/ddinter/*.json.gz`: 2,283 drugs, 295,184 interaction pairs and 8,346 drug-condition cautions, loaded lazily by `ddinter.py` (about a second, once per process).

`check_interactions` looks at each medicine pair in both layers and merges them. The final severity is the higher of the two, curated wording wins when it exists, and DDInter's mechanism text fills the rest. Each finding records its `sources`.

## The toolbox

All tools live on `ToolBox` as `tool_<name>` methods and are dispatched by `ToolBox.call`. Each stores its result in `state`, which means:

- Tools can be called in any order. If a tool needs another's output (everything needs reconciliation), it computes it on demand.
- The model's context only needs the tool results it asked for.
- The final report is built from `state`, not from the model's prose. The model can't accidentally drop a finding from the report by forgetting to mention it.

| Tool | Purpose |
|---|---|
| `get_case_overview` | patient basics, notes, unrecognised medicines |
| `lookup_medication` | plain-language purpose and tip for one drug |
| `reconcile_medications` | new / changed / continued / missing-from-discharge, grouped **by ingredient** so two strengths of one drug are not collapsed |
| `check_interactions` | pairwise rules + duplicate therapy, over discharge meds **plus** unresolved home meds |
| `check_allergies` | allergy keyword to drug / class mapping |
| `check_patient_risks` | age and eGFR rules, plus DDInter drug-condition cautions that match the patient's diagnoses |
| `build_schedule` | timetable, with practical spacing rules |
| `get_warning_signs` | emergency vs same-day, by condition and drug class |
| `escalate` | log a "contact a clinician first" flag |
| `submit_plan` | the model's final summary and questions |

## Why "unresolved home medicines" are part of the checks

If a medicine is on the home list and absent from the discharge list, there are two possibilities: it was stopped deliberately, or it was forgotten. The patient has no way to tell which. So CareLoop treats it as *possibly still being taken*, checks it against everything, and tags the finding so the patient is told to ask. Missing a real interaction is worse than raising a question.

## Failure behaviour

| Failure | What happens |
|---|---|
| API key missing | rules mode |
| API/network/SDK error | fallback to rules mode, noted in the report header |
| Model never calls `submit_plan` | missing checks are run, template plan is used |
| Model forgets to escalate a major finding | guard escalates |
| Model gives dosing advice | guard removes the sentence |
| Unknown tool / bad arguments | error dict returned to the model, no crash |
| Unrecognised medicine | called out in the report as *not checked* |
