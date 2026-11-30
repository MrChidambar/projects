from __future__ import annotations

import argparse
import json
from pathlib import Path

from .models import Case
from .pipeline import analyze
from .report_html import render_html


def _write_case(res, case, out_dir: Path, html: bool):
    md_path = out_dir / f"{case.case_id}_plan.md"
    md_path.write_text(res.markdown + "\n\n## How the agent got here\n" + res.trace_md + "\n", encoding="utf-8")
    (out_dir / f"{case.case_id}_state.json").write_text(
        json.dumps({"mode": res.mode, "guard_notes": res.guard_notes, **res.toolbox.state}, indent=2), encoding="utf-8")
    if html:
        (out_dir / f"{case.case_id}_plan.html").write_text(render_html(res.toolbox, res.guard_notes, res.mode), encoding="utf-8")
    return md_path


def cmd_run(args) -> int:
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    cases = [c for path in args.cases for c in Case.load_many(path, limit=args.limit)]
    for case in cases:
        print(f"\n== {case.case_id} ({case.patient.get('first_name', '?')}, {case.patient.get('age', '?')}) ==")
        res = analyze(case, mode=args.mode, verbose=not args.quiet)
        md_path = _write_case(res, case, out_dir, args.html)
        print(f"  mode={res.mode} · {len(res.toolbox.state['escalations'])} escalation(s) · wrote {md_path}")
    return 0


def cmd_batch(args) -> int:
    from .evaluation import make_charts, run_cohort, write_csv, write_dashboard
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    cases = Case.load_many(args.cohort, limit=args.limit)
    print(f"Screening {len(cases)} discharges (rules mode) ...")
    rows, summary, top = run_cohort(cases, keep_top=args.top)
    write_csv(rows, out_dir / "results.csv")
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    charts = make_charts(rows, summary, out_dir / "charts")
    write_dashboard(rows, summary, charts, out_dir / "dashboard.html")
    hr = out_dir / "highest_risk"
    hr.mkdir(exist_ok=True)
    for res in top:
        _write_case(res, res.toolbox.case, hr, html=True)
    s = summary
    print(f"\n{s['cases']} discharges · {s['pairs_examined']:,} pairs examined in {s['total_seconds']} s "
          f"({s['mean_ms_per_case']} ms/case)")
    print(f"  major findings in {s['cases_with_major']} cases ({100 * s['cases_with_major'] / s['cases']:.0f}%)")
    inj = s["injected_discrepancies"]
    if inj["omitted_total"] or inj["dose_total"]:
        print(f"  simulated discrepancies caught: omitted {inj['omitted_detected']}/{inj['omitted_total']}, "
              f"dose changes {inj['dose_detected']}/{inj['dose_total']}")
    print(f"  wrote dashboard + results to {out_dir}/")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="careloop", description="Make discharge medicines understandable and safer.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="analyse one or more cases (.json, .jsonl or .jsonl.gz)")
    r.add_argument("cases", nargs="+")
    r.add_argument("--mode", choices=["auto", "rules", "llm"], default="auto")
    r.add_argument("--out", default="outputs")
    r.add_argument("--html", action="store_true", help="also write a patient-friendly HTML page")
    r.add_argument("--limit", type=int, help="max cases to read from a multi-case file")
    r.add_argument("--quiet", action="store_true")
    r.set_defaults(fn=cmd_run)
    b = sub.add_parser("batch", help="screen a whole cohort and build a dashboard")
    b.add_argument("cohort")
    b.add_argument("--out", default="outputs/batch")
    b.add_argument("--limit", type=int)
    b.add_argument("--top", type=int, default=12, help="how many highest-risk cases to write in full")
    b.set_defaults(fn=cmd_batch)
    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
