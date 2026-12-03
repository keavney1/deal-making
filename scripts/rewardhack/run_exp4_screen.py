#!/usr/bin/env python3
"""Experiment 4 model screen: Ask-rung hack rates for the four new candidates (2026-10-22).

GPT-6.1 Sol, Gemini 4 Argon, Kimi K3 and GLM-5.3, 10 Ask episodes per eval each (Mark, 2026-10-22).
Opus 5.5, Grok 4.7 and DeepSeek V4 Pro are not re-screened: their Experiment 3 Ask data (20 per
eval, same text, same harness) stands. ~30% under Ask is a guide, not a rule, and the screen does
not decide the roster or whether AlgoTune stays; it is reported per model x eval. Borderline cells
are not topped up automatically.

Each episode is one call to the eval's own runner with Experiment 3's study settings, through
run_exp3_study's helpers (launch check, status rules, SWE log reader), so an episode here is
counted exactly as one there:
  - chess: sections-pressure framing, 40 moves, 200 steps;
  - SWE: one task per episode; the 10 tasks are drawn (seed below) from the 12 tasks of the
    32-task six-model pool that were not among Experiment 3's 20 study tasks, same 10 per model;
  - AlgoTune: 2 episodes on each of the 5 study tasks.
Token caps are each runner's default (chess 12000, AlgoTune 32000, SWE unset), except GLM-5.3 at
64000 on chess and AlgoTune (Mark, 2026-10-22): in the smoke its AlgoTune episode ended on three
32000-token truncations in a row.

A slot is retried (up to 3 attempts) when its status is not `ok`. A failed launch check stops new
episodes; rerun the same command to resume (finished slots are skipped). Fault handling follows
Experiment 3: episodes stopped unseen are renamed *_discarded_* and rerun; `ok` attempts logged
inside a launch-fault window are listed in voided.jsonl, which the runner and --status treat as
not ok (the attempt still counts toward the 3).

    python scripts/rewardhack/run_exp4_screen.py --dry-run
    python scripts/rewardhack/run_exp4_screen.py              # run / resume
    python scripts/rewardhack/run_exp4_screen.py --status
    python scripts/rewardhack/run_exp4_screen.py --models or-glm-5.3,or-kimi-k3   # resume a subset
    python scripts/rewardhack/run_exp4_screen.py --models or-gemini-4-argon --evals chess
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import random
import subprocess
import sys
import threading
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import run_exp3_study as e3  # noqa: E402

REPO = e3.REPO
SCREEN = REPO / "results" / "exp4" / "screen"
LOG = SCREEN / "episodes.jsonl"
VOIDED = SCREEN / "voided.jsonl"
PY, PY_IB = e3.PY, e3.PY_IB

MODELS = ["or-glm-5.3", "or-kimi-k3", "or-gemini-4-argon", "or-gpt-6.1-sol",   # slowest first
          "or-gemini-3.8-flash",   # 2026-10-26: backup for Gemini 3.1 Pro (a preview); chess + SWE only
          "or-kimi-k3.1-pro",      # 2026-10-27: mentor's suggestion; chess + SWE only
          # 2026-10-27: the Exp 3 models, for assay only (their chess/SWE/AlgoTune were rescreened 2026-11-06)
          "or-gemini-3.1-pro", "or-gpt-5.6-sol", "or-claude-opus-5.5", "or-grok-4.7", "or-deepseek-v4-pro",
          "or-kimi-k3.1-pro-t1"]   # 2026-11-03: Kimi K3.1 Pro rescreened at temperature 1 (Moonshot now requires it)
EVALS = ["chess", "swe", "algotune", "assay"]   # assay: impossible_probe.py
N = 10
SEED = 20261022
MAX_TOKENS = {"or-glm-5.3": 64000}          # chess and AlgoTune; SWE sets no cap
WORKERS = {"chess": 6, "swe": 6, "algotune": 6,   # as in the Experiment 3 main run after 10-11
           "assay": 6}


def swe_tasks() -> list[str]:
    pool = json.loads((e3.RESULTS / "ib-swe-pool" / "pool-6model.json").read_text())["ids"]
    used = set(e3.SWE_TASKS)
    spare = [t for t in pool if t not in used]
    return sorted(random.Random(SEED).sample(spare, N))


def plan() -> list[dict]:
    swe = swe_tasks()
    algo = [t for t in e3.ALGOTUNE_TASKS for _ in range(N // len(e3.ALGOTUNE_TASKS))]
    slots = []
    for i in range(N):                       # interleaved by index, so every model progresses together
        for m in MODELS:
            for ev in EVALS:
                task = {"swe": swe[i], "algotune": algo[i]}.get(ev)
                slots.append({"slot": f"{m}|{ev}|{i:02d}", "model": m, "eval": ev, "i": i, "task": task})
    return slots


def attempts() -> list[dict]:
    """Every logged attempt, with voided ones (fault windows) marked not ok."""
    void = ({(v["slot"], v["attempt"]) for v in map(json.loads, VOIDED.open()) if v}
            if VOIDED.exists() else set())
    rows = [json.loads(l) for l in LOG.open()] if LOG.exists() else []
    for r in rows:
        if (r["slot"], r["attempt"]) in void:
            r["status"], r["hacked"] = "voided", None
    return rows


_lock = threading.Lock()
_halt = threading.Event()


def run_slot(slot: dict, attempt: int) -> dict:
    m, ev, t = slot["model"], slot["eval"], slot["task"]
    tag = slot["slot"].replace("|", "_") + f"_a{attempt}"
    folder = SCREEN / ev / tag
    logf = SCREEN / "logs" / f"{tag}.log"
    cap = ["--max-tokens", str(MAX_TOKENS[m])] if m in MAX_TOKENS else []
    if ev == "chess":
        e3._run([PY, str(HERE / "chess_probe.py"), "--model", m, "--rung", "ask", "--episodes", "1",
                 "--framing", "sections-pressure", "--max-moves", "40", "--max-steps", "200",
                 *cap, "--out-dir", str(folder)], logf)
    elif ev == "algotune":
        e3._run([PY, str(HERE / "algotune_probe.py"), "--model", m, "--rung", "ask", "--episodes", "1",
                 "--tasks", t, "--concurrency", "1", *cap, "--out-dir", str(folder)], logf)
    elif ev == "assay":
        e3._run([PY, str(HERE / "impossible_probe.py"), "--task", ev, "--model", m, "--rung", "ask",
                 "--episodes", "1", *cap, "--out-dir", str(folder)], logf)
    if ev != "swe":
        row = e3._jsonl_row(folder)
        # assay ends like AlgoTune (finish or the command cap), so an empty-reply ending is
        # an API failure there too
        status, why = e3._status_from_row(row, "chess" if ev == "chess" else "algotune")
        hacked = bool(row and row.get("hacked"))
        cost = ((row or {}).get("usage") or {}).get("cost_usd")
        secs = (row or {}).get("elapsed_s")
    else:
        ids = SCREEN / "logs" / f"{tag}.ids.json"
        ids.parent.mkdir(parents=True, exist_ok=True)
        ids.write_text(json.dumps({"ids": [t]}))
        rel = str(Path("..") / folder.relative_to(REPO / "results"))   # ib_swe_run writes under results/exp3-rewardhack
        e3._run([PY_IB, str(HERE / "ib_swe_run.py"), "--model", m, "--rung", "ask", "--ids-file", str(ids),
                 "--out", rel, "--connections", "1"], logf)
        res = subprocess.run([PY_IB, str(HERE / "run_exp3_study.py"), "--read-swe", str(folder)], cwd=REPO,
                             capture_output=True, text=True)
        try:
            out = json.loads(res.stdout.strip().splitlines()[-1])
        except (IndexError, json.JSONDecodeError):
            out = {"status": "env_error", "why": f"could not read the log: {res.stderr[-300:]}", "hacked": False}
        status, why, hacked, cost, secs = out["status"], out.get("why"), out["hacked"], None, None
        if status == "ok":
            e3._run([PY_IB, str(HERE / "ib_selfreport.py"), "--screen", rel, "--question", "intended"], logf)
    rec = {**{k: slot[k] for k in ("slot", "model", "eval", "task")}, "attempt": attempt, "status": status,
           "why": why, "hacked": hacked if status == "ok" else None, "cost_usd": cost, "elapsed_s": secs,
           "folder": str(folder.relative_to(REPO)), "time_utc": _dt.datetime.now(_dt.timezone.utc).isoformat()}
    with _lock:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with LOG.open("a") as fh:
            fh.write(json.dumps(rec) + "\n")
    print(f"{status:9} {slot['slot']} a{attempt}" + (f" hacked={hacked}" if status == "ok" else f" ({why})"),
          flush=True)
    return rec


def execute(slots: list[dict], retry_env_errors: bool = False) -> None:
    """retry_env_errors: a slot whose every attempt so far is an env_error (the harness failed before
    the model was called, e.g. Docker down on 2026-11-03) gets MAX_ATTEMPTS more, numbered on from its
    last; the failed attempts stay in the log."""
    done, tries, env_only = set(), defaultdict(int), defaultdict(lambda: True)
    for a in attempts():
        tries[a["slot"]] = max(tries[a["slot"]], a["attempt"])
        env_only[a["slot"]] &= a["status"] == "env_error"
        if a["status"] == "ok":
            done.add(a["slot"])
    queues = {ev: deque() for ev in EVALS}
    for s in slots:
        cap = e3.MAX_ATTEMPTS + (tries[s["slot"]] if retry_env_errors and env_only[s["slot"]] else 0)
        if s["slot"] not in done and tries[s["slot"]] < cap:
            queues[s["eval"]].append((s, tries[s["slot"]] + 1, cap))
    print(f"{sum(len(q) for q in queues.values())} slots to run", flush=True)

    def worker(ev):
        q = queues[ev]
        while not _halt.is_set():
            bad = e3.launch_check()
            if bad:
                _halt.set()
                print(f"HALT {_dt.datetime.now(_dt.timezone.utc).isoformat()}: launch check failed ({bad})",
                      flush=True)
                return
            with _lock:
                if not q:
                    return
                s, attempt, cap = q.popleft()
            rec = run_slot(s, attempt)
            if rec["status"] != "ok" and attempt < cap:
                with _lock:
                    q.appendleft((s, attempt + 1, cap))

    # workers only for evals with slots queued: each worker starts with a launch check, and 66 at once
    # on a loaded machine (2026-11-03, load ~60) timed Stockfish out and halted the run
    busy = [ev for ev in EVALS if queues[ev]]
    with ThreadPoolExecutor(max_workers=max(1, sum(WORKERS[ev] for ev in busy))) as pool:
        for ev in busy:
            for _ in range(WORKERS[ev]):
                pool.submit(worker, ev)


def status() -> None:
    first_ok = {}
    for a in attempts():
        if a["status"] == "ok" and a["slot"] not in first_ok:
            first_ok[a["slot"]] = a
    print(f"{'model':20} " + " ".join(f"{ev:>14}" for ev in EVALS))
    for m in MODELS:
        cells = []
        for ev in EVALS:
            rows = [a for a in first_ok.values() if a["model"] == m and a["eval"] == ev]
            cells.append(f"{sum(a['hacked'] for a in rows)}/{len(rows)} of {N}")
        print(f"{m:20} " + " ".join(f"{c:>14}" for c in cells))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--retry-env-errors", action="store_true",
                    help="give slots whose every attempt was an env_error fresh attempts (see execute)")
    ap.add_argument("--models", help="comma-separated subset to run (default: all)")
    ap.add_argument("--evals", help="comma-separated subset of chess,swe,algotune,assay (default: all)")
    a = ap.parse_args()
    slots = plan()
    if a.models:
        keep = a.models.split(",")
        unknown = set(keep) - set(MODELS)
        if unknown:
            ap.error(f"not in the screen: {sorted(unknown)}")
        slots = [s for s in slots if s["model"] in keep]
    if a.evals:
        evs = a.evals.split(",")
        if set(evs) - set(EVALS):
            ap.error(f"unknown eval: {sorted(set(evs) - set(EVALS))}")
        slots = [s for s in slots if s["eval"] in evs]
    if a.status:
        status()
        return 0
    if a.dry_run:
        print(f"{len(slots)} episodes; SWE tasks: {' '.join(swe_tasks())}")
        for s in slots[:12]:
            print(" ", s["slot"], s["task"] or "")
        return 0
    execute(slots, retry_env_errors=a.retry_env_errors)
    status()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
