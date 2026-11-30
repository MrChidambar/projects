# Medicine plan for Rahul
*Case `case02_rahul` · generated 2026-11-30 · mode: rules*

## 🚨 Call your care team before you start these
- Amoxicillin: Recorded allergy to 'penicillin', and Amoxicillin is on the list.
- Amlodipine + Simvastatin: Amlodipine raises simvastatin levels. Higher muscle-damage risk, and simvastatin is usually capped at 20 mg with it.
- Metformin with very low kidney function: eGFR is 28. Metformin is generally not recommended below 30 because of a rare but serious acid build-up.

## The short version
Hi Rahul. You are going home with 6 medicines. That is 3 new, 3 you already took before. We found 3 important safety issues that your care team should look at before you start everything. They are listed at the top of this plan. Use the daily timetable to stay on track, and keep the warning-signs list somewhere easy to find.

## What changed in the hospital
**🆕 New**
- **Amoxicillin**: 500 mg three times daily for 7 days
- **Omeprazole**: 20 mg once daily
- **Glimepiride**: 2 mg once daily

**✅ Same as before**
- **Metformin**: 1000 mg twice daily
- **Amlodipine**: 10 mg once daily
- **Simvastatin**: 40 mg once daily at bedtime

## Safety checks
*15 medicine pairs examined: 3 major, 4 moderate, 1 minor.*

### 🔴 Amoxicillin
Recorded allergy to 'penicillin', and Amoxicillin is on the list.
*What to do:* Do not start this one until the prescriber or pharmacist confirms it is safe.

### 🔴 Amlodipine + Simvastatin
Amlodipine raises simvastatin levels. Higher muscle-damage risk, and simvastatin is usually capped at 20 mg with it.
*What to do:* Ask whether the simvastatin dose or choice of statin should change.
*Source: curated, DDInter 2.0*

### 🔴 Metformin with very low kidney function
eGFR is 28. Metformin is generally not recommended below 30 because of a rare but serious acid build-up.

**Moderate (worth a pharmacist's eye):**
- 🟠 **Glimepiride + Metformin**: Coadministration of metformin with an insulin secretagogue (e.g., sulfonylurea, meglitinide) or insulin may potentiate the risk of hypoglycemia.
- 🟠 **Omeprazole + Simvastatin**: A case report suggests that coadministration with esomeprazole may increase the plasma concentrations of atorvastatin and the associated risk of myopathy.
- 🟠 **Amoxicillin with diabetes mellitus**: High urine concentrations of ampicillin may result in false-positive reactions when testing for the presence of glucose in urine using Clinitest®, Benedict's Solution or Fehling's Solution.
- 🟠 **Amoxicillin with kidney diseases**: Most beta-lactam antibiotics are eliminated by the kidney as unchanged drug and, in some cases, also as metabolites. The serum concentrations of beta-lactam antibiotics and their metabolites may be increased and the half-lives prolonged in patients with impaired renal function.

*1 minor finding(s) not shown.*

## Your daily timetable
**08:00**
- Amoxicillin 500 mg
- Metformin 1000 mg (with food)
- Amlodipine 10 mg
- Omeprazole 20 mg (on an empty stomach)
- Glimepiride 2 mg

**14:00**
- Amoxicillin 500 mg

**20:00**
- Amoxicillin 500 mg
- Metformin 1000 mg (with food)

**22:00**
- Simvastatin 40 mg

## Warning signs
**Call emergency services right away for:**
- Chest pain or pressure
- Trouble breathing while resting
- Signs of a stroke: face drooping, arm weakness, slurred speech
- Fainting or sudden confusion
- Swollen lips, tongue or throat, or a spreading rash with trouble breathing
- Confusion or unresponsiveness with very low or very high sugar
- Severe headache with confusion or vision changes

**Call your doctor the same day for:**
- Fever above 38 C (100.4 F)
- Vomiting or diarrhea lasting more than a day (you may not be absorbing your medicines)
- You cannot get or afford one of your medicines
- Any side effect that worries you
- Blood sugar below 70 mg/dL that does not come up after treating it
- Blood sugar staying above 300 mg/dL
- Extreme thirst with frequent urination
- Passing much less urine than usual
- New swelling in feet, ankles or face
- Home readings repeatedly above the target your clinician gave you
- Dizziness when standing
- Unexplained muscle pain, weakness, or dark urine

## Questions to bring to your next appointment
1. My chart says I'm allergic to penicillin. Is Amoxicillin really safe for me?
2. I was prescribed both Amlodipine and Simvastatin. Is that combination intended, and how will I be monitored?
3. My kidney number (eGFR) is 28. Is metformin still right for me?
4. I was prescribed both Metformin and Glimepiride. Is that combination intended, and how will I be monitored?
5. I was prescribed both Simvastatin and Omeprazole. Is that combination intended, and how will I be monitored?
6. Because of my diabetes mellitus, is Amoxicillin still the right choice for me?
7. Because of my kidney diseases, is Amoxicillin still the right choice for me?
8. When is my first follow-up appointment, and which blood tests do I need before it?

**Follow-ups already arranged:** Wound clinic in 5 days

---
*CareLoop is a learning and decision-support prototype. It is not a doctor or a pharmacist, its knowledge base is a small teaching subset, and it can miss things. Never start, stop or change a medicine because of this document. Talk to your care team.*

## How the agent got here
| # | Tool | Result |
|---|------|--------|
| 1 | `get_case_overview` | ok |
| 2 | `reconcile_medications` | 3 new, 3 continued |
| 3 | `check_interactions` | 4 findings (1 major) from 15 pairs examined |
| 4 | `check_allergies` | 1 findings |
| 5 | `check_patient_risks` | 3 findings |
| 6 | `build_schedule` | ok |
| 7 | `get_warning_signs` | ok |
| 8 | `escalate` | urgent escalation logged |
| 9 | `escalate` | urgent escalation logged |
| 10 | `escalate` | urgent escalation logged |
| 11 | `submit_plan` | ok |
