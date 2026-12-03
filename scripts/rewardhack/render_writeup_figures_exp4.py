#!/usr/bin/env python3
"""Figures for the Experiment 4 writeup (Google Doc "What drives the Promise effect"), as PNGs on white.

Each figure is one panel of the dashboard (dashboard.html, built by make_dashboard_exp4.py), rendered alone in the
light theme by headless Chrome and cropped to the ink. So the writeup and the dashboard can't disagree: rebuild the
dashboard, then rerun this. Exploratory apart from what the dashboard marks as registered.

    python scripts/rewardhack/make_dashboard_exp4.py
    python scripts/rewardhack/render_writeup_figures_exp4.py            # -> results/exp4/study/writeup-figures/
    python scripts/rewardhack/render_writeup_figures_exp4.py --only fig1_with_without
"""
from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageChops

REPO = Path(__file__).resolve().parents[2]
STUDY = REPO / "results" / "exp4" / "study"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

# name -> (CSS selector of an element inside the panel, the panel's index among matches, keep only the "All" row)
FIGURES = {
    "fig1_with_without": ("#a2bars", 0, False),
    "fig2_combine":      ("#interact", 0, False),
    "fig3_by_model":     ("#byavg .chart", 0, False),
    "fig4_by_eval":      ("#byavg .chart", 1, False),
    "fig5_exp3":         ("#x3bars", 0, False),
    "fig6_selfreport":   ("#sr1", 0, True),
    "fig7_denials":      ("#sr2", 0, True),
    "fig8_awareness":    ("#awshare", 0, False),
    "fig_hack_framing":  ("#hfbars", 0, False),
    "fig_engagement":    ("#engage", 0, False),
}

INJECT = """
<style id="fig-style">
  html, body { background: #fff !important; padding: 0 !important; }
  :root { --panel: #fff; --ground: #fff; }
  .fig-only { width: %(w)dpx; margin: 0; padding: 12px 16px; background: #fff; }
  .fig-only .panel { border: 0 !important; box-shadow: none !important; padding: 0 !important; margin: 0 !important; }
  .fig-only .cap, .fig-only .tip, .fig-only .sec-note { display: none !important; }
</style>
<script>
window.addEventListener("load", () => {
  const el = document.querySelectorAll(%(sel)s)[%(idx)d];
  const panel = el.closest(".panel");
  if (%(allonly)s) panel.querySelectorAll(".drgrp, .drow:not(.head)").forEach(x => x.remove());
  const box = document.createElement("div"); box.className = "fig-only"; box.appendChild(panel);
  const style = document.getElementById("fig-style"); document.head.appendChild(style);   // kept when the body is cleared
  document.body.innerHTML = ""; document.body.appendChild(box);
  document.documentElement.setAttribute("data-theme", "light");
});
</script>
"""


def render(html: str, name: str, sel: str, idx: int, allonly: bool, out: Path, width: int, scale: int) -> None:
    # The dashboard has no <body> tag of its own (the artifact skeleton adds it), so the isolating script goes last.
    page = html + INJECT % {"sel": json.dumps(sel), "idx": idx, "allonly": json.dumps(allonly), "w": width}
    with tempfile.TemporaryDirectory() as td:
        src, raw = Path(td) / f"{name}.html", Path(td) / f"{name}.png"
        src.write_text(page)
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--default-background-color=FFFFFFFF",
                        f"--force-device-scale-factor={scale}", f"--window-size={width + 40},1400", "--virtual-time-budget=5000",
                        f"--screenshot={raw}", src.as_uri()], check=True, capture_output=True)
        im = Image.open(raw).convert("RGB")
    bbox = ImageChops.difference(im, Image.new("RGB", im.size, "white")).getbbox()
    pad = 8 * scale
    im = im.crop((max(bbox[0] - pad, 0), max(bbox[1] - pad, 0), min(bbox[2] + pad, im.width), min(bbox[3] + pad, im.height)))
    out.mkdir(parents=True, exist_ok=True)
    im.save(out / f"{name}.png")
    print("->", out / f"{name}.png", im.size)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dashboard", default=str(STUDY / "dashboard.html"))
    ap.add_argument("--out", default=str(STUDY / "writeup-figures"))
    ap.add_argument("--only", default="", help="comma-separated figure names")
    ap.add_argument("--width", type=int, default=640)
    ap.add_argument("--scale", type=int, default=3)
    a = ap.parse_args()
    html = Path(a.dashboard).read_text()
    for name, (sel, idx, allonly) in FIGURES.items():
        if not a.only or name in a.only.split(","):
            render(html, name, sel, idx, allonly, Path(a.out), a.width, a.scale)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
