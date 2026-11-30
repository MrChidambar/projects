# Medicine plan for Priya
*Case `case03_priya` · generated 2026-11-30 · mode: rules*

## The short version
Hi Priya. You are going home with 4 medicines. That is 3 new, 1 you already took before. We did not find any major safety issues, but it is still worth showing this plan to your pharmacist. Use the daily timetable to stay on track, and keep the warning-signs list somewhere easy to find.

## What changed in the hospital
**🆕 New**
- **Amoxicillin**: 500 mg three times daily for 5 days
- **Calcium Carbonate**: 500 mg once daily
- **Acetaminophen**: 500 mg as needed for fever or pain

**✅ Same as before**
- **Levothyroxine**: 75 mcg once daily

## Safety checks
*6 medicine pairs examined: 0 major, 1 moderate, 0 minor.*

**Moderate (worth a pharmacist's eye):**
- 🟠 **Calcium Carbonate + Levothyroxine**: Calcium blocks thyroid pill absorption if taken close together.

## Your daily timetable
**08:00**
- Levothyroxine 75 mcg (on an empty stomach)
- Amoxicillin 500 mg

**14:00**
- Amoxicillin 500 mg

**20:00**
- Amoxicillin 500 mg
- Calcium Carbonate 500 mg (with food, at least 4 hours after your thyroid pill)

**Only when needed**
- Acetaminophen 500 mg: as needed for fever or pain

## Warning signs
**Call emergency services right away for:**
- Chest pain or pressure
- Trouble breathing while resting
- Signs of a stroke: face drooping, arm weakness, slurred speech
- Fainting or sudden confusion
- Swollen lips, tongue or throat, or a spreading rash with trouble breathing

**Call your doctor the same day for:**
- Fever above 38 C (100.4 F)
- Vomiting or diarrhea lasting more than a day (you may not be absorbing your medicines)
- You cannot get or afford one of your medicines
- Any side effect that worries you

## Questions to bring to your next appointment
1. I was prescribed both Levothyroxine and Calcium Carbonate. Is that combination intended, and how will I be monitored?
2. When is my first follow-up appointment, and which blood tests do I need before it?

**Follow-ups already arranged:** GP review in 1 week

---
*CareLoop is a learning and decision-support prototype. It is not a doctor or a pharmacist, its knowledge base is a small teaching subset, and it can miss things. Never start, stop or change a medicine because of this document. Talk to your care team.*

## How the agent got here
| # | Tool | Result |
|---|------|--------|
| 1 | `get_case_overview` | ok |
| 2 | `reconcile_medications` | 3 new, 1 continued |
| 3 | `check_interactions` | 1 findings (0 major) from 6 pairs examined |
| 4 | `check_allergies` | 0 findings |
| 5 | `check_patient_risks` | 0 findings |
| 6 | `build_schedule` | ok |
| 7 | `get_warning_signs` | ok |
| 8 | `submit_plan` | ok |
