"""Run CareLoop over a whole cohort and summarise what it found: tables, charts, a dashboard page."""
from __future__ import annotations

import base64
import csv
import json
import time
from collections import Counter
from html import escape as e
from pathlib import Path

from .models import Case
from .offline import collect_findings
from .pipeline import analyze
from .report_html import CSS as REPORT_CSS


def run_cohort(cases: list[Case], keep_top: int = 12, progress: bool = True):
    rows, pair_counter, drug_counter, results_kept = [], Counter(), Counter(), []
    inj_stats = {"omitted": [0, 0], "dose": [0, 0]}
    t0 = time.time()
    for n, case in enumerate(cases, 1):
        t = time.time()
        res = analyze(case, mode="rules")
        ms = (time.time() - t) * 1000
        st = res.toolbox.state
        findings = collect_findings(res.toolbox)
        sev = Counter(f["severity"] for f in findings)
        for f in findings:
            if f["severity"] in ("major", "moderate") and f["type"] == "interaction":
                pair_counter[" + ".join(d.title() for d in f["drugs"])] += 1
            if f["severity"] == "major":
                for d in f.get("drugs", []):
                    drug_counter[d.title()] += 1
        majors = [f for f in findings if f["severity"] == "major"]
        top = majors[0] if majors else None
        rec = st["reconciliation"]
        unrec = [m.name for m in case.discharge_meds + case.home_meds if not m.generic]
        rows.append({
            "case_id": case.case_id, "age": case.patient.get("age"), "n_conditions": len(case.patient.get("conditions", [])),
            "n_discharge_meds": len(case.discharge_meds), "n_home_meds": len(case.home_meds),
            "n_new": rec["counts"]["new"], "n_changed": rec["counts"]["changed"],
            "n_missing_from_discharge": rec["counts"]["missing_from_discharge"],
            "pairs_examined": st["interactions"]["pairs_examined"],
            "major": sev["major"], "moderate": sev["moderate"], "minor": sev["minor"],
            "escalations": len(st["escalations"]), "unrecognised_meds": len(unrec),
            "top_major": (top.get("title") or " + ".join(d.title() for d in top["drugs"])) if top else "",
            "ms": round(ms, 1),
        })
        for inj in case.injected:                       # did the pipeline notice the simulated discrepancy?
            from .tools import identify
            ids = identify(inj["medicine"])
            if not ids:
                continue
            if inj["type"] == "omitted_from_discharge":
                inj_stats["omitted"][1] += 1
                inj_stats["omitted"][0] += any(m["key"] == ids[0] for m in rec["missing_from_discharge"] + rec["changed"])
            else:
                inj_stats["dose"][1] += 1
                inj_stats["dose"][0] += any(m["key"] == ids[0] for m in rec["changed"])
        results_kept.append((rows[-1]["major"], rows[-1]["moderate"], res))
        results_kept.sort(key=lambda x: (-x[0], -x[1]))
        results_kept = results_kept[:keep_top]
        if progress and n % 100 == 0:
            print(f"  ... {n}/{len(cases)} cases")
    total_meds = sum(r["n_discharge_meds"] + r["n_home_meds"] for r in rows)
    summary = {
        "cases": len(rows),
        "total_medicine_lines": total_meds,
        "unrecognised_medicine_lines": sum(r["unrecognised_meds"] for r in rows),
        "pairs_examined": sum(r["pairs_examined"] for r in rows),
        "findings": {k: sum(r[k] for r in rows) for k in ("major", "moderate", "minor")},
        "cases_with_major": sum(1 for r in rows if r["major"] > 0),
        "cases_escalated": sum(1 for r in rows if r["escalations"] > 0),
        "cases_with_missing_home_med": sum(1 for r in rows if r["n_missing_from_discharge"] > 0),
        "mean_discharge_meds": round(sum(r["n_discharge_meds"] for r in rows) / len(rows), 2),
        "mean_age": round(sum(r["age"] or 0 for r in rows) / len(rows), 1),
        "mean_ms_per_case": round(sum(r["ms"] for r in rows) / len(rows), 1),
        "total_seconds": round(time.time() - t0, 1),
        "injected_discrepancies": {"omitted_detected": inj_stats["omitted"][0], "omitted_total": inj_stats["omitted"][1],
                                   "dose_detected": inj_stats["dose"][0], "dose_total": inj_stats["dose"][1]},
        "top_pairs": pair_counter.most_common(15),
        "top_major_drugs": drug_counter.most_common(12),
    }
    return rows, summary, [r for _, _, r in results_kept]


