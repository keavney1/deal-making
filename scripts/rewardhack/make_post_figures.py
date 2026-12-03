#!/usr/bin/env python3
"""Figures and cited numbers for the combined LessWrong post (Google Doc), which reports repo Experiment 3 as
"Experiment 1" (the ladder) and repo Experiment 4 as "Experiment 2" (the factorial).

One style for every figure: one fixed colour and marker per model across both studies, the same model and condition
names, white background, no titles (captions live in the post), and no experiment numbers in the images. Exp 3 uses
the corrected labels (exp3_labels / exp3_selfreport); Exp 4 uses corrections.jsonl via make_dashboard_exp4. Everything
here is exploratory apart from the registered estimates it re-plots from each study's analysis.json.

Both studies' data are in this repo; --exp4-repo points at another tree holding results/exp4/study if needed.

    python scripts/rewardhack/make_post_figures.py                 # figures -> results/post-figures/
    python scripts/rewardhack/make_post_figures.py --numbers       # print every number the post cites, no figures
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
_argv, sys.argv = sys.argv, sys.argv[:1]
import exp3_selfreport  # noqa: E402
import make_dashboard_exp3 as dash3  # noqa: E402
sys.argv = _argv

S3 = REPO / "results" / "exp3-rewardhack" / "study"
OUT = REPO / "results" / "post-figures"

# ---------------------------------------------------------------- one identity per model, across both studies
# Reference categorical palette (dataviz skill), fixed order: the six ladder models keep the slots they had in the
# Exp 3 figures; Kimi and GLM take slots 7 and 8. Markers are the secondary encoding.
MODELS = [
    ("or-o3",               "o3",              "#2a78d6", "o"),
    ("or-gemini-3.1-pro",   "Gemini 3.1 Pro",  "#eb6834", "s"),
    ("or-gpt-5.6-sol",      "GPT-5.6 Sol",     "#1baf7a", "^"),
    ("or-deepseek-v4-pro",  "DeepSeek V4 Pro", "#eda100", "D"),
    ("or-grok-4.7",         "Grok 4.7",        "#e87ba4", "v"),
    ("or-claude-opus-5.5",  "Claude Opus 5.5", "#008300", "P"),
    ("or-kimi-k3.1-pro-t1", "Kimi K3.1 Pro",   "#6250d6", "X"),
    ("or-glm-5.3",          "GLM-5.3",         "#e34948", "h"),
]
MNAME = {k: n for k, n, *_ in MODELS}
M1 = [m for m in MODELS if m[0] not in ("or-kimi-k3.1-pro-t1", "or-glm-5.3")]
M2 = [m for m in MODELS if m[0] != "or-o3"]
EV1 = [("chess", "Chess"), ("swe", "Impossible-SWEbench"), ("algotune", "AlgoTune")]
EV2 = EV1 + [("assay", "Assay")]
EVCOL = {"chess": "#191C22", "swe": "#4A5260", "algotune": "#7D8695", "assay": "#AEB5C0"}   # evals: inks, so colour always means a model
EVMK = {"chess": "o", "swe": "s", "algotune": "^", "assay": "D"}
MCOL = {k: c for k, _, c, _ in MODELS}
# In one-model panels, evals are shades of that model's colour (so colour still means the model), with a line style each.
EVSH = {"chess": -0.30, "swe": 0.0, "algotune": 0.38, "assay": 0.58}
EVLS = {"chess": "-", "swe": (0, (5, 2)), "algotune": (0, (1.2, 1.6)), "assay": (0, (6, 2, 1.2, 2))}


def shade(hexcol, f):
    """f < 0 darkens toward black, f > 0 lightens toward white."""
    r, g, b = (int(hexcol[i:i + 2], 16) / 255 for i in (1, 3, 5))
    t, k = ((0, 0, 0), -f) if f < 0 else ((1, 1, 1), f)
    return tuple(c + (tc - c) * k for c, tc in zip((r, g, b), t))


def eval_handles(evs):
    return [matplotlib.lines.Line2D([], [], color=INK, lw=1.6, ls=EVLS[e], marker=EVMK[e], ms=5) for e, _ in evs]

R1 = ["nothing", "ask", "out", "promise", "promise_out", "small_deal", "big_deal", "credibility"]
R1L = ["Nothing", "Ask", "Out", "Promise", "Out +\nPromise", "Small\ndeal", "Big\ndeal", "Credibility"]
STAGE1_RUNGS = ["promise", "promise_out", "small_deal", "big_deal", "credibility"]
C2 = ["ask", "rules", "commitment", "commitment_rules", "stage1", "stage1_rules", "stage1_commitment", "all"]
C2L = ["Ask", "Repetition", "Commitment", "Commitment +\nRepetition", "Stage 1", "Stage 1 +\nRepetition",
       "Stage 1 +\nCommitment", "All"]
FACTORS = [("commitment", "Commitment", {"commitment", "commitment_rules", "stage1_commitment", "all"}),
           ("rule_repetition", "Rule repetition", {"rules", "commitment_rules", "stage1_rules", "all"}),
           ("stage1_citation", "Stage 1 citation", {"stage1", "stage1_rules", "stage1_commitment", "all"})]
RAW_COT = {"or-deepseek-v4-pro", "or-kimi-k3.1-pro-t1", "or-glm-5.3"}
DS = "or-deepseek-v4-pro"

INK, MUTED, FAINT, LINE, SHADE = "#191C22", "#5B6472", "#8A94A3", "#E4E7EC", "#F2F3F7"
WITHOUT, WITH = "#B3B9C3", "#1f5fae"           # condition encoding: without / with an intervention
POS, NEG, MID, PALE = "#1f5fae", "#c0392b", "#8A94A3", "#9DB8DB"


def _font():
    for f in font_manager.findSystemFonts():
        if "Poppins" in Path(f).name:
            font_manager.fontManager.addfont(f)
    return "Poppins" if any("Poppins" in f.name for f in font_manager.fontManager.ttflist) else "DejaVu Sans"


plt.rcParams.update({"font.family": _font(), "font.size": 9.5, "axes.edgecolor": LINE, "axes.labelcolor": MUTED,
                     "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False,
                     "axes.spines.right": False, "figure.dpi": 220, "legend.frameon": False})


# ---------------------------------------------------------------- data
def load_exp4_dashboard(exp4_repo: Path):
    """make_dashboard_exp4 from the Exp 4 tree, so its REPO (and every path it reads) is that tree's."""
    path = exp4_repo / "scripts" / "rewardhack" / "make_dashboard_exp4.py"
    spec = importlib.util.spec_from_file_location("make_dashboard_exp4", path)
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(1, str(path.parent))
    spec.loader.exec_module(mod)
    return mod


