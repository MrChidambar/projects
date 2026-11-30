# Limitations (the honest list)

I'd rather you read these here than discover them later.

**Medical**
- Interaction data comes from **DDInter 2.0** (2,283 drugs, 295k pairs). That is a large academic database, not a licensed clinical product, and it does not cover everything. 42k pairs are rated "Unknown" and CareLoop ignores those. **Absence of a warning does not mean a combination is safe.**
- Plain-language tips and warning signs exist for only **23 hand-written drugs**. For everything else the report shows DDInter's clinician-level wording, which is accurate but not friendly. (LLM mode can rephrase it; rules mode cannot.)
- Severity ratings are generic. A "major" pair may be deliberate and well-managed (clopidogrel + a stent, for example). **44% of the synthetic discharges got at least one major flag**, which is a lot of alerts, and alert fatigue is a real clinical problem. CareLoop caps listed escalations at five per patient to soften this, but it has not been tuned with clinicians.
- No **dose-level** checking beyond a few kidney-function rules. Many real interactions depend on dose.
- Allergy matching uses simple keyword and class rules, so cross-reactivity (e.g. between antibiotic families) is only partly modelled.
- Kidney rules use a single eGFR number and simplified thresholds. Real guidance has more nuance.
- Pregnancy, breastfeeding, liver disease, genetics, over-the-counter and herbal products, and food interactions are barely covered or not at all.
- The warning-sign lists are general guidance, not individual clinical advice.

**Technical**
- Input is structured JSON. Real discharge summaries are messy PDFs and free text, and extracting them reliably is a hard problem I haven't tackled.
- The LLM path is tested against a scripted fake client, not a live model. Output quality from Claude is something to evaluate yourself.
- **No evaluation against clinician-labelled data**, so there is no real accuracy or recall number, and I won't make one up. The "68/68 omissions caught" figure in the README comes from discrepancies *I* injected into the data, checked by deterministic code. It proves the plumbing works, not that the clinical judgement is right.
- 28% of the synthetic discharges list the same drug at several strengths at once, a Synthea quirk (old prescriptions are not ended when a dose changes). CareLoop flags these as duplicate entries, which inflates the moderate-finding counts.
- The patients are **synthetic** (Synthea). Real discharge lists are messier and the medical histories are less tidy. Dosing schedules in the cohort are *assumed* by the converter, not recorded.
- Matching drug names to ingredients is regex-based. It handled 99.7% of the 7,204 medicine lines in the cohort (24 missed, such as some supplements), but it will mis-handle unusual spellings.
- Single language (English), one reading level.

**Safety and ethics**
- Synthetic patients only. **Do not use real patient data**, and in LLM mode data leaves your machine.
- Not a medical device, not validated, not regulated, not a substitute for a pharmacist or doctor.
- The guard's dosing-advice detection is a regex. It catches the obvious phrasings, not every possible one.

If you're a clinician or pharmacist and something here is wrong, please tell me. That's the most useful feedback this project can get.