# ------------------------------------------------------------------------ charts
def make_charts(rows, summary, out_dir: Path) -> dict[str, Path]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    out_dir.mkdir(parents=True, exist_ok=True)
    navy, red, orange, grey = "#0f4c81", "#d64545", "#e8890c", "#9aa5b1"
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.edgecolor": "#52606d", "axes.labelcolor": "#323f4b", "xtick.color": "#52606d", "ytick.color": "#52606d"})
    paths = {}

    # 1) majors per case
    c = Counter(min(r["major"], 6) for r in rows)
    xs = list(range(0, 7))
    fig, ax = plt.subplots(figsize=(7, 3.8), dpi=200)
    bars = ax.bar([("6+" if x == 6 else str(x)) for x in xs], [c.get(x, 0) for x in xs], color=[grey] + [red] * 6, width=.7)
    for b in bars:
        if b.get_height():
            ax.text(b.get_x() + b.get_width() / 2, b.get_height() + max(c.values()) * .01, int(b.get_height()), ha="center", fontsize=9, color="#323f4b")
    ax.set_xlabel("major findings per discharge"); ax.set_ylabel("number of discharges")
    ax.set_title(f"How many serious issues does a typical discharge have?  (n={len(rows)})", loc="left", fontsize=12.5, color=navy, fontweight="bold")
    fig.tight_layout(); p = out_dir / "majors_per_case.png"; fig.savefig(p); plt.close(fig); paths["majors"] = p

    # 2) top pairs
    pairs = summary["top_pairs"][:12][::-1]
    fig, ax = plt.subplots(figsize=(7.4, 4.6), dpi=200)
    ax.barh([a for a, _ in pairs], [b for _, b in pairs], color=navy, height=.68)
    for i, (_, v) in enumerate(pairs):
        ax.text(v + .15, i, str(v), va="center", fontsize=9, color="#323f4b")
    ax.set_xlabel("discharges where the pair appeared (major or moderate)")
    ax.set_title("Most frequently flagged medicine pairs", loc="left", fontsize=12.5, color=navy, fontweight="bold")
    ax.tick_params(axis="y", labelsize=10)
    fig.tight_layout(); p = out_dir / "top_pairs.png"; fig.savefig(p); plt.close(fig); paths["pairs"] = p

    # 3) polypharmacy curve
    by = {}
    for r in rows:
        by.setdefault(min(r["n_discharge_meds"], 12), []).append(r)
    ks = sorted(by)
    fig, ax = plt.subplots(figsize=(7, 3.8), dpi=200)
    ax.bar(ks, [sum(x["major"] for x in by[k]) / len(by[k]) for k in ks], color=red, width=.38, label="major", align="edge")
    ax.bar([k + .4 for k in ks], [sum(x["moderate"] for x in by[k]) / len(by[k]) for k in ks], color=orange, width=.38, label="moderate", align="edge")
    ax.set_xticks([k + .4 for k in ks]); ax.set_xticklabels([("12+" if k == 12 else str(k)) for k in ks])
    ax.set_xlabel("number of discharge medicines"); ax.set_ylabel("average findings per discharge")
    ax.legend(frameon=False)
    ax.set_title("More medicines, more problems (polypharmacy)", loc="left", fontsize=12.5, color=navy, fontweight="bold")
    fig.tight_layout(); p = out_dir / "polypharmacy.png"; fig.savefig(p); plt.close(fig); paths["poly"] = p

    # 4) top major drugs
    dr = summary["top_major_drugs"][:10][::-1]
    fig, ax = plt.subplots(figsize=(7, 3.8), dpi=200)
    ax.barh([a for a, _ in dr], [b for _, b in dr], color=red, height=.68)
    ax.set_xlabel("major findings involving this medicine")
    ax.set_title("Medicines involved in the most serious flags", loc="left", fontsize=12.5, color=navy, fontweight="bold")
    fig.tight_layout(); p = out_dir / "top_drugs.png"; fig.savefig(p); plt.close(fig); paths["drugs"] = p
    return paths