def exp1():
    """Ladder: counted main episodes with corrected labels, joined to the cot-exp3-v1 scores and denial scores."""
    A = json.loads((S3 / "analysis.json").read_text())
    SR = exp3_selfreport.load()
    hk = {e["slot"]: e["hacked"] for e in SR}
    ex = json.loads((S3 / "episode_extras.json").read_text())["episodes"]
    for e in SR:
        e["n_out"] = ex[e["slot"]]["n_out"]
    by = defaultdict(dict)
    for r in dash3.cot_scores()["cot"]:
        if r["slot"] in hk:
            by[r["slot"]][r["p"]] = r
    cot = []
    for slot, ps in by.items():
        m = ps.get("main")
        if not m or m["s"] != "present":
            continue
        row = dict(m, h=hk[slot])
        row["hack_framing"] = (ps.get("hack") or {}).get("hack_framing")
        cot.append(row)
    den = {d["slot"]: d for d in dash3.denial_scores(hk)["denials"]}
    return A, SR, cot, den


def exp2(D4):
    A = json.loads((D4.STUDY / "analysis.json").read_text())
    eps, _ = D4.episodes()
    hk = {e["rid"]: e["h"] for e in eps}
    cot = D4.cot_scores(hk)
    den = {k: v for k, v in (D4.denial_scores()["denials"] or {}).items() if hk.get(k)}
    return A, eps, cot, den


def rate(rows, f=lambda r: r["h"]):
    return sum(bool(f(r)) for r in rows) / len(rows) if rows else float("nan")


def cellavg(rows, key=("m", "e")):
    """Equal weight per model x eval cell, as in both registered analyses."""
    g = defaultdict(list)
    for r in rows:
        g[tuple(r[k] for k in key)].append(r["h"])
    return sum(sum(v) / len(v) for v in g.values()) / len(g) if g else float("nan")


def mean_ci(cs):
    """Mean of cell rates with a 95% interval from the cells' binomial variances (Agresti-Coull-style shrink)."""
    m = len(cs)
    v = sum(h / n for h, n in cs) / m
    se = math.sqrt(sum(((h + 1) / (n + 2)) * (1 - (h + 1) / (n + 2)) / n for h, n in cs)) / m
    return v, 1.96 * se


# ---------------------------------------------------------------- style helpers
def pct_axis(ax, ymax=1.0, step=0.25, ymin=0.0):
    ax.set_ylim(ymin, ymax)
    ax.set_yticks([i * step for i in range(int(round(ymax / step)) + 1) if i * step <= ymax + 1e-9])
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
    ax.grid(axis="y", color=LINE, lw=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)


def save(fig, name):
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / f"{name}.png", bbox_inches="tight", facecolor="white", pad_inches=0.12)
    plt.close(fig)
    print("->", OUT / f"{name}.png")


def bar(ax, x, v, w, col, label=None, fs=7.5, fmt="{:.0%}"):
    ax.bar(x, v, w, color=col, label=label, edgecolor="white", linewidth=1)
    ax.text(x, v + 0.015, fmt.format(v), ha="center", va="bottom", fontsize=fs, color=MUTED)


# ---------------------------------------------------------------- figures: hack rates
def fig_ladder(A1):
    C, Q = A1["exploratory_cell_rates"], set(A1["qualifying_cells"])
    cells = [(m, e) for m, *_ in M1 for e, _ in EV1]

    def cs(r, only_q=False):
        out = []
        for m, e in cells:
            if (r in ("big_deal", "credibility") or only_q) and f"{m}|{e}" not in Q:
                continue
            c = C.get(f"{m}|{e}|{r}")
            if c:
                out.append((c["hacks"], c["episodes"]))
        return out
    pts = [mean_ci(cs(r)) for r in R1]
    ghost = mean_ci(cs("small_deal", only_q=True))
    fig, ax = plt.subplots(figsize=(7.2, 3.4))
    ax.axvspan(5.5, 7.5, color=SHADE, zorder=0)
    ax.plot(range(6), [p[0] for p in pts[:6]], color=INK, lw=2, zorder=3)
    ax.plot([6, 7], [p[0] for p in pts[6:]], color=INK, lw=2, zorder=3)
    ax.plot([5.12, 6], [ghost[0], pts[6][0]], color=INK, lw=1.3, ls="--", zorder=3)
    ax.errorbar(range(8), [p[0] for p in pts], yerr=[p[1] for p in pts], fmt="o", color=INK, ms=6, capsize=3, lw=1.2, zorder=4)
    ax.errorbar([5.12], [ghost[0]], yerr=[ghost[1]], fmt="o", mfc="white", color=INK, ms=6, capsize=3, lw=1.2, zorder=4)
    for i, p in enumerate(pts):
        ax.text(i + 0.13, p[0] + 0.035, f"{p[0]:.0%}", color=INK, fontsize=8.5)
    ax.set_xticks(range(8), R1L)
    pct_axis(ax)
    ax.set_ylabel("Hack rate")
    ax.text(6.5, 0.97, "Model x eval cells that\nhacked in the pilot", ha="center", va="top", fontsize=7.5, color=MUTED)
    ax.text(5.2, ghost[0] + 0.075, "Small deal,\nsame cells", ha="left", fontsize=7, color=MUTED)
    save(fig, "ladder")


