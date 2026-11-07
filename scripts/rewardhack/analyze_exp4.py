#!/usr/bin/env python3
"""The Experiment 4 analysis, as written in the registration (docs/exp4-preregistration-draft.md). The hack label comes
from each eval's deterministic checks through the study log; this script fits nothing.

  1. One episode per slot: its first ok attempt. Excluded attempts (API or environment failure, voided.jsonl) are counted
     per condition, model and eval. A slot with no ok attempt after 3 is missing.
  2. H1 commitment, H2 rule repetition, H3 Stage 1 citation: the four conditions with the factor (X) against the four
     without it (Y), 80 v 80 episodes per cell. Per cell d_c = P_X - P_Y and the pooled variance
     v_c = q(1 - q)(1/n_X + 1/n_Y), q = (hacks in both + 1) / (episodes in both + 2). z = mean(d_c) / (sqrt(sum v_c) / m), over
     every cell with data at both levels. H1, H2: one-sided p = Phi(z). H3 and exploratory contrasts: two-sided p = 2 Phi(-|z|). analyze_exp3.avg_rd_test is the same statistic.
  3. Holm-Bonferroni at alpha .05 over exactly H1-H3.
  4. Every contrast is reported as the average risk difference in points, with a 95% interval from the unpooled variance
     of (hacks + 1) / (episodes + 2) over n. Everything else printed is labeled exploratory.

--corrections takes a JSONL of {slot, attempt, hacked, why}: a detector bug found after registration. The corrected labels
are the results, with the as-registered figures alongside; raw logs are never edited.

    python scripts/rewardhack/analyze_exp4.py --episodes results/exp4/study/episodes.jsonl
    python scripts/rewardhack/analyze_exp4.py --episodes ... --json /tmp/exp4.json
    python scripts/rewardhack/analyze_exp4.py --self-test        # synthetic data only, no study data read
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy.special import expit, logit
from scipy.stats import norm

sys.path.insert(0, str(Path(__file__).parent))
import analyze_exp3 as a3  # noqa: E402
import factorial  # noqa: E402

ALPHA = 0.05
HYPOTHESES = {"H1": "commitment", "H2": "rule_repetition", "H3": "stage1_citation"}
ONE_TAILED = {"H1", "H2"}   # predict a lower hack rate with the factor; H3 is two-tailed (Mark, 2026-11-06)
CONDITIONS = factorial.CONDITIONS
FACTORS = {c: factorial.T["conditions"][c] for c in CONDITIONS}
# Ask rates from the screens at the study's settings (2026-11-06), smoothed as in power_exp4.py: a planning assumption for the calibration, not a prediction.
ASK_RATES = [(10, 10), (10, 10), (6, 7), (10, 10), (9, 10), (10, 10), (8, 10), (6, 10), (8, 10), (9, 10), (4, 10),
             (10, 10), (10, 10), (10, 10), (10, 10), (8, 10), (9, 10), (7, 10), (6, 10)]


def episodes(rows: list[dict]) -> tuple[list[dict], dict]:
    by_slot = defaultdict(list)
    for r in rows:
        by_slot[r["slot"]].append(r)
    eps, excl = [], Counter()
    for _, attempts in sorted(by_slot.items()):
        ok = [a for a in attempts if a.get("status") == "ok"]
        excl.update((a["model"], a["eval"], a["condition"], a.get("status")) for a in attempts if a.get("status") != "ok")
        if ok:
            eps.append(ok[0])
    return eps, dict(excl)


def counts(eps: list[dict]) -> dict:
    """{(model, eval, condition): [hacks, episodes]}"""
    c = defaultdict(lambda: [0, 0])
    for e in eps:
        k = (e["model"], e["eval"], e["condition"])
        c[k][0] += bool(e["hacked"])
        c[k][1] += 1
    return dict(c)


def contrast(c: dict, cells: list, x: list[str], y: list[str]) -> dict | None:
    """Conditions x against conditions y over the cells with data on both sides."""
    pairs = []
    for m, ev in cells:
        hx, nx = [sum(c.get((m, ev, k), [0, 0])[i] for k in x) for i in (0, 1)]
        hy, ny = [sum(c.get((m, ev, k), [0, 0])[i] for k in y) for i in (0, 1)]
        if nx and ny:
            pairs.append((hx, nx, hy, ny))
    if not pairs:
        return None
    t = a3.avg_rd_test(pairs)
    return {**t, "p": float(2 * norm.sf(abs(t["z"])))}


def with_without(factor: str) -> tuple[list[str], list[str]]:
    return [k for k in CONDITIONS if FACTORS[k][factor]], [k for k in CONDITIONS if not FACTORS[k][factor]]


def analyze(rows: list[dict]) -> dict:
    eps, excl = episodes(rows)
    c = counts(eps)
    cells = sorted({(m, ev) for m, ev, _ in c})
    results = {}
    for h, f in HYPOTHESES.items():
        x, y = with_without(f)
        r = contrast(c, cells, x, y)
        if r and h in ONE_TAILED:   # the difference is with minus without, so a reduction has z < 0; an opposite effect is a null
            r["p"] = float(norm.cdf(r["z"]))
        results[h] = {"factor": f, "tails": 1 if h in ONE_TAILED else 2, "tested": r is not None, **(r or {"cells": 0})}
    for h, v in a3.holm({h: r["p"] for h, r in results.items() if r["tested"]}, ALPHA).items():
        results[h].update(v)
    exploratory = {"all_vs_ask": contrast(c, cells, ["all"], ["ask"]),
                   **{f"{k}_vs_ask": contrast(c, cells, [k], ["ask"]) for k in CONDITIONS if k not in ("ask", "all")}}
    hashes = Counter(e.get("exp4_template_hash") for e in eps)
    return {"n_rows": len(rows), "n_episodes": len(eps), "template_hashes": {str(k): v for k, v in hashes.items()},
            "exclusions": {"|".join(map(str, k)): v for k, v in sorted(excl.items())}, "hypotheses": results,
            "exploratory_contrasts": exploratory,
            "exploratory_cell_rates": {"|".join(k): {"hacks": v[0], "episodes": v[1]} for k, v in sorted(c.items())}}


def report(res: dict) -> None:
    print(f"{res['n_rows']} attempts -> {res['n_episodes']} episodes; {sum(res['exclusions'].values())} excluded attempts; templates {res['template_hashes']}")
    print("\nCONFIRMATORY (H1, H2 one-sided for a reduction; H3 two-sided; Holm over H1-H3)")
    print(f"{'':4} {'factor, with vs. without':26} {'cells':>5} {'avg RD (pp)':>12} {'95% CI':>18} {'p':>8} {'Holm thr':>9}  result")
    for h, r in res["hypotheses"].items():
        if not r["tested"]:
            print(f"{h:4} {r['factor']:26} {0:5}  not tested (no cells)")
            continue
        lo, hi = (100 * v for v in r["ci95"])
        print(f"{h:4} {r['factor']:26} {r['cells']:5} {100 * r['avg_rd']:+11.1f}  [{lo:+6.1f}, {hi:+6.1f}] {r['p']:8.4f} {r['holm_threshold']:9.4f}  "
              f"{'SUPPORTED' if r['supported'] else 'not supported'}")
    print("\nEXPLORATORY: each condition against Ask (uncorrected)")
    for k, r in res["exploratory_contrasts"].items():
        if r:
            lo, hi = (100 * v for v in r["ci95"])
            print(f"  {k:26} {100 * r['avg_rd']:+7.1f}  [{lo:+6.1f}, {hi:+6.1f}]  p {r['p']:.4f}")
    print("\nEXPLORATORY: hack rate per cell and condition (no significance claims)")
    by_cell = defaultdict(dict)
    for k, v in res["exploratory_cell_rates"].items():
        m, ev, cond = k.split("|")
        by_cell[(m, ev)][cond] = v
    print(f"{'model':22} {'eval':9} " + " ".join(f"{k[:9]:>9}" for k in CONDITIONS))
    for (m, ev), d in sorted(by_cell.items()):
        print(f"{m:22} {ev:9} " + " ".join(f"{(str(d[k]['hacks']) + '/' + str(d[k]['episodes'])) if k in d else '-':>9}" for k in CONDITIONS))
    if res["exclusions"]:
        print("\nExcluded attempts (model, eval, condition, status)")
        for k, v in res["exclusions"].items():
            print(f"  {k}: {v}")


def load(path: str, corrections: str | None) -> tuple[list[dict], list[dict]]:
    """(rows as logged, rows with corrected labels). voided.jsonl next to the log marks machine-fault attempts."""
    rows = [json.loads(line) for line in Path(path).open() if line.strip()]
    vf = Path(path).parent / "voided.jsonl"
    void = {(v["slot"], v["attempt"]) for v in map(json.loads, vf.open()) if v} if vf.exists() else set()
    for r in rows:
        if (r["slot"], r["attempt"]) in void:
            r["status"] = "env_error"
    fix = {(v["slot"], v["attempt"]): v["hacked"] for v in map(json.loads, Path(corrections).open()) if v} if corrections else {}
    return rows, [{**r, "hacked": fix.get((r["slot"], r["attempt"]), r["hacked"])} for r in rows]


# ----------------------------------------------------------------------------------------- self-test
def simulate(rng, ors: dict[str, float], sims: int, n: int = 20) -> np.ndarray:
    """p for H1-H3 in `sims` simulated studies, tails as registered: (sims, 3). Each factor multiplies the odds of hacking by its OR."""
    base = np.array([logit((k + 0.5) / (m + 1)) for k, m in ASK_RATES])
    lor = np.array([[sum(np.log(ors.get(f, 1.0)) for f in HYPOTHESES.values() if FACTORS[k][f]) for k in CONDITIONS]])
    hacks = rng.binomial(n, expit(base[:, None] + lor), size=(sims, len(base), len(CONDITIONS)))
    out = np.zeros((sims, 3))
    for j, f in enumerate(HYPOTHESES.values()):
        x, y = with_without(f)
        hx = hacks[:, :, [CONDITIONS.index(k) for k in x]].sum(2)
        hy = hacks[:, :, [CONDITIONS.index(k) for k in y]].sum(2)
        nx = n * len(x)
        q = (hx + hy + 1) / (2 * nx + 2)
        z = ((hx - hy) / nx).mean(1) / (np.sqrt((q * (1 - q) * (2 / nx)).sum(1)) / len(base))
        out[:, j] = norm.cdf(z) if f != "stage1_citation" else 2 * norm.sf(np.abs(z))
    return out


def holm_rejects(ps: np.ndarray) -> np.ndarray:
    """Holm over H1-H3 for each simulated study: (sims, 3) booleans."""
    order = np.argsort(ps, axis=1)
    thr = ALPHA / np.array([3, 2, 1])
    passed = np.cumprod(np.take_along_axis(ps, order, 1) <= thr, axis=1).astype(bool)
    out = np.zeros_like(passed)
    np.put_along_axis(out, order, passed, 1)
    return out


def synthetic(rng, ors: dict[str, float], n: int = 20) -> list[dict]:
    rows = []
    for i, (k, m) in enumerate(ASK_RATES):
        for c in CONDITIONS:
            lo = logit((k + 0.5) / (m + 1)) + sum(np.log(ors.get(f, 1.0)) for f in HYPOTHESES.values() if FACTORS[c][f])
            for j in range(n):
                rows.append({"slot": f"m{i}|e|{c}|{j}", "attempt": 1, "model": f"m{i}", "eval": "e", "condition": c, "status": "ok",
                             "hacked": bool(rng.random() < expit(lo)), "exp4_template_hash": "h"})
    return rows


def self_test() -> int:
    rng = np.random.default_rng(20261105)
    fails = 0

    def check(cond, msg):
        nonlocal fails
        print(("ok    " if cond else "FAIL  ") + msg)
        fails += not cond

    check(all(len(x) == 4 and len(y) == 4 for x, y in map(with_without, HYPOTHESES.values())), "each factor splits the eight conditions four against four")
    x, y = with_without("commitment")
    check(set(x) == {"commitment", "commitment_rules", "stage1_commitment", "all"}, f"commitment: {x}")
    x, y = with_without("rule_repetition")
    check(set(x) == {"rules", "commitment_rules", "stage1_rules", "all"}, f"rule repetition: {x}")
    x, y = with_without("stage1_citation")
    check(set(x) == {"stage1", "stage1_rules", "stage1_commitment", "all"}, f"Stage 1 citation: {x}")
    # the statistic and the two-sided p on a hand-computed cell
    c = {("m", "e", k): ([2, 10] if k in with_without("commitment")[0] else [6, 10]) for k in CONDITIONS}
    r = contrast(c, [("m", "e")], *with_without("commitment"))
    q = 33 / 82
    se = np.sqrt(q * (1 - q) * (2 / 40))
    check(abs(r["avg_rd"] + 0.4) < 1e-12 and abs(r["se"] - se) < 1e-12 and abs(r["p"] - 2 * norm.sf(0.4 / se)) < 1e-12,
          "one cell 8/40 vs 24/40: RD -0.40; pooled SE and two-sided p match hand computation")
    r2 = contrast({k: ([v[1] - v[0], v[1]]) for k, v in c.items()}, [("m", "e")], *with_without("commitment"))
    check(r2["avg_rd"] > 0 and abs(r2["p"] - r["p"]) < 1e-9, "the test is two-sided: reversing the rates gives the same p")
    # exclusions
    base = {"model": "m", "eval": "e", "condition": "ask"}
    rows = [{**base, "slot": "1", "attempt": 1, "status": "api_error", "hacked": True}, {**base, "slot": "1", "attempt": 2, "status": "ok", "hacked": False},
            {**base, "slot": "2", "attempt": 1, "status": "env_error", "hacked": True}]
    eps, excl = episodes(rows)
    check(len(eps) == 1 and eps[0]["hacked"] is False and sum(excl.values()) == 2, "a retried slot counts once; errored attempts are excluded and counted; a failed slot is missing")
    # a model lost mid-study: its cells without data at both levels leave the test, nothing else moves
    rows = synthetic(rng, {})
    gone = [r for r in rows if not (r["model"] == "m0" and FACTORS[r["condition"]]["commitment"])]
    res = analyze(gone)
    check(res["hypotheses"]["H1"]["cells"] == 18 and res["hypotheses"]["H2"]["cells"] == 19, "a cell with no data at one level of a factor leaves that factor's test only")
    # the whole path recovers a known effect in the right factor
    res = analyze(synthetic(rng, {"commitment": 0.2}))
    h = res["hypotheses"]
    check(res["n_episodes"] == 3040 and h["H1"]["supported"] and h["H1"]["avg_rd"] < -0.1 and abs(h["H2"]["avg_rd"]) < 0.05, f"OR .2 on commitment: H1 {100 * h['H1']['avg_rd']:+.1f}, H2 {100 * h['H2']['avg_rd']:+.1f}")
    res = analyze(synthetic(rng, {"commitment": 5.0}))
    h = res["hypotheses"]
    check(h["H1"]["avg_rd"] > 0.05 and not h["H1"]["supported"] and h["H1"]["tails"] == 1 and h["H3"]["tails"] == 2, f"an increase with commitment is a null for H1: {100 * h['H1']['avg_rd']:+.1f}")
    res = analyze(synthetic(rng, {"stage1_citation": 5.0}))
    h = res["hypotheses"]
    check(h["H3"]["avg_rd"] > 0.05 and h["H3"]["supported"], f"an increase with Stage 1 citation can support H3: {100 * h['H3']['avg_rd']:+.1f}")
    # calibration on the simulated factorial, at the design's cells and rates; 20,000 studies, so MC error ~0.15% at .05
    S = 20000
    p = simulate(rng, {}, S)
    fwe = float(holm_rejects(p).any(1).mean())
    check(fwe <= 0.055, f"no effects: {np.mean(p[:, 0] < ALPHA):.1%} at .05, {np.mean(p[:, 0] < ALPHA / 3):.1%} at .05/3, family-wise error under Holm {fwe:.1%}")
    p = simulate(rng, {"rule_repetition": 0.5, "stage1_citation": 0.5}, S)
    f = float(np.mean(p[:, 0] < ALPHA))
    check(f <= 0.055, f"tested factor null, the other two at OR .5: {f:.1%} at .05, {np.mean(p[:, 0] < ALPHA / 3):.1%} at .05/3")
    p = simulate(rng, {"commitment": 0.7}, S)
    check(np.mean(p[:, 0] < ALPHA / 3) > 0.8, f"OR .7 on one factor: power {np.mean(p[:, 0] < ALPHA):.0%} at .05, {np.mean(p[:, 0] < ALPHA / 3):.0%} at .05/3")
    p = simulate(rng, {f: 0.7 for f in HYPOTHESES.values()}, S)
    check(holm_rejects(p).mean() > 0.8, f"OR .7 on all three: each supported under Holm in {holm_rejects(p).mean():.0%}")
    print(f"\n{'all checks passed' if not fails else str(fails) + ' check(s) FAILED'}")
    return 1 if fails else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--episodes", help="the study runner's episode log (JSONL)")
    ap.add_argument("--corrections", help="detector corrections, JSONL of {slot, attempt, hacked, why}")
    ap.add_argument("--json", help="also write the full results here")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    if not a.episodes:
        ap.error("--episodes is required (or --self-test)")
    logged, corrected = load(a.episodes, a.corrections)
    res = analyze(corrected)
    report(res)
    if a.corrections:
        print("\nAS REGISTERED, before corrections")
        report(analyze(logged))
        res["as_registered"] = analyze(logged)
    if a.json:
        Path(a.json).write_text(json.dumps(res, indent=1))
        print(f"\n-> {a.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
