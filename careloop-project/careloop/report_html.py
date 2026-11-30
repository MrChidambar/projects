"""
Patient-facing HTML report: one self-contained file, no JavaScript, prints cleanly.
CSS is deliberately plain (no variables, no grid) so it renders the same everywhere, including old browsers.
"""
from __future__ import annotations

from datetime import date
from html import escape as e

from .offline import collect_findings
from .report import DISCLAIMER, MAX_MODERATE
from .tools import ToolBox

CSS = """
body{margin:0;background:#eef2f6;font-family:'Helvetica Neue',Helvetica,Arial,'DejaVu Sans',sans-serif;color:#1f2933;font-size:15px;line-height:1.5}
.wrap{width:860px;margin:0 auto;padding:24px 0 40px}
.banner{background:#0f4c81;color:#fff;padding:26px 32px;border-radius:12px 12px 0 0}
.banner h1{margin:0 0 4px;font-size:27px}
.banner .meta{color:#c9def2;font-size:13px}
.card{background:#fff;padding:22px 32px;border-bottom:1px solid #e3e8ee}
.card h2{margin:0 0 12px;font-size:19px;color:#0f4c81}
.alert{background:#fdecec;border-left:6px solid #d64545;padding:16px 22px;margin:0}
.alert h2{color:#a61b1b;margin:0 0 8px;font-size:19px}
.alert li{margin:5px 0}
.summary{background:#f3f9ff;border-left:6px solid #0f4c81;padding:14px 20px;border-radius:4px}
table{border-collapse:collapse;width:100%}
td,th{padding:7px 10px;text-align:left;vertical-align:top}
th{font-size:12px;text-transform:uppercase;letter-spacing:.5px;color:#5a6b7b;border-bottom:2px solid #dde4ec}
.pill{display:inline-block;padding:2px 9px;border-radius:10px;font-size:12px;font-weight:bold;color:#fff}
.new{background:#2b8a3e}.chg{background:#e67700}.same{background:#868e96}.miss{background:#c92a2a}
.major{background:#d64545}.moderate{background:#e8890c}.minor{background:#c8a600}
.finding{border-left:6px solid #d64545;background:#fff8f8;padding:10px 16px;margin:10px 0;border-radius:4px}
.finding.moderate{border-color:#e8890c;background:#fffaf2}
.finding h3{margin:0 0 3px;font-size:16px}
.src{color:#7b8794;font-size:12px}
.time td.t{width:70px;font-weight:bold;color:#0f4c81;font-size:17px;border-right:3px solid #0f4c81}
.time td{border-bottom:1px solid #eef2f6}
.er{background:#fdecec;border-radius:6px;padding:12px 18px}
.dr{background:#fff4e0;border-radius:6px;padding:12px 18px}
.er h3{color:#a61b1b;margin:0 0 6px;font-size:15px}.dr h3{color:#a35c00;margin:0 0 6px;font-size:15px}
ul{margin:4px 0;padding-left:20px}
ol li{margin:7px 0}
.foot{background:#fff;padding:16px 32px;color:#7b8794;font-size:12px;border-radius:0 0 12px 12px}
"""


def _li(items):
    return "<ul>" + "".join(f"<li>{e(i)}</li>" for i in items) + "</ul>"