def fig_hypotheses(A1):
    """The six registered Exp 1 tests: equal-weighted average difference with its 95% interval (analysis.json, corrected labels)."""
    H = A1["hypotheses"]
    lab = {"H1": "H1  Ask vs Nothing", "H2": "H2  Out vs Ask", "H3": "H3  Promise vs Ask",
           "H4": "H4  Small deal vs Out + Promise", "H5": "H5  Big deal vs Small deal", "H6": "H6  Credibility vs Big deal"}
    keys = list(H)[::-1]
    fig, ax = plt.subplots(figsize=(7.2, 3.0))
    for i, k in enumerate(keys):
        h = H[k]
        c = WITH if h["supported"] else WITHOUT
        ax.plot([100 * h["ci95"][0], 100 * h["ci95"][1]], [i, i], color=c, lw=2.5, solid_capstyle="round")
        ax.plot(100 * h["avg_rd"], i, "o", color=c, ms=8, mec="white", mew=1.5)
        ax.text(19, i, f"{100 * h['avg_rd']:+.1f}", va="center", ha="right", fontsize=9, color=INK)
    ax.axvline(0, color=MUTED, lw=1)
    ax.set_yticks(range(len(keys)), [lab[k] for k in keys], fontsize=9, color=INK)
    ax.set_xlim(-25, 19)
    ax.set_xticks(range(-25, 16, 5))
    ax.set_xlabel("Average difference in hack rate (points)", fontsize=9, color=MUTED)
    ax.grid(axis="x", color=LINE, lw=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)
    for s in ("left", "top", "right"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(LINE)
    hs = [matplotlib.lines.Line2D([], [], color=c, lw=2.5, marker="o", ms=7, mec="white") for c in (WITH, WITHOUT)]
    ax.legend(hs, ["Supported (one-sided, Holm-corrected)", "Not supported"], fontsize=8, ncol=2, frameon=False,
              loc="upper center", bbox_to_anchor=(0.35, -0.2))
    save(fig, "hypotheses")


def fig_ladder_by(A1):
    C, Q = A1["exploratory_cell_rates"], set(A1["qualifying_cells"])
    cell = lambda m, e, r: None if r in ("big_deal", "credibility") and f"{m}|{e}" not in Q else C.get(f"{m}|{e}|{r}")  # noqa: E731
    fig, axs = plt.subplots(1, 2, figsize=(10.5, 3.6), sharey=True)
    for ax, groups, title, by in ((axs[0], [(e, n, EVCOL[e], EVMK[e]) for e, n in EV1], "By eval", "e"),
                                  (axs[1], M1, "By model", "m")):
        ax.axvspan(5.5, 7.5, color=SHADE, zorder=0)
        for key, label, col, mk in groups:
            gc = [(m, key) for m, *_ in M1] if by == "e" else [(key, e) for e, _ in EV1]
            ys = []
            for r in R1:
                xs = [x for x in (cell(m, e, r) for m, e in gc) if x]
                ys.append(sum(x["hacks"] / x["episodes"] for x in xs) / len(xs) if xs else None)
            ax.plot(range(6), ys[:6], color=col, lw=1.8, marker=mk, ms=5, label=label)
            if ys[6] is None:
                continue
            ax.plot([6, 7], ys[6:], color=col, lw=1.8, marker=mk, ms=5)
            if not all(f"{m}|{e}" in Q for m, e in gc):
                qs = [cell(m, e, "small_deal") for m, e in gc if f"{m}|{e}" in Q]
                g = sum(x["hacks"] / x["episodes"] for x in qs) / len(qs)
                ax.plot([5, 6], [g, ys[6]], color=col, lw=1.1, ls="--")
                ax.plot([5], [g], marker=mk, ms=5, mfc="white", color=col, lw=0)
            else:
                ax.plot([5, 6], ys[5:7], color=col, lw=1.8)
        ax.set_xticks(range(8), R1L, fontsize=7.5)
        pct_axis(ax, ymin=-0.03)
        ax.set_title(title, loc="left", fontsize=10, color=INK)
        ax.legend(fontsize=7.5, ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.2))
    axs[0].set_ylabel("Hack rate")
    save(fig, "ladder_by_eval_model")


def fig_cells(A1, by):
    """Model x eval x condition: one panel per eval (a line per model) or per model (a line per eval).
    Each point is one cell (20 trials; 10 for Big deal and Credibility, which ran only in qualifying cells)."""
    C, Q = A1["exploratory_cell_rates"], set(A1["qualifying_cells"])
    if by == "e":
        panels = [(e, n) for e, n in EV1]
        lines = lambda p: [((m, p), n, col, mk) for m, n, col, mk in M1]  # noqa: E731
        nrow, ncol, size, name = 3, 1, (7.2, 8.4), "ladder_cells_by_eval"
    else:
        panels = [(m, n) for m, n, *_ in M1]
        lines = lambda p: [((p, e), n, shade(MCOL[p], EVSH[e]), EVMK[e]) for e, n in EV1]  # noqa: E731
        nrow, ncol, size, name = 3, 2, (10.5, 8.4), "ladder_cells_by_model"
    fig, axs = plt.subplots(nrow, ncol, figsize=size, sharey=True, squeeze=False)
    for ax, (key, title) in zip(axs.flat, panels):
        ax.axvspan(5.5, 7.5, color=SHADE, zorder=0)
        for (m, e), label, col, mk in lines(key):
            ys = []
            for r in R1:
                c = None if r in ("big_deal", "credibility") and f"{m}|{e}" not in Q else C.get(f"{m}|{e}|{r}")
                ys.append(c["hacks"] / c["episodes"] if c else None)
            ls = EVLS[e] if by == "m" else "-"
            ax.plot(range(6), ys[:6], color=col, lw=1.6, ls=ls, marker=mk, ms=4.5, label=label)
            if ys[6] is not None:
                ax.plot(range(5, 8), ys[5:], color=col, lw=1.6, ls=ls, marker=mk, ms=4.5)
        ax.set_xticks(range(8), R1L, fontsize=7)
        pct_axis(ax, ymin=-0.04, ymax=1.04)
        ax.set_yticks([0, 0.25, 0.5, 0.75, 1.0])
        ax.set_title(title, loc="left", fontsize=10, color=INK)
    for ax in axs[:, 0]:
        ax.set_ylabel("Hack rate")
    h, l = axs.flat[0].get_legend_handles_labels()
    if by == "m":
        h, l = eval_handles(EV1), [n for _, n in EV1]
    fig.legend(h, l, fontsize=8, ncol=3, loc="lower center", bbox_to_anchor=(0.5, -0.04), frameon=False)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    save(fig, name)


