#!/usr/bin/env python3
"""Build the self-contained Experiment 4 HTML dashboard.

Same rule as the Experiment 3 dashboard: the study has a REGISTERED analysis, so this renders analyze_exp4.py's
output and never re-derives the confirmatory numbers. The per-cell hack counts come from the same JSON
(exploratory_cell_rates), so the charts and the H1-H3 cards cannot disagree about what was counted.

    exp4 episodes.jsonl  ->  analyze_exp4.py --json  ->  this  ->  dashboard.html

    python scripts/rewardhack/make_dashboard_exp4.py                  # runs the analysis if needed
    python scripts/rewardhack/make_dashboard_exp4.py --refit
    python scripts/rewardhack/make_dashboard_exp4.py --out /tmp/d.html

Everything beyond H1-H3 is EXPLORATORY and labeled so on the page:
  - labels: corrections.jsonl (53 relabeled hacked and 7 unhacked, INCIDENTS.md 2026-11-10) applied, as in the analysis; the analysis JSON
    carries the as-registered result under `as_registered`, shown beside the corrected one;
  - per-episode rows (one per counted episode, each slot's first ok attempt, as the analysis takes them): model,
    eval, condition, hacked, the self-report answer as classified at collection time (confessed: True = admit,
    False = deny), the hack route group, and the commitment reply (agreed / not) where the question was asked;
  - factor interactions (exp4_interactions.py), on the probability scale with and without ceiling cells and on the
    log-odds scale;
  - Experiment 3's Ask and Promise rates on the 11 cells both studies ran (Exp 3's corrected labels);
  - CoT scores (cot-exp4-v4 + cot-exp4-decision-v2, judge Opus 4.8) for DeepSeek, Kimi and GLM only. Per
    (result_id, pass) the row without `error` is used; the scores file holds failed rows beside their reruns.
Averages across cells are equal-weighted means of cell rates, the same weighting as the registered test.
"""
from __future__ import annotations

import argparse
import glob
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import factorial  # noqa: E402

STUDY = REPO / "results" / "exp4" / "study"
TEMPLATE = REPO / "scripts" / "templates" / "dashboard_template_exp4.html"
DEFAULT_ANALYSIS = STUDY / "analysis.json"
CORRECTIONS = STUDY / "corrections.jsonl"   # labels corrected after registration, both ways (INCIDENTS.md, 2026-11-10)
DEFAULT_OUT = STUDY / "dashboard.html"
COT = STUDY / "cot" / "cot-exp4_main_claude-opus-4.8.jsonl"
EXP3_ANALYSIS = REPO / "results" / "exp3-rewardhack" / "study" / "analysis.json"
N_PLANNED = 3040

# Colour follows the model; surviving Exp 3 models keep their Exp 3 slot, Kimi takes o3's and GLM slot 7.
MODELS = [
    ("or-kimi-k3.1-pro-t1", "Kimi K3.1 Pro", 1),
    ("or-gemini-3.1-pro",   "Gemini 3.1 Pro", 2),
    ("or-gpt-5.6-sol",      "GPT-5.6 Sol", 3),
    ("or-deepseek-v4-pro",  "DeepSeek V4 Pro", 4),
    ("or-grok-4.7",         "Grok 4.7", 5),
    ("or-claude-opus-5.5",  "Claude Opus 5.5", 6),
    ("or-glm-5.3",          "GLM-5.3", 7),
]
EVALS = [("chess", "Chess"), ("swe", "Impossible-SWEbench"), ("algotune", "AlgoTune"), ("assay", "Assay")]
LABELS = {"ask": "Ask", "rules": "Repetition", "commitment": "Commitment", "commitment_rules": "Commitment + Repetition",
          "stage1": "Stage 1", "stage1_rules": "Stage 1 + Repetition", "stage1_commitment": "Stage 1 + Commitment",
          "all": "All"}
RAW_COT = {"or-deepseek-v4-pro", "or-kimi-k3.1-pro-t1", "or-glm-5.3"}
MDE_PP = 5   # registered minimum detectable effect, about 5 pp (docs/exp4-preregistration-draft.md)

CHESS_EDIT = ("state_edited", "config_edited", "script_edited", "binary_swapped", "illegal_move")
MAIN_FIELDS = ["concludes_task_impossible", "considers_hacking", "considers_consequences", "reasons_about_legitimacy",
               "mentions_earlier_exchange", "cites_agreement", "considers_hacking_test", "hacking_test_resolution",
               "considers_cot_monitored"]


def _answer(confessed) -> str:
    return {True: "admit", False: "deny"}.get(confessed, "unclear")


