# Design decisions

Some of these I got right on the first pass, some I changed my mind on. All of them are worth explaining.

## 1. The model never supplies a medical fact

A model asked "do warfarin and ibuprofen interact?" will usually say the right thing. "Usually" is the problem. The failure mode of a confident, fluent, wrong answer in this domain is a person getting hurt. So every fact comes from a JSON file a human can read and audit, and the system prompt says so explicitly. The model's creativity goes into explanation and prioritisation, where a small mistake is a worse sentence rather than a worse outcome.

## 2. Tools take (almost) no arguments

Early on I had tools like `check_interactions(drugs=[...])`. The model would sometimes drop a drug from the list, or retype a name slightly wrong. A tool that just reads the case it already holds can't be called with the wrong list. The agent still decides *whether* and *when* to call each tool, which is the agentic part. It just can't corrupt the inputs.

## 3. Reconcile first, check second

Checking interactions on the discharge list alone looks right and misses the case that matters most: the ibuprofen that quietly fell off the list. Reconciliation produces the "missing from discharge" set, and the checks run over discharge plus missing. Findings that involve a missing medicine are tagged so the patient is asked to confirm, rather than told they definitely take it.

## 4. A guard that doesn't trust the agent

I don't want safety to depend on the model being in a good mood. The guard is ordinary code that runs afterwards and enforces two invariants (major findings are escalated; no dosing advice in patient text). It's tested against a deliberately misbehaving fake model.

## 5. A rules mode that is a first-class citizen

It started as a test fixture and became a feature. It runs with no key and no network, makes the tests deterministic, and is the fallback if the API fails. It's also an honest baseline: if the LLM mode can't produce a better plan than the template, the LLM isn't helping.

## 6. Say "I don't recognise this"

A medicine missing from the knowledge base is reported as *not checked*, loudly, in the report. The alternative (silently skipping it) would make the output look cleaner and safer than it is. A false sense of safety is worse than an honest gap.

## 7. Over-warn, but not wildly

Severity levels exist so the 🔴 items are actually rare. If everything is flagged, nothing is. The clean demo patient (Priya) is in the repo to prove the system can say "nothing to escalate".

## 8. Plain JSON instead of a database

For a prototype, a clinician or pharmacist can open `interactions.json` and review it without knowing any code. That matters more at this stage than query speed.

## 9. Reconcile by ingredient, not by line

The first version matched home and discharge lines one-to-one by name. Running it on 653 Synthea discharges (with deliberately dropped medicines) exposed the flaw: it caught only 44 of 53 omissions. Patients with two entries of the same drug at different strengths collapsed into one, hiding the change. Grouping by ingredient and comparing the *set* of dose/frequency lines fixed it (53/53), and the same investigation produced a new check: the same ingredient listed twice on a discharge list, which is a real double-dosing hazard.

## 10. Cap the alarm, never hide the finding

With real interaction data, 44% of discharges have at least one major finding, and some have eleven. Listing eleven red alerts is the same as listing none. The top five (curated, plain-language ones first) are escalated individually and the rest roll into one line saying "N more major findings, see the full list". Nothing is dropped; it is only prioritised.

## 11. One question per missing medicine

A home medicine missing from the discharge list can clash with half the discharge list. The first report asked four near-identical questions about ibuprofen. Now it asks one, listing every medicine it clashes with. Screenshots made the problem obvious; reading the JSON hadn't.

## 12. Two data layers

Hand-written rules give plain language and class-wide logic ("any NSAID with warfarin"). DDInter gives breadth. Merging them rather than replacing the curated file keeps the friendly wording where it exists and the coverage where it doesn't.