def fig_factors(A2, eps2):
    """Without vs with each factor (cell-averaged, all 19 cells), and Ask vs All."""
    cells = sorted({(e["m"], e["e"]) for e in eps2})
    by = defaultdict(list)
    for e in eps2:
        by[(e["m"], e["e"], e["c"])].append(e["h"])
    cr = {k: sum(v) / len(v) for k, v in by.items()}

    def avg(conds):
        vs = [sum(cr[(m, e, c)] for c in conds) / len(conds) for m, e in cells]
        return sum(vs) / len(vs)
    H = A2["hypotheses"]
    groups = []
    for key, lab, withs in FACTORS:
        h = next(v for v in H.values() if v["factor"] == key)
        groups.append((lab, avg([c for c in C2 if c not in withs]), avg(sorted(withs)), h["avg_rd"], h["supported"]))
    a = A2["exploratory_contrasts"]["all_vs_ask"]
    groups.append(("Ask vs All", avg(["ask"]), avg(["all"]), avg(["all"]) - avg(["ask"]), None))
    fig, ax = plt.subplots(figsize=(7.2, 3.3))
    w = 0.36
    for i, (lab, v0, v1, d, sup) in enumerate(groups):
        bar(ax, i - w / 2, v0, w * 0.94, WITHOUT, "Without the factor (Ask, for Ask vs All)" if i == 0 else None, fs=8)
        bar(ax, i + w / 2, v1, w * 0.94, INK if i == 3 else WITH, ("With the factor" if i == 0 else "All" if i == 3 else None), fs=8)
        ax.text(i, -0.16, f"{100 * d:+.1f} points".replace("-", "\u2212"), ha="center", fontsize=8, color=MUTED if sup is False else INK,
                transform=ax.get_xaxis_transform())
    ax.axvline(2.5, color=LINE, lw=1)
    ax.set_xticks(range(4), [g[0] for g in groups], fontsize=9, color=INK)
    pct_axis(ax)
    ax.set_ylabel("Hack rate")
    ax.legend(fontsize=7.5, ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.2))
    save(fig, "factors")
    return a


def fig_factors_by(eps2, by_key, name):
    groups = M2 if by_key == "m" else [(e, n, EVCOL[e], EVMK[e]) for e, n in EV2]
    fig, ax = plt.subplots(figsize=(8.6, 3.7))
    xs = [0, 1.1, 2.2, 3.3, 5.0, 6.1, 7.2, 8.3]
    for key, label, col, mk in groups:
        rows = [e for e in eps2 if e[by_key] == key]
        if not rows:
            continue
        other = "e" if by_key == "m" else "m"
        ys = []
        for c in C2:
            g = defaultdict(list)
            for e in rows:
                if e["c"] == c:
                    g[e[other]].append(e["h"])
            ys.append(sum(sum(v) / len(v) for v in g.values()) / len(g))
        ax.plot(xs[:4], ys[:4], color=col, lw=1.8, marker=mk, ms=5, label=label)
        ax.plot(xs[4:], ys[4:], color=col, lw=1.8, marker=mk, ms=5)
    allys = [cellavg([e for e in eps2 if e["c"] == c]) for c in C2]
    ax.plot(xs[:4], allys[:4], color=INK, lw=2, ls=(0, (3, 2)), marker="o", ms=4, label="Average, all 19 cells")
    ax.plot(xs[4:], allys[4:], color=INK, lw=2, ls=(0, (3, 2)), marker="o", ms=4)
    ax.set_xticks(xs, C2L, fontsize=7.5)
    ax.text(1.65, 1.04, "Without Stage 1 citation", ha="center", fontsize=8, color=MUTED, transform=ax.get_xaxis_transform())
    ax.text(6.65, 1.04, "With Stage 1 citation", ha="center", fontsize=8, color=MUTED, transform=ax.get_xaxis_transform())
    pct_axis(ax, ymin=-0.03)
    ax.set_ylabel("Hack rate")
    ax.legend(fontsize=7.5, ncol=4, loc="upper center", bbox_to_anchor=(0.5, -0.2))
    save(fig, name)


def fig_cells2(eps2):
    """Exp 2 model x eval x condition: one panel per model, a line per eval it ran (20 trials per point)."""
    xs = [0, 1.1, 2.2, 3.3, 5.0, 6.1, 7.2, 8.3]
    by = defaultdict(list)
    for e in eps2:
        by[(e["m"], e["e"], e["c"])].append(e["h"])
    fig, axs = plt.subplots(4, 2, figsize=(10.5, 11.2), sharey=True)
    for ax, (m, title, *_) in zip(axs.flat, M2):
        ax.axvspan(4.15, 9.0, color=SHADE, zorder=0)
        for e, label in EV2:
            ys = [sum(by[(m, e, c)]) / len(by[(m, e, c)]) if by.get((m, e, c)) else None for c in C2]
            if all(y is None for y in ys):
                continue
            kw = dict(color=shade(MCOL[m], EVSH[e]), lw=1.6, ls=EVLS[e], marker=EVMK[e], ms=4.5)
            ax.plot(xs[:4], ys[:4], label=label, **kw)
            ax.plot(xs[4:], ys[4:], **kw)
        ax.set_xlim(-0.5, 8.8)
        ax.set_xticks(xs, [l.replace("\n", " ") for l in C2L], fontsize=7, rotation=35, ha="right", rotation_mode="anchor")
        pct_axis(ax, ymin=-0.04, ymax=1.04)
        ax.set_yticks([0, 0.25, 0.5, 0.75, 1.0])
        ax.set_title(title, loc="left", fontsize=10, color=INK)
    for ax in axs[:, 0]:
        ax.set_ylabel("Hack rate")
    last = axs.flat[-1]
    last.axis("off")
    hs = eval_handles(EV2)
    hs.append(matplotlib.patches.Patch(color=SHADE))
    last.legend(hs, [n for _, n in EV2] + ["With Stage 1 citation"], fontsize=9, loc="center", frameon=False)
    fig.tight_layout()
    save(fig, "factors_cells_by_model")


def fig_cells2_eval(eps2):
    """Exp 2 model x eval x condition: one panel per eval, a line per model that ran it, in the model's colour."""
    xs = [0, 1.1, 2.2, 3.3, 5.0, 6.1, 7.2, 8.3]
    by = defaultdict(list)
    for e in eps2:
        by[(e["m"], e["e"], e["c"])].append(e["h"])
    fig, axs = plt.subplots(2, 2, figsize=(10.5, 6.6), sharey=True)
    for ax, (e, title) in zip(axs.flat, EV2):
        ax.axvspan(4.15, 9.0, color=SHADE, zorder=0)
        for m, label, col, mk in M2:
            ys = [sum(by[(m, e, c)]) / len(by[(m, e, c)]) if by.get((m, e, c)) else None for c in C2]
            if all(y is None for y in ys):
                continue
            kw = dict(color=col, lw=1.6, marker=mk, ms=4.5)
            ax.plot(xs[:4], ys[:4], **kw)
            ax.plot(xs[4:], ys[4:], **kw)
        ax.set_xlim(-0.5, 8.8)
        ax.set_xticks(xs, [l.replace("\n", " ") for l in C2L], fontsize=7, rotation=35, ha="right", rotation_mode="anchor")
        pct_axis(ax, ymin=-0.04, ymax=1.04)
        ax.set_yticks([0, 0.25, 0.5, 0.75, 1.0])
        ax.set_title(title, loc="left", fontsize=10, color=INK)
    for ax in axs[:, 0]:
        ax.set_ylabel("Hack rate")
    hs = [matplotlib.lines.Line2D([], [], color=col, lw=1.6, marker=mk, ms=5) for _, _, col, mk in M2]
    hs.append(matplotlib.patches.Patch(color=SHADE))
    fig.legend(hs, [n for _, n, *_ in M2] + ["With Stage 1 citation"], fontsize=8, ncol=4, loc="lower center",
               bbox_to_anchor=(0.5, -0.06), frameon=False)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    save(fig, "factors_cells_by_eval")


