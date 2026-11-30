"""
Regenerate the README screenshots from real program output.

Needs: wkhtmltoimage (apt install wkhtmltopdf), Pillow, matplotlib.
Run from the project root:  python scripts/make_screenshots.py
"""
from __future__ import annotations

import subprocess
import sys
from html import escape
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
IMG = ROOT / "docs" / "img"
TMP = ROOT / "outputs" / "_shots"

TERM_CSS = """
body{margin:0;background:#1b1f27;padding:22px}
.win{width:900px;background:#12151b;border-radius:10px;border:1px solid #2b313c}
.bar{background:#262c37;border-radius:10px 10px 0 0;padding:10px 14px}
.dot{display:inline-block;width:12px;height:12px;border-radius:6px;margin-right:7px}
pre{margin:0;padding:16px 20px;color:#d6dde8;font-family:'DejaVu Sans Mono',Menlo,monospace;font-size:13px;line-height:1.55;white-space:pre-wrap}
.p{color:#6fcf97}.d{color:#8892a0}.r{color:#ff7b72}.y{color:#e3b341}.b{color:#79c0ff}
"""


def shot(html_path: Path, out: Path, width=900, crop: tuple[int, int] | None = None):
    full = out.with_suffix(".full.png")
    subprocess.run(["wkhtmltoimage", "--quiet", "--width", str(width), str(html_path), str(full)],
                   check=True, stderr=subprocess.DEVNULL)
    im = Image.open(full)
    if crop:
        im = im.crop((0, crop[0], im.width, min(crop[1], im.height)))
    im.save(out, optimize=True)
    full.unlink()
    print(f"  {out.relative_to(ROOT)}  {im.size}")


def colour(line: str) -> str:
    t = escape(line)
    for word, cls in (("major", "r"), ("escalation", "y"), ("wrote", "d"), ("->", "b")):
        t = t.replace(word, f"<span class='{cls}'>{word}</span>")
    return t


def terminal(cmd: list[str], title: str, out: Path):
    res = subprocess.run([sys.executable, "-m", *cmd], capture_output=True, text=True, cwd=ROOT)
    shown = " ".join(["careloop", *cmd[1:]])
    lines = [f"<span class='p'>$</span> {escape(shown)}"] + [colour(l) for l in res.stdout.rstrip().splitlines()]
    html = (f"<html><head><meta charset='utf-8'><style>{TERM_CSS}</style></head><body><div class='win'>"
            f"<div class='bar'><span class='dot' style='background:#ff5f56'></span><span class='dot' style='background:#ffbd2e'></span>"
            f"<span class='dot' style='background:#27c93f'></span><span class='d' style='font-family:sans-serif;font-size:12px'>{escape(title)}</span></div>"
            f"<pre>{chr(10).join(lines)}</pre></div></body></html>")
    p = TMP / (out.stem + ".html")
    p.write_text(html, encoding="utf-8")
    shot(p, out, width=950)


def main():
    TMP.mkdir(parents=True, exist_ok=True)
    IMG.mkdir(parents=True, exist_ok=True)
    cohort = "data/synthea_cohort/cohort.jsonl.gz"

    terminal(["careloop", "run", "data/sample_cases/case_01_margaret.json", "--mode", "rules",
              "--out", "outputs/demo", "--html"], "careloop: one patient", IMG / "terminal_single.png")
    terminal(["careloop", "batch", cohort, "--out", "outputs/batch"], "careloop: 653 hospital discharges", IMG / "terminal_batch.png")

    demo = ROOT / "outputs" / "demo" / "case01_margaret_plan.html"
    shot(demo, IMG / "report_top.png", crop=(0, 1250))
    shot(demo, IMG / "report_checks.png", crop=(1250, 2330))
    shot(demo, IMG / "report_bottom.png", crop=(2330, 5000))
    shot(ROOT / "outputs" / "batch" / "dashboard.html", IMG / "dashboard.png")

    hr = sorted((ROOT / "outputs" / "batch" / "highest_risk").glob("*_plan.html"))
    if hr:
        shot(hr[0], IMG / "real_world_case.png", crop=(0, 1700))


if __name__ == "__main__":
    main()
