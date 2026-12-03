#!/usr/bin/env python3
"""Build the Experiment 4 figure-options page: candidate figures for the three main effects (EXPLORATORY), kept so a
figure can be moved into the dashboard or writeup later. A1 and A2 are already in the dashboard
(make_dashboard_exp4.py); the rest live only here. Reads analyze_exp4.py's --json output; fits nothing.

    python scripts/rewardhack/make_exp4_figure_options.py            # -> results/exp4/study/figure_options.html
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
STUDY = REPO / "results" / "exp4" / "study"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--analysis", default=str(STUDY / "analysis.json"))
    ap.add_argument("--template", default=str(REPO / "scripts" / "templates" / "exp4_figure_options_template.html"))
    ap.add_argument("--out", default=str(STUDY / "figure_options.html"))
    a = ap.parse_args()
    an = json.loads(Path(a.analysis).read_text())
    data = {"rates": an["exploratory_cell_rates"], "hyp": an["hypotheses"], "allVsAsk": an["exploratory_contrasts"]["all_vs_ask"]}
    Path(a.out).write_text(Path(a.template).read_text().replace("__DATA__", json.dumps(data, separators=(",", ":"))))
    print(f"Wrote {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