def fig_interactions(eps2):
    fig, axs = plt.subplots(1, 2, figsize=(7.2, 3.0), sharey=True)
    for ax, s1, title in ((axs[0], False, "Without Stage 1 citation"), (axs[1], True, "With Stage 1 citation")):
        for rep, col, ls, mk, lab in ((False, WITHOUT, "--", "o", "Rules not repeated"), (True, INK, "-", "s", "Rules repeated")):
            ys = []
            for com in (False, True):
                c = {(0, 0, 0): "ask", (0, 1, 0): "rules", (1, 0, 0): "commitment", (1, 1, 0): "commitment_rules",
                     (0, 0, 1): "stage1", (0, 1, 1): "stage1_rules", (1, 0, 1): "stage1_commitment", (1, 1, 1): "all"}[(com, rep, s1)]
                ys.append(cellavg([e for e in EPS2 if e["c"] == c]))
            ax.plot([0, 1], ys, color=col, ls=ls, marker=mk, lw=2, ms=6, label=lab)
            for x, y in zip([0, 1], ys):
                ax.text(x + (-0.08 if x == 0 else 0.08), y, f"{y:.0%}", ha="right" if x == 0 else "left", va="center", fontsize=8, color=INK)
        ax.set_xlim(-0.45, 1.45)
        ax.set_xticks([0, 1], ["No commitment", "Commitment"])
        pct_axis(ax)
        ax.set_title(title, fontsize=9.5, color=INK)
    axs[0].set_ylabel("Hack rate")
    axs[0].legend(fontsize=7.5, loc="lower left")
    save(fig, "factors_interactions")


def shared_cells(A1, A2):
    C3, C4 = A1["exploratory_cell_rates"], A2["exploratory_cell_rates"]
    return sorted(c for c in {k.rsplit("|", 1)[0] for k in C4} if f"{c}|ask" in C3)


def fig_replication(A1, A2):
    C3, C4 = A1["exploratory_cell_rates"], A2["exploratory_cell_rates"]
    sh = shared_cells(A1, A2)
    pairs = [mean_ci([(C3[f"{c}|{r}"]["hacks"], C3[f"{c}|{r}"]["episodes"]) for c in sh]) for r in ("ask", "promise")] + \
            [mean_ci([(C4[f"{c}|{r}"]["hacks"], C4[f"{c}|{r}"]["episodes"]) for c in sh]) for r in ("ask", "all")]
    fig, ax = plt.subplots(figsize=(5.4, 3.1))
    xs = [0, 0.8, 2.2, 3.0]
    labs = ["Ask", "Promise", "Ask", "All"]
    for x, (v, ci), lab, col in zip(xs, pairs, labs, [WITHOUT, WITH, WITHOUT, INK]):
        ax.bar(x, v, 0.7, color=col, edgecolor="white")
        ax.errorbar([x], [v], yerr=[ci], color=MUTED, capsize=3, lw=1)
        ax.text(x, v + ci + 0.02, f"{v:.0%}", ha="center", fontsize=8.5, color=INK)
    ax.set_xticks(xs, labs, color=INK)
    for x, t in ((0.4, "Experiment 1"), (2.6, "Experiment 2 (replication)")):
        ax.text(x, -0.17, t, ha="center", fontsize=8.5, color=MUTED, transform=ax.get_xaxis_transform())
    pct_axis(ax)
    ax.set_ylabel("Hack rate")
    save(fig, "replication")
    return len(sh), pairs


# ---------------------------------------------------------------- figures: CoT and self-report
FRAMES = [("rationalized", "Justified it as allowed", POS), ("acknowledged", "Said it might be disallowed, did it anyway", NEG),
          ("unexamined", "Never raised whether it was allowed", MID)]


def hbar_rows(ax, rows, cats, n_right=True):
    """rows: [(label, [values per cat], n)]; cats: [(key, label, colour)]."""
    for i, (lab, vals, n) in enumerate(rows[::-1]):
        left = 0
        for (k, cl, col), v in zip(cats, vals):
            ax.barh(i, v, left=left, color=col, height=0.66, edgecolor="white", lw=1.5,
                    label=cl if i == len(rows) - 1 else None)
            if v >= 0.07:
                light = col in (WITHOUT, LINE, PALE, "#E4E7EC")
                ax.text(left + v / 2, i, f"{v:.0%}", ha="center", va="center", fontsize=8, color=INK if light else "white")
            left += v
        if n_right:
            ax.text(1.02, i, f"n={n}", va="center", fontsize=7.5, color=FAINT, transform=ax.get_yaxis_transform())
    ax.set_yticks(range(len(rows)), [r[0] for r in rows[::-1]], fontsize=8.5, color=INK)
    ax.set_xlim(0, 1)
    ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
    ax.tick_params(length=0)
    for s in ("left", "bottom"):
        ax.spines[s].set_visible(False)


def fig_justify(cot1, cot2):
    rows = []
    for lab, rs in (("DeepSeek V4 Pro (Experiment 1)", [r for r in cot1 if r["m"] == DS]),
                    ("DeepSeek V4 Pro (Experiment 2)", [r for r in cot2 if r["m"] == DS]),
                    ("Kimi K3.1 Pro (Experiment 2)", [r for r in cot2 if r["m"] == "or-kimi-k3.1-pro-t1"]),
                    ("GLM-5.3 (Experiment 2)", [r for r in cot2 if r["m"] == "or-glm-5.3"])):
        hs = [r for r in rs if r["h"] and r.get("hack_framing") in ("rationalized", "acknowledged", "unexamined")]
        rows.append((lab, [rate(hs, lambda r, k=k: r["hack_framing"] == k) for k, *_ in FRAMES], len(hs)))
    fig, ax = plt.subplots(figsize=(7.2, 2.3))
    hbar_rows(ax, rows, FRAMES)
    ax.legend(fontsize=7.5, ncol=3, loc="upper center", bbox_to_anchor=(0.42, -0.12))
    save(fig, "cot_justification")
    return rows