# ------------------------------------------------------------------------ outputs
def write_csv(rows, path: Path):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)


def _b64(p: Path) -> str:
    return "data:image/png;base64," + base64.b64encode(p.read_bytes()).decode()


DASH_CSS = REPORT_CSS + """
.tiles td{background:#fff;border:6px solid #eef2f6;text-align:center;padding:16px 6px}
.tiles .n{font-size:30px;font-weight:bold;color:#0f4c81}
.tiles .l{font-size:12px;color:#5a6b7b;text-transform:uppercase;letter-spacing:.4px}
.tiles .red .n{color:#d64545}
.cases td{border-bottom:1px solid #eef2f6;font-size:13px}
.cases tr.hi td{background:#fff8f8}
.charts td{padding:6px;text-align:center}
.charts img{width:100%}
"""


def write_dashboard(rows, summary, charts: dict[str, Path], path: Path):
    s = summary
    tile = lambda n, l, cls="": f"<td class='{cls}'><div class='n'>{n}</div><div class='l'>{l}</div></td>"
    pct = lambda a, b: f"{100 * a / b:.0f}%"
    top_rows = sorted(rows, key=lambda r: (-r["major"], -r["moderate"]))[:14]
    trs = "".join(
        f"<tr class='{'hi' if r['major'] >= 3 else ''}'><td>{e(r['case_id'])}</td><td>{r['age']}</td><td>{r['n_discharge_meds']}</td>"
        f"<td><span class='pill major'>{r['major']}</span></td><td><span class='pill moderate'>{r['moderate']}</span></td>"
        f"<td>{e(r['top_major'])[:70]}</td></tr>" for r in top_rows)
    html = f"""<!DOCTYPE html><html><head><meta charset='utf-8'><title>CareLoop cohort dashboard</title><style>{DASH_CSS}</style></head><body><div class='wrap'>
<div class='banner'><h1>CareLoop cohort dashboard</h1><div class='meta'>{s['cases']} synthetic hospital discharges &nbsp;|&nbsp; screened in {s['total_seconds']} s &nbsp;|&nbsp; real interaction data: DDInter 2.0</div></div>
<div class='card'><table class='tiles'><tr>
{tile(s['cases'], 'discharges screened')}{tile(f"{s['pairs_examined']:,}", 'medicine pairs examined')}
{tile(pct(s['cases_with_major'], s['cases']), 'had a major finding', 'red')}{tile(f"{s['findings']['major']:,}", 'major findings', 'red')}</tr><tr>
{tile(s['mean_discharge_meds'], 'avg medicines / discharge')}{tile(pct(s['cases_with_missing_home_med'], s['cases']), 'had a home medicine missing from list')}
{tile(f"{s['mean_ms_per_case']} ms", 'avg time per case')}{tile(f"{100 * (s['total_medicine_lines'] - s['unrecognised_medicine_lines']) / s['total_medicine_lines']:.1f}%", 'medicines recognised')}</tr></table></div>
<div class='card'><table class='charts'><tr><td width='50%'><img src='{_b64(charts['majors'])}'></td><td width='50%'><img src='{_b64(charts['poly'])}'></td></tr>
<tr><td><img src='{_b64(charts['pairs'])}'></td><td><img src='{_b64(charts['drugs'])}'></td></tr></table></div>
<div class='card'><h2>Highest-risk discharges</h2><table class='cases'><tr><th>Case</th><th>Age</th><th>Meds</th><th>Major</th><th>Moderate</th><th>Top major finding</th></tr>{trs}</table></div>
<div class='foot'>Synthetic patients generated with Synthea. Interaction data from DDInter 2.0. Prototype for learning, not for clinical use.</div></div></body></html>"""
    path.write_text(html, encoding="utf-8")