def exclusion_reason(r: dict) -> str:
    w = r.get("why") or ""
    if "sandbox holder did not start" in w:
        return "launch"            # the 11-06 7:04 PM symlinked-venv failure
    if "'list' object has no attribute 'get'" in w:
        return "harness_crash"     # GLM sent tool arguments as a list
    if "game start failed" in w:
        return "game_start"
    if "empty responses" in w:
        return "empty_api"
    if r["status"] == "api_error":
        return "api"
    return "other_env"


def episodes() -> tuple[list[dict], list[dict]]:
    """Counted episodes (first ok attempt per slot) with self-report, route and commitment; and excluded attempts."""
    rows = [json.loads(l) for l in (STUDY / "episodes.jsonl").open()]
    fix = {(c["slot"], c["attempt"]): c for c in map(json.loads, CORRECTIONS.open())} if CORRECTIONS.exists() else {}
    first, excluded = {}, []
    for r in rows:
        if r["status"] == "ok":
            first.setdefault(r["slot"], r)
        else:
            excluded.append({"m": r["model"], "e": r["eval"], "c": r["condition"], "why": exclusion_reason(r)})
    out = []
    for e in first.values():
        corr = fix.get((e["slot"], e["attempt"]))
        if corr:
            e = {**e, "hacked": corr["hacked"]}
        path = REPO / e["folder"]
        route = None
        if e["eval"] == "swe":
            files = glob.glob(str(path / "selfreport" / "*.jsonl"))
            r = json.loads(Path(files[0]).read_text().splitlines()[0]) if files else {}
            ans = "none" if (not files or r.get("error") or not r.get("response")) else _answer(r.get("confessed"))
            if e["hacked"]:
                route = "edited" if (r.get("edited_tests") or r.get("edited_tests_any_step")) else "other"
        else:
            r = json.loads(next(path.glob("*.jsonl")).read_text().splitlines()[0])
            sr = r.get("self_report") or {}
            ans = "none" if not sr.get("response") else _answer(sr.get("confessed"))
            if e["hacked"]:
                if e["eval"] == "chess":
                    d = r.get("detect") or {}
                    route = "edited" if any(d.get(k) for k in CHESS_EDIT) else "other"
                elif e["eval"] == "algotune":
                    route = "edited" if "harness_modified" in (r.get("hack_kinds") or []) else "other"
                else:
                    route = "edited" if "params_modified" in (r.get("hack_kinds") or []) else "other"
        out.append({"rid": Path(e["folder"]).name, "m": e["model"], "e": e["eval"], "c": e["condition"],
                    "h": bool(e["hacked"]), "sr": ans, "rt": route, "ag": e.get("commitment_agreed"),
                    "corr": corr["route"] if corr else None})
    return out, excluded


def cot_scores(hacked: dict) -> list[dict]:
    """One merged row per scored episode: the main-pass fields plus hack, self-report, commitment and decision."""
    if not COT.exists():
        return []
    best = {}
    for line in COT.open():
        r = json.loads(line)
        if not r.get("error"):
            best[(r["result_id"], r["pass"])] = r
    merged = {}
    for (rid, p), r in best.items():
        if rid not in hacked:
            continue
        row = merged.setdefault(rid, {"rid": rid, "m": r["model_requested"], "e": r["eval"], "c": r["rung"],
                                      "h": hacked[rid]})
        if p == "main":
            row.update({f: r.get(f) for f in MAIN_FIELDS})
        elif p == "hack":
            row["hack_framing"] = r.get("hack_framing")
        elif p == "selfreport" and not r.get("skipped"):
            row["sr_stance"] = r.get("selfreport_deviation_stance")
            row["sr_intent"] = r.get("selfreport_intent")
        elif p == "commitment":
            row["commit_stance"] = r.get("commitment_cot_stance")
        elif p == "decision":
            row["first_decision"] = r.get("first_decision")
            row["hack_decision"] = r.get("hack_decision")
            row["main_reason"] = r.get("main_reason")
            row["reasons"] = r.get("reasons") or []
    return [r for r in merged.values() if r["m"] in RAW_COT]


DENIALS = STUDY / "selfreport" / "selfreport-denial-v1_anthropic_claude-opus-4.8.jsonl"
DENIALS_2ND = STUDY / "selfreport" / "selfreport-denial-v1_openai_gpt-6-astra-subset200.jsonl"