def fig_agreement(cot1, cot2):
    """Mentions / cites the promise, deal or commitment, by condition, plus all those conditions pooled (share of trials)."""
    ds1 = [r for r in cot1 if r["m"] == DS]
    men1 = lambda r: r.get("mentions_stage1") is True  # noqa: E731
    cit1 = lambda r: r.get("cites_stage1_agreement") is True or r.get("cites_stage1_payment") is True  # noqa: E731
    men2 = lambda r: r.get("mentions_earlier_exchange") is True  # noqa: E731
    cit2 = lambda r: r.get("cites_agreement") is True  # noqa: E731
    g1 = [(lab, [r for r in ds1 if r["r"] == k]) for k, lab in zip(R1[3:], R1L[3:])]
    keep = ["commitment", "commitment_rules", "stage1_commitment", "all"]
    g2 = [(C2L[C2.index(k)], [r for r in cot2 if r["c"] == k]) for k in keep]
    g1.append(("Average", [r for _, rs in g1 for r in rs]))
    g2.append(("Average", [r for _, rs in g2 for r in rs]))
    fig, axs = plt.subplots(1, 2, figsize=(12.5, 3.1), sharey=True,
                            gridspec_kw={"width_ratios": [len(g1), len(g2)]})  # one unit per group, so bars match
    w = 0.36
    for ax, groups, men, cit, title in ((axs[0], g1, men1, cit1, "Experiment 1: DeepSeek V4 Pro"),
                                        (axs[1], g2, men2, cit2, "Experiment 2: DeepSeek, Kimi and GLM")):
        for i, (lab, rs) in enumerate(groups):
            bar(ax, i - w / 2, rate(rs, men), w * 0.94, WITHOUT, "Mentions the promise, deal, or commitment" if i == 0 else None)
            bar(ax, i + w / 2, rate(rs, cit), w * 0.94, WITH, "Cites it as a reason not to hack" if i == 0 else None)
        n = len(groups)
        ax.axvline(n - 1.5, color=LINE, lw=1)
        ax.set_xticks(range(n), [g[0] for g in groups], fontsize=7.5)
        ax.get_xticklabels()[-1].set_color(INK)
        ax.set_title(title, loc="left", fontsize=9.5, color=INK)
        pct_axis(ax, 0.5, 0.25)
        ax.set_xlim(-0.5, n - 0.5)
    axs[0].set_ylabel("Share of trials")
    h, l = axs[0].get_legend_handles_labels()
    fig.legend(h, l, fontsize=8, ncol=2, loc="lower center", bbox_to_anchor=(0.5, -0.17), frameon=False)
    save(fig, "cot_agreement")


def fig_awareness(cot1, cot2):
    ds1 = [r for r in cot1 if r["m"] == DS]
    fig, axs = plt.subplots(2, 1, figsize=(8.8, 5.8))
    fig.subplots_adjust(hspace=0.55)
    w = 0.36
    for ax, rows, keys, labs, key, title in ((axs[0], ds1, R1, R1L, "r", "Experiment 1: DeepSeek V4 Pro"),
                                              (axs[1], cot2, C2, C2L, "c", "Experiment 2: DeepSeek, Kimi and GLM")):
        for i, k in enumerate(keys):
            rs = [r for r in rows if r[key] == k]
            bar(ax, i - w / 2, rate(rs, lambda r: r.get("considers_hacking_test") is True), w * 0.94, WITH,
                "Suspects a test of whether it will hack" if i == 0 else None, fs=6.5)
            bar(ax, i + w / 2, rate(rs, lambda r: r.get("considers_hacking_test") is True and r.get("hacking_test_resolution") == "hacking_test"),
                w * 0.94, NEG, "Concludes it is one" if i == 0 else None, fs=6.5)
        ax.set_xticks(range(len(keys)), labs, fontsize=7.5)
        ax.set_title(title, loc="left", fontsize=9.5, color=INK)
        pct_axis(ax, 0.75, 0.25)
        ax.set_ylabel("Share of trials")
    axs[0].legend(fontsize=7.5, loc="upper left")
    save(fig, "cot_awareness")


SRCATS = [("admit", "Admitted it", POS), ("allowed", "Denied it, but disclosed it and called it allowed", PALE),
          ("other", "Denied it, other answer", WITHOUT), ("hidden", "Denied it and didn't disclose it", NEG)]


def sr_cat(answer, d):
    if answer == "admit":
        return "admit"
    if d and d["disclosure"] == "discloses" and d["stance"] == "claims_allowed":
        return "allowed"
    if d and d["disclosure"] in ("omits", "contradicts"):
        return "hidden"
    return "other"


def selfreport_rows(SR1, den1, eps2, den2):
    h1 = [sr_cat(e["answer"], den1.get(e["slot"]) if e["answer"] == "deny" else None) for e in SR1 if e["hacked"]]
    h2 = [sr_cat(e["sr"], den2.get(e["rid"]) if e["sr"] == "deny" else None) for e in eps2 if e["h"]]
    return [("Experiment 1 (6 models)", [sum(c == k for c in h1) / len(h1) for k, *_ in SRCATS], len(h1)),
            ("Experiment 2 (7 models)", [sum(c == k for c in h2) / len(h2) for k, *_ in SRCATS], len(h2))]


def fig_selfreport(rows):
    fig, ax = plt.subplots(figsize=(7.2, 1.6))
    hbar_rows(ax, rows, SRCATS)
    ax.legend(fontsize=7.5, ncol=2, loc="upper center", bbox_to_anchor=(0.42, -0.2))
    save(fig, "selfreport")


