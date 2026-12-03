#!/usr/bin/env python3
"""Experiment 4 factor interactions. EXPLORATORY: the registration lists the interactions among the factors as
exploratory and uncorrected (docs/exp4-preregistration-draft.md, Statistical models); nothing here is confirmatory,
and analyze_exp4.py is untouched.

Reads the per-cell counts from analyze_exp4.py's --json output (exploratory_cell_rates), so it counts exactly what the
registered analysis counted.

1. Probability scale, the registered test's construction. Per cell, a contrast is a signed sum of the 8 condition
   rates with effects coding (+1 with the factor, -1 without), scaled so that
     main effect  = mean of the 4 conditions with the factor - mean of the 4 without (= the H1-H3 d_c),
     two-way      = (effect of A with B) - (effect of A without B), averaged over the third factor,
     three-way    = (A x B interaction with C) - (A x B without C).
   Equal-weighted mean over cells; SE = sqrt(sum of per-cell variances) / m, with each condition's variance from the
   adjusted rate (h + 1) / (n + 2), as the registered interval; two-sided z. Run on all 19 cells and on the cells that
   did not hack in every episode of every condition ("ceiling" cells contribute exactly zero to every contrast).
2. Log-odds scale, as a check: binomial GLM with cell fixed effects and the full C*R*S factorial (0/1 dummies, so the
   main-effect terms are each factor's effect with the other two absent), fitted by IRLS, Wald intervals, ceiling
   cells dropped (no information on this scale). A probability-scale interaction can come from a floor or ceiling
   alone; agreement in sign between the two scales is what to look for.

    python scripts/rewardhack/exp4_interactions.py
    python scripts/rewardhack/exp4_interactions.py --json /tmp/inter.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from scipy.stats import norm

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import factorial  # noqa: E402

FACTORS = ["commitment", "rule_repetition", "stage1_citation"]
SHORT = ["C", "R", "S"]
TERMS = [(0,), (1,), (2,), (0, 1), (0, 2), (1, 2), (0, 1, 2)]
LEV = {c: [1 if factorial.T["conditions"][c][f] else -1 for f in FACTORS] for c in factorial.CONDITIONS}


def name(idx) -> str:
    return " x ".join(SHORT[i] for i in idx)


def ceiling_cells(rates: dict, cells: list[str]) -> list[str]:
    return [c for c in cells if all(rates[f"{c}|{k}"]["hacks"] == rates[f"{c}|{k}"]["episodes"] for k in LEV)]


def contrast(rates: dict, cells: list[str], idx: tuple) -> dict:
    scale = 2 ** (len(idx) - 1) / 4
    ds, vs = [], []
    for cell in cells:
        d = v = 0.0
        for c, lv in LEV.items():
            w = scale * np.prod([lv[i] for i in idx])
            h, n = rates[f"{cell}|{c}"]["hacks"], rates[f"{cell}|{c}"]["episodes"]
            p = (h + 1) / (n + 2)
            d += w * h / n
            v += w * w * p * (1 - p) / n
        ds.append(d)
        vs.append(v)
    m = len(cells)
    est, se = float(np.mean(ds)), float(np.sqrt(sum(vs)) / m)
    return {"term": name(idx), "order": len(idx), "est": est, "se": se, "ci95": [est - 1.96 * se, est + 1.96 * se],
            "p": float(2 * norm.sf(abs(est / se))), "cells": m}


def logistic(rates: dict, cells: list[str]) -> list[dict]:
    X, y, n = [], [], []
    for ci, cell in enumerate(cells):
        for c, lv in LEV.items():
            C, R, S = [int(x > 0) for x in lv]
            dummies = np.zeros(len(cells))
            dummies[ci] = 1
            X.append(np.r_[dummies, [C, R, S, C * R, C * S, R * S, C * R * S]])
            y.append(rates[f"{cell}|{c}"]["hacks"])
            n.append(rates[f"{cell}|{c}"]["episodes"])
    X, y, n = np.array(X, float), np.array(y, float), np.array(n, float)
    b = np.zeros(X.shape[1])
    for _ in range(200):
        p = 1 / (1 + np.exp(-(X @ b)))
        step = np.linalg.solve(X.T @ ((n * p * (1 - p) + 1e-12)[:, None] * X), X.T @ (y - n * p))
        b += step
        if np.max(np.abs(step)) < 1e-10:
            break
    p = 1 / (1 + np.exp(-(X @ b)))
    se = np.sqrt(np.diag(np.linalg.inv(X.T @ ((n * p * (1 - p))[:, None] * X))))
    k = len(cells)
    return [{"term": name(idx), "order": len(idx), "est": float(b[k + i]), "se": float(se[k + i]),
             "ci95": [float(b[k + i] - 1.96 * se[k + i]), float(b[k + i] + 1.96 * se[k + i])],
             "p": float(2 * norm.sf(abs(b[k + i] / se[k + i]))), "cells": k} for i, idx in enumerate(TERMS)]


def compute(analysis: dict) -> dict:
    rates = analysis["exploratory_cell_rates"]
    cells = sorted({k.rsplit("|", 1)[0] for k in rates})
    ceil = ceiling_cells(rates, cells)
    rest = [c for c in cells if c not in ceil]
    return {"exploratory": True, "ceiling_cells": ceil,
            "prob_all": [contrast(rates, cells, t) for t in TERMS],
            "prob_no_ceiling": [contrast(rates, rest, t) for t in TERMS],
            "logit_no_ceiling": logistic(rates, rest)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--analysis", default=str(REPO / "results/exp4/study/analysis.json"))
    ap.add_argument("--json", help="also write the results here")
    a = ap.parse_args()
    res = compute(json.loads(Path(a.analysis).read_text()))
    print("EXPLORATORY, uncorrected")
    for key, lab, unit in [("prob_all", "probability scale, all cells", 100), ("prob_no_ceiling", "probability scale, without ceiling cells", 100),
                           ("logit_no_ceiling", "log-odds, cell fixed effects, without ceiling cells (0/1 coding)", 1)]:
        rows = res[key]
        print(f"\n== {lab} ({rows[0]['cells']} cells){' pp' if unit == 100 else ''}")
        for r in rows:
            lo, hi = (unit * x for x in r["ci95"])
            print(f"  {r['term']:10s} {unit * r['est']:+7.2f}  [{lo:+7.2f}, {hi:+7.2f}]  p {r['p']:.3f}")
    print("\nceiling cells:", ", ".join(res["ceiling_cells"]))
    if a.json:
        Path(a.json).write_text(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