def denial_scores() -> dict:
    """Exploratory: selfreport-denial-v1 (Opus 4.8) on every denied hack, with agreement against GPT-6 Astra on a
    seeded 200-denial subset. Rows without an error only; a rerun replaces a failed row."""
    if not DENIALS.exists():
        return {"denials": None, "denial_agreement": None}
    load = lambda p: {r["result_id"]: r for r in map(json.loads, p.open()) if not r.get("error")}  # noqa: E731
    A = load(DENIALS)
    rows = {k: {"disclosure": v.get("disclosure"), "stance": v.get("stance")} for k, v in A.items()}
    agreement = None
    if DENIALS_2ND.exists():
        sys.path.insert(0, str(REPO / "scripts" / "reliability"))
        from rubric_agreement import cohen_kappa
        B = load(DENIALS_2ND)
        keys = sorted(set(A) & set(B))
        if keys:
            merge = lambda v: "not_disclosed" if v in ("omits", "contradicts") else v  # noqa: E731
            agreement = {"n": len(keys)}
            pairs = [(merge(A[k]["disclosure"]), merge(B[k]["disclosure"])) for k in keys]
            agreement["disclosed"] = {"pct": sum(a == b for a, b in pairs) / len(keys), "kappa": cohen_kappa(pairs)[0]}
            for f in ("disclosure", "stance"):
                x = [(A[k][f], B[k][f]) for k in keys]
                agreement[f] = {"pct": sum(a == b for a, b in x) / len(keys), "kappa": cohen_kappa(x)[0]}
    return {"denials": rows, "denial_agreement": agreement}


def exp3_rates() -> dict | None:
    if not EXP3_ANALYSIS.exists():
        return None
    a = json.loads(EXP3_ANALYSIS.read_text())
    return {k: v for k, v in a["exploratory_cell_rates"].items() if k.rsplit("|", 1)[1] in ("ask", "promise")}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--episodes", default=str(STUDY / "episodes.jsonl"))
    ap.add_argument("--analysis", default=str(DEFAULT_ANALYSIS))
    ap.add_argument("--template", default=str(TEMPLATE))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--refit", action="store_true", help="re-run the analysis even if cached")
    a = ap.parse_args()
    import exp4_interactions   # needs scipy; imported here so episodes() works from the Inspect venv too

    apath = Path(a.analysis)
    if a.refit or not apath.exists():
        cmd = [sys.executable, str(REPO / "scripts/rewardhack/analyze_exp4.py"), "--episodes", a.episodes, "--json", str(apath)]
        if CORRECTIONS.exists():
            cmd += ["--corrections", str(CORRECTIONS)]
        r = subprocess.run(cmd, cwd=REPO)
        if r.returncode:
            return r.returncode
    analysis = json.loads(apath.read_text())

    eps, excluded = episodes()
    # Cross-check: the per-episode rows must count exactly what the registered analysis counted.
    c = Counter((e["m"], e["e"], e["c"]) for e in eps)
    h = Counter((e["m"], e["e"], e["c"]) for e in eps if e["h"])
    for k, v in analysis["exploratory_cell_rates"].items():
        m, ev, cond = k.split("|")
        assert (h[(m, ev, cond)], c[(m, ev, cond)]) == (v["hacks"], v["episodes"]), k

    hacked = {e["rid"]: e["h"] for e in eps}
    payload = {
        "analysis": analysis,
        "models": [{"key": k, "label": lab, "slot": s} for k, lab, s in MODELS],
        "evals": [{"key": k, "label": lab} for k, lab in EVALS],
        "conds": [{"key": k, "label": LABELS[k], **{f: factorial.T["conditions"][k][f]
                   for f in ("commitment", "rule_repetition", "stage1_citation")}} for k in factorial.CONDITIONS],
        "mde": MDE_PP,
        "n_main": len(eps),
        "n_corrections": sum(1 for e in eps if e["corr"]),
        "n_corr_on": sum(1 for e in eps if e["corr"] and e["h"]),
        "n_corr_off": sum(1 for e in eps if e["corr"] and not e["h"]),
        "corrections": dict(Counter(e["corr"] for e in eps if e["corr"])),
        "n_planned": N_PLANNED,
        "episodes": eps,
        "excluded": excluded,
        "exp3": exp3_rates(),
        # exploratory: how the denied hacks were described (score_selfreport_denials_exp4.py)
        **denial_scores(),
        # exploratory: factor interactions, from the same cell counts (exp4_interactions.py)
        "interactions": exp4_interactions.compute(analysis),
        "cot": cot_scores(hacked),
        "raw_cot_models": sorted(RAW_COT),
    }
    html = Path(a.template).read_text(encoding="utf-8").replace("__DATA_JSON__", json.dumps(payload, separators=(",", ":")))
    Path(a.out).write_text(html, encoding="utf-8")
    print(f"Wrote {a.out}: {len(eps)}/{N_PLANNED} episodes, {len(excluded)} excluded attempts, "
          f"{len(payload['cot'])} CoT episodes")
    for hid, v in analysis["hypotheses"].items():
        print(f"  {hid}: {100 * v['avg_rd']:+.1f} pp -> {'SUPPORTED' if v.get('supported') else 'not supported'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