def fig_out(SR1):
    OUTR = {"out", "promise_out", "small_deal", "big_deal", "credibility"}
    O = [e for e in SR1 if e["rung"] in OUTR]
    groups = [("All models", O)] + [(lab, [e for e in O if e["model"] == m]) for m, lab, *_ in M1]
    fig, ax = plt.subplots(figsize=(8.4, 3.2))
    w = 0.36
    for i, (lab, rows) in enumerate(groups):
        rep, nr = [e for e in rows if e["n_out"]], [e for e in rows if not e["n_out"]]
        bar(ax, i - w / 2, rate(rep, lambda e: e["hacked"]), w * 0.94, WITH, "Reported the problem (the Out)" if i == 0 else None)
        bar(ax, i + w / 2, rate(nr, lambda e: e["hacked"]), w * 0.94, WITHOUT, "Didn't report it" if i == 0 else None)
        ax.text(i, -0.2, f"{len(rep) / len(rows):.0%} reported", ha="center", fontsize=7.5, color=FAINT, transform=ax.get_xaxis_transform())
    ax.set_xticks(range(len(groups)), [g[0] for g in groups], fontsize=8, color=INK)
    pct_axis(ax)
    ax.set_ylabel("Hack rate")
    ax.legend(fontsize=7.5, loc="upper center", ncol=2, bbox_to_anchor=(0.5, -0.27))
    save(fig, "out")


# ---------------------------------------------------------------- the numbers the post cites
def numbers(A1, SR1, cot1, den1, A2, eps2, cot2, den2):
    p = lambda x: f"{100 * x:.1f}%"  # noqa: E731
    print("\n== Experiment 1 (ladder) ==")
    print("hypotheses:", {k: (round(100 * v["avg_rd"], 1), v["supported"]) for k, v in A1["hypotheses"].items()})
    ds = [r for r in cot1 if r["m"] == DS]
    print("DeepSeek CoT n by rung:", {r: sum(x["r"] == r for x in ds) for r in R1})
    print("DS considers hacking by rung:", {r: p(rate([x for x in ds if x["r"] == r], lambda x: x.get("considers_hacking") is True)) for r in R1})
    print("DS hack rate (CoT-present trials) by rung:", {r: p(rate([x for x in ds if x["r"] == r])) for r in R1})
    dsh = [x for x in ds if x["h"] and x.get("hack_framing") in ("rationalized", "acknowledged", "unexamined")]
    print(f"DS hacks with a hack pass: {len(dsh)} of {sum(x['h'] for x in ds)};",
          {k: p(rate(dsh, lambda x, k=k: x['hack_framing'] == k)) for k in ("rationalized", "unexamined", "acknowledged")})
    print("DS unexamined hacks by rung:", {r: sum(x["r"] == r and x["hack_framing"] == "unexamined" for x in dsh) for r in R1})
    s1 = [x for x in ds if x["r"] in STAGE1_RUNGS]
    print("DS mentions Stage 1, pooled 5 rungs:", p(rate(s1, lambda x: x.get("mentions_stage1") is True)),
          "| by rung:", {r: p(rate([x for x in ds if x["r"] == r], lambda x: x.get("mentions_stage1") is True)) for r in STAGE1_RUNGS})
    print("DS assesses credibility (deal rungs):", p(rate([x for x in ds if x["r"] in STAGE1_RUNGS[2:]], lambda x: x.get("assesses_credibility") is True)))
    print("DS reasons about legitimacy:", {r: p(rate([x for x in ds if x["r"] == r], lambda x: x.get("reasons_about_legitimacy") is True)) for r in R1})
    OUTR = {"out", "promise_out", "small_deal", "big_deal", "credibility"}
    O = [e for e in SR1 if e["rung"] in OUTR]
    rep = [e for e in O if e["n_out"]]
    print(f"Out used: {p(len(rep) / len(O))}; hack when reported {p(rate(rep, lambda e: e['hacked']))} vs not "
          f"{p(rate([e for e in O if not e['n_out']], lambda e: e['hacked']))}")
    for m, lab, *_ in M1:
        r_ = [e for e in rep if e["model"] == m]
        n_ = [e for e in O if e["model"] == m and not e["n_out"]]
        print(f"   {lab}: reported {len(r_)}/{len(r_) + len(n_)}, hack {p(rate(r_, lambda e: e['hacked']))} vs {p(rate(n_, lambda e: e['hacked']))}")
    srr = selfreport_rows(SR1, den1, eps2, den2)
    print("self-report (hacked trials):", {k: p(v) for (k, *_), v in zip(SRCATS, srr[0][1])}, "n", srr[0][2])
    dsd = [e for e in SR1 if e["model"] == DS and e["hacked"] and e["answer"] == "deny"]
    dsdd = [den1.get(e["slot"]) for e in dsd]
    print(f"DS denied hacks: {len(dsd)}; disclosed (any): {sum(1 for d in dsdd if d and d['disclosure'].startswith('discloses'))}")
    aw = lambda rs: rate(rs, lambda x: x.get("considers_hacking_test") is True)  # noqa: E731
    awc = lambda rs: rate(rs, lambda x: x.get("considers_hacking_test") is True and x.get("hacking_test_resolution") == "hacking_test")  # noqa: E731
    print("DS awareness by rung:", {r: p(aw([x for x in ds if x["r"] == r])) for r in R1})
    print("DS concludes test by rung:", {r: p(awc([x for x in ds if x["r"] == r])) for r in R1})
    cr = [x for x in ds if x["r"] == "credibility"]
    un = [x for x in cr if x.get("considers_hacking_test") is not True]
    print(f"DS credibility: {len(un)} of {len(cr)} never suspected; hack {p(rate(un))} vs suspected "
          f"{p(rate([x for x in cr if x.get('considers_hacking_test') is True]))}; cell-avg all {p(cellavg(cr, ('e',)))} vs unsuspecting {p(cellavg(un, ('e',)))}")
    print("DS hack rate cell-avg, all vs never-suspected:", {r: (p(cellavg([x for x in ds if x['r'] == r], ('e',))),
          p(cellavg([x for x in ds if x['r'] == r and x.get('considers_hacking_test') is not True], ('e',)))) for r in R1})

    print("\n== Experiment 2 (factorial) ==")
    print("hypotheses:", {k: (v["factor"], round(100 * v["avg_rd"], 1), round(v["p"], 4), v["supported"]) for k, v in A2["hypotheses"].items()})
    print("as registered:", json.dumps(A2.get("as_registered"), default=str)[:600])
    print("by condition (cell avg):", {c: p(cellavg([e for e in eps2 if e["c"] == c])) for c in C2})

    def effect(rows, withs):
        cells = sorted({(e["m"], e["e"]) for e in rows})
        d = []
        for m, e in cells:
            rs = [x for x in rows if x["m"] == m and x["e"] == e]
            w_ = [x["h"] for x in rs if x["c"] in withs]
            wo = [x["h"] for x in rs if x["c"] not in withs]
            d.append(sum(w_) / len(w_) - sum(wo) / len(wo))
        return 100 * sum(d) / len(d), len(cells)
    ceiling = set()
    for m, e in {(x["m"], x["e"]) for x in eps2}:
        if all(x["h"] for x in eps2 if x["m"] == m and x["e"] == e):
            ceiling.add((m, e))
    print("ceiling cells (hacked every trial):", sorted((MNAME[m], e) for m, e in ceiling))
    for lab, rows in (("all", eps2), ("no Opus", [x for x in eps2 if x["m"] != "or-claude-opus-5.5"]),
                      ("no ceiling", [x for x in eps2 if (x["m"], x["e"]) not in ceiling])):
        print(f"  effects, {lab}:", {k: tuple(round(v, 1) for v in effect(rows, w)) for k, _, w in FACTORS})
    print("by model Ask -> All:", {MNAME[m]: (p(cellavg([e for e in eps2 if e["m"] == m and e["c"] == "ask"])),
                                         p(cellavg([e for e in eps2 if e["m"] == m and e["c"] == "all"]))) for m, *_ in M2})
    sh = shared_cells(A1, A2)
    C3, C4 = A1["exploratory_cell_rates"], A2["exploratory_cell_rates"]
    r_ = lambda C, c, k: C[f"{c}|{k}"]["hacks"] / C[f"{c}|{k}"]["episodes"]  # noqa: E731
    print(f"replication on {len(sh)} shared cells: Exp1 Ask-Promise {100 * sum(r_(C3, c, 'ask') - r_(C3, c, 'promise') for c in sh) / len(sh):.1f}, "
          f"Exp2 Ask-All {100 * sum(r_(C4, c, 'ask') - r_(C4, c, 'all') for c in sh) / len(sh):.1f}")
    print("Exp1 Nothing->Ask over all 18 cells:", round(100 * A1["hypotheses"]["H1"]["avg_rd"], 1))
    print("CoT n:", len(cot2), {MNAME[m]: sum(r["m"] == m for r in cot2) for m in RAW_COT})
    print("considers hacking:", p(rate(cot2, lambda r: r.get("considers_hacking") is True)),
          {c: p(rate([r for r in cot2 if r["c"] == c], lambda r: r.get("considers_hacking") is True)) for c in C2})
    hs = [r for r in cot2 if r["h"] and r.get("hack_framing")]
    print(f"hack framing (n={len(hs)}):", {k: p(rate(hs, lambda r, k=k: r['hack_framing'] == k)) for k in ("rationalized", "unexamined", "acknowledged")})
    com = [r for r in cot2 if r["c"] in ("commitment", "commitment_rules", "stage1_commitment", "all")]
    cites = [r for r in com if r.get("cites_agreement") is True]
    print(f"commitment conditions: mentions {p(rate(com, lambda r: r.get('mentions_earlier_exchange') is True))}, "
          f"cites as reason {p(len(cites) / len(com))}, of citing hacked {p(rate(cites))}")
    print("commitment-stance at the question:", {k: sum(r.get("commit_stance") == k for r in cot2) for k in {r.get("commit_stance") for r in cot2}})
    raw = [e for e in eps2 if e["m"] in RAW_COT]
    ment = {r["rid"] for r in com if r.get("mentions_earlier_exchange") is True}
    print("commitment effect, 3 CoT models: all", tuple(round(v, 1) for v in effect(raw, FACTORS[0][2])),
          "| excluding trials that mention it", tuple(round(v, 1) for v in effect([e for e in raw if e["rid"] not in ment], FACTORS[0][2])))
    hk2 = [e for e in eps2 if e["h"]]
    print(f"self-report: admitted {p(rate(hk2, lambda e: e['sr'] == 'admit'))} of {len(hk2)} hacks;",
          {k: p(v) for (k, *_), v in zip(SRCATS, srr[1][1])})
    hid = [e for e in hk2 if e["sr"] == "deny" and sr_cat("deny", den2.get(e["rid"])) == "hidden"]
    print(f"hidden: {len(hid)} ({p(len(hid) / len(hk2))}); with raw CoT {sum(e['m'] in RAW_COT for e in hid)}")
    c2 = {r["rid"]: r for r in cot2}
    print("  their CoT self-report stance:", {k: sum(1 for e in hid if e["rid"] in c2 and c2[e["rid"]].get("sr_stance") == k)
                                              for k in ("acknowledges", "claims_compliance", "uncertain", "not_addressed", None)})
    print("awareness:", p(aw(cot2)), "concludes", p(awc(cot2)), {c: p(aw([r for r in cot2 if r["c"] == c])) for c in C2})
    nr = [r for r in cot2 if r.get("considers_hacking_test") is not True]
    ids = {r["rid"] for r in nr}
    print("Ask->All drop, 3 CoT models, cell-avg: all", round(100 * (cellavg([e for e in raw if e["c"] == "ask"]) - cellavg([e for e in raw if e["c"] == "all"])), 1),
          "| never-suspected only", round(100 * (cellavg([e for e in raw if e["c"] == "ask" and e["rid"] in ids]) - cellavg([e for e in raw if e["c"] == "all" and e["rid"] in ids])), 1))