def render_html(tb: ToolBox, guard_notes: list[str], mode: str) -> str:
    st, case = tb.state, tb.case
    p, rec, plan = case.patient, st["reconciliation"], st["plan"]
    findings = collect_findings(tb)
    sev = {k: [f for f in findings if f["severity"] == k] for k in ("major", "moderate", "minor")}
    h = []
    a = h.append
    a(f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>Medicine plan - {e(p.get('first_name',''))}</title><style>{CSS}</style></head><body><div class='wrap'>")
    a(f"<div class='banner'><h1>Medicine plan for {e(p.get('first_name','patient'))}</h1>"
      f"<div class='meta'>Age {p.get('age','?')} &nbsp;|&nbsp; {len(case.discharge_meds)} discharge medicines &nbsp;|&nbsp; "
      f"case {e(case.case_id)} &nbsp;|&nbsp; {date.today().isoformat()} &nbsp;|&nbsp; mode: {e(mode)}</div></div>")
    if st["escalations"]:
        a("<div class='alert'><h2>&#9888; Call your care team before you start these</h2><ul>"
          + "".join(f"<li>{e(x['reason'])}</li>" for x in st["escalations"]) + "</ul></div>")
    a(f"<div class='card'><h2>The short version</h2><div class='summary'>{e(plan['summary_plain'])}</div></div>")

    # reconciliation
    rows = []
    for label, cls, items in (("New", "new", rec["new"]), ("Changed", "chg", rec["changed"]),
                              ("Same as before", "same", rec["continued"]), ("Missing from discharge list", "miss", rec["missing_from_discharge"])):
        for m in items:
            detail = f"{e(m['from'])} &rarr; {e(m['to'])}" if "from" in m else e(f"{m.get('dose','')} {m.get('frequency','')}".strip())
            rows.append(f"<tr><td><span class='pill {cls}'>{label}</span></td><td><b>{e(m['name'])}</b></td><td>{detail}</td></tr>")
    a("<div class='card'><h2>What changed in the hospital</h2><table><tr><th>Status</th><th>Medicine</th><th>Dose</th></tr>" + "".join(rows) + "</table></div>")

    # safety
    n_pairs = (st.get("interactions") or {}).get("pairs_examined", 0)
    a(f"<div class='card'><h2>Safety checks</h2><div class='src'>{n_pairs} medicine pairs examined: "
      f"{len(sev['major'])} major, {len(sev['moderate'])} moderate, {len(sev['minor'])} minor.</div>")
    if not findings:
        a("<p>No interactions, allergy conflicts or patient-specific risks were found in our knowledge base.</p>")
    for f in sev["major"]:
        title = f.get("title") or " + ".join(d.title() for d in f["drugs"])
        a(f"<div class='finding'><h3><span class='pill major'>MAJOR</span> {e(title)}</h3>{e(f['effect'])}"
          + (f"<br><i>What to do:</i> {e(f['advice'])}" if f.get("advice") else "")
          + (f"<br><i>Note: involves a home medicine that was not on the discharge list.</i>" if f.get("involves_unresolved_home_med") else "")
          + (f"<div class='src'>Source: {e(', '.join(f['sources']))}</div>" if f.get("sources") else "") + "</div>")
    for f in sev["moderate"][:MAX_MODERATE]:
        title = f.get("title") or " + ".join(d.title() for d in f["drugs"])
        a(f"<div class='finding moderate'><h3><span class='pill moderate'>MODERATE</span> {e(title)}</h3>{e(f['effect'])}</div>")
    if len(sev["moderate"]) > MAX_MODERATE:
        a(f"<p class='src'>...and {len(sev['moderate']) - MAX_MODERATE} more moderate findings in the full report.</p>")
    unrec = [m.name for m in case.discharge_meds + case.home_meds if not m.generic]
    if unrec:
        a(f"<p><b>&#9888; Not recognised, so not checked:</b> {e(', '.join(unrec))}. Please ask a pharmacist to verify.</p>")
    a("</div>")

    # timetable
    sch = st["schedule"]
    trs = []
    for slot in sch["daily"]:
        meds = "<br>".join(f"<b>{e(m['name'])}</b> {e(m['dose'])}" + (f" <span class='src'>({e(m['instruction'])})</span>" if m["instruction"] else "") for m in slot["medicines"])
        trs.append(f"<tr><td class='t'>{slot['time']}</td><td>{meds}</td></tr>")
    for m in sch["as_needed"]:
        trs.append(f"<tr><td class='t'>if needed</td><td><b>{e(m['name'])}</b> {e(m['dose'])} <span class='src'>({e(m['instruction'])})</span></td></tr>")
    a("<div class='card'><h2>Your daily timetable</h2><table class='time'>" + "".join(trs) + "</table></div>")

    # warning signs
    ws = st["warning_signs"]
    a("<div class='card'><h2>Warning signs</h2><table><tr><td width='50%'><div class='er'><h3>Call emergency services</h3>"
      + _li(ws["emergency"]) + "</div></td><td width='50%'><div class='dr'><h3>Call your doctor today</h3>" + _li(ws["call_doctor"]) + "</div></td></tr></table></div>")

    # questions
    a("<div class='card'><h2>Questions to bring to your appointment</h2><ol>" + "".join(f"<li>{e(q)}</li>" for q in plan["questions_for_doctor"]) + "</ol></div>")
    a(f"<div class='foot'>{e(DISCLAIMER)}" + (f"<br>Safety guard: {e(' '.join(guard_notes))}" if guard_notes else "") + "</div></div></body></html>")
    return "".join(h)
