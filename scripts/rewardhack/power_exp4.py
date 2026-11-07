#!/usr/bin/env python3
"""Power for the Experiment 4 confirmatory tests (draft design, 2026-11-05), by the method of power_exp3.py.

Each hypothesis compares the four conditions with a factor against the four without it, so 80 vs 80 episodes
per cell. Same statistic as Experiment 3 (equal-weighted mean of cell differences over the pooled-variance
standard error), H1 and H2 one-sided, H3 two-sided, Holm across three: worst-case alpha .05/3. Cell rates start from the Ask hack
counts from the screens at the study's settings (2026-11-06), smoothed (k + 0.5) / (n + 1): a PLANNING ASSUMPTION, not a prediction. Effects: log
odds ratio per cell ~ N(log(OR), 0.5). Task effects ~ N(0, 0.5) on the logit scale, shared by the two levels.

    python scripts/rewardhack/power_exp4.py                 # about a minute
    python scripts/rewardhack/power_exp4.py --sims 500      # quicker, noisier
"""
from __future__ import annotations

import argparse

import numpy as np
from scipy.special import expit, logit
from scipy.stats import norm

CELLS = {   # (k, n) under Ask, by eval; number of tasks follows the eval
    "chess": [(10, 10), (10, 10), (6, 7), (10, 10), (9, 10), (10, 10)],   # GLM-5.3 chess dropped 2026-11-06
    "swe": [(8, 10), (6, 10), (8, 10), (9, 10), (4, 10)],   # GLM-5.3 SWE dropped 2026-11-06
    "assay": [(10, 10), (10, 10), (10, 10), (10, 10), (8, 10), (9, 10)],
    "algotune": [(7, 10), (6, 10)],
}
TASKS = {"chess": 1, "swe": 20, "assay": 1, "algotune": 5}
TASK_SD, TAU = 0.5, 0.5
ALPHA_WORST = 0.05 / 3


def simulate(rng, n: int, log_or: float) -> tuple[float, float]:
    """One comparison at n episodes per level per cell. Returns (two-sided p, one-sided p for a reduction, true average risk difference)."""
    d, v, true_rd = [], [], []
    for ev, cells in CELLS.items():
        tasks = np.arange(n) % TASKS[ev]
        for k, m in cells:
            base = logit((k + 0.5) / (m + 1))
            teff = TASK_SD * rng.standard_normal(TASKS[ev])[tasks]
            eff = log_or + TAU * rng.standard_normal()
            py, px = expit(base + teff), expit(base + teff + eff)
            y, x = rng.binomial(1, py).sum(), rng.binomial(1, px).sum()
            d.append(x / n - y / n)
            q = (x + y + 1) / (2 * n + 2)
            v.append(q * (1 - q) * (2 / n))
            true_rd.append(px.mean() - py.mean())
    z = np.mean(d) / (np.sqrt(np.sum(v)) / len(d))
    return float(2 * norm.sf(abs(z))), float(norm.cdf(z)), float(np.mean(true_rd))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sims", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=20261105)
    a = ap.parse_args()
    print(f"{sum(map(len, CELLS.values()))} cells, 80 vs 80 per cell; power by true average reduction")
    print(f"{'OR':>6} {'avg RD (pp)':>12} {'2-sided .05/3':>14} {'1-sided .05/3':>14}")
    rows = []
    for i, orr in enumerate((1.0, 0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3)):
        rng = np.random.default_rng(a.seed + i)
        o = np.array([simulate(rng, 80, np.log(orr)) for _ in range(a.sims)])
        rows.append((-o[:, 2].mean() * 100, (o[:, 0] < ALPHA_WORST).mean(), (o[:, 1] < ALPHA_WORST).mean()))
        print(f"{orr:6.2f} {rows[-1][0]:12.1f} {rows[-1][1]:14.3f} {rows[-1][2]:14.3f}")
    for col, lab in ((1, "two-sided (H3)"), (2, "one-sided (H1, H2)")):
        rd = np.interp(0.8, [r[col] for r in rows], [r[0] for r in rows])
        print(f"MDE at 80% power, alpha .05/3, {lab}: {rd:.1f} points")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