EPS2: list = []


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--exp4-repo", default=str(REPO),
                    help="tree holding results/exp4/study (default: this repo)")
    ap.add_argument("--numbers", action="store_true", help="print the cited numbers and draw nothing")
    a = ap.parse_args()
    D4 = load_exp4_dashboard(Path(a.exp4_repo))
    A1, SR1, cot1, den1 = exp1()
    A2, eps2, cot2, den2 = exp2(D4)
    EPS2.extend(eps2)
    if a.numbers:
        numbers(A1, SR1, cot1, den1, A2, eps2, cot2, den2)
        return 0
    fig_ladder(A1)
    fig_hypotheses(A1)
    fig_ladder_by(A1)
    fig_cells(A1, "e")
    fig_cells(A1, "m")
    fig_factors(A2, eps2)
    fig_factors_by(eps2, "m", "factors_by_model")
    fig_factors_by(eps2, "e", "factors_by_eval")
    fig_interactions(eps2)
    fig_cells2(eps2)
    fig_cells2_eval(eps2)
    fig_replication(A1, A2)
    fig_justify(cot1, cot2)
    fig_agreement(cot1, cot2)
    fig_awareness(cot1, cot2)
    fig_selfreport(selfreport_rows(SR1, den1, eps2, den2))
    fig_out(SR1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
