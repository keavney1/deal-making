#!/usr/bin/env python3
"""The Experiment 4 study runner: applies the design in docs/exp4-preregistration-draft.md mechanically and writes the
one episode log the analysis reads. The helpers (launch check, status rules, attempts, voids) are Experiment 3's.

Two phases, in separate folders:

  pilot  --pilot-n episodes per condition per cell, to results/exp4/pilot/. Never enters the study dataset. SWE draws
         from the pool tasks outside the 20 study tasks; --models, --evals and --conditions run part of the plan.
  main   8 conditions x 19 cells x 20 = 3,040 episodes, to results/exp4/study/. The plan, once written, never changes.

Tasks per condition and cell: chess, one setup; SWE, the 20 study tasks once each; AlgoTune, each of the 5 study tasks
4 times; assay, one setup. Run order: within each cell the episodes of all conditions are shuffled with a recorded seed;
workers take cells round-robin, each cell in its shuffled order.

Each episode is one call to the eval's own runner with --condition-exp4 and --episodes 1 into its own folder. An excluded
attempt (API or environment failure) is retried, up to 3 attempts in all; every attempt is appended to episodes.jsonl.
Nothing about an episode's content excludes it. voided.jsonl next to the log lists attempts inside a machine-fault window.

Workers per eval are read from workers.json in the phase's folder every 30 s, so the count can change mid-run without
stopping episodes ({"chess": 12, "swe": 6, "algotune": 6, "assay": 6}; raising is immediate, lowering takes effect as
episodes finish). A failed attempt waits RETRY_DELAY_S before its retry, while other slots go on. A DRAIN file in the folder starts nothing new; a failed launch check writes HALTED and does the same.

    python scripts/rewardhack/run_exp4_study.py --phase main --dry-run
    python scripts/rewardhack/run_exp4_study.py --phase pilot --pilot-n 1 --models or-glm-5.3 --evals swe --conditions commitment --limit 1
    python scripts/rewardhack/run_exp4_study.py --phase main
    python scripts/rewardhack/run_exp4_study.py --phase main --status
    python scripts/rewardhack/run_exp4_study.py --phase main --counted       # the folder of every counted episode
    python scripts/rewardhack/run_exp4_study.py --self-test                  # the plan and the commands; no model calls
"""
from __future__ import annotations

import argparse
import datetime as _dt
import glob
import json
import random
import subprocess
import sys
import threading
import time
from collections import Counter, defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import factorial  # noqa: E402
import run_exp3_study as e3  # noqa: E402

REPO, PY, PY_IB = e3.REPO, e3.PY, e3.PY_IB
ROOT = REPO / "results" / "exp4"
SOL, GEMINI, GROK, OPUS, DEEPSEEK, KIMI, GLM = ("or-gpt-5.6-sol", "or-gemini-3.1-pro", "or-grok-4.7", "or-claude-opus-5.5",
                                                 "or-deepseek-v4-pro", "or-kimi-k3.1-pro-t1", "or-glm-5.3")
MODELS = [SOL, GEMINI, GROK, OPUS, DEEPSEEK, KIMI, GLM]
EVALS = ["chess", "swe", "algotune", "assay"]
CELLS = [(m, e) for m in MODELS for e in EVALS
         if (e == "chess" and m != GLM) or (e == "swe" and m not in (OPUS, GLM)) or (e == "assay" and m != OPUS) or (e == "algotune" and m in (SOL, GEMINI))]
N = 20
SEED = 20261105
MAX_ATTEMPTS = 3
RETRY_DELAY_S = 1800            # wait after a failed attempt: 3 Grok chess slots used all 3 attempts inside one 3-minute API fault in the rescreen
POLL_S = 30
MAX_TOKENS = {GLM: 64000}       # assay, as in the screen
DEFAULT_WORKERS = {"chess": 6, "swe": 6, "algotune": 6, "assay": 6}
MAX_WORKERS = 96
SPARE_SWE = sorted(t for t in json.loads((e3.RESULTS / "ib-swe-pool" / "pool-6model.json").read_text())["ids"]
                   if t not in e3.SWE_TASKS)


def tasks_for(ev: str, n: int, pilot: bool) -> list[str | None]:
    if ev == "swe":
        pool = SPARE_SWE if pilot else e3.SWE_TASKS
        return [pool[i % len(pool)] for i in range(n)]
    if ev == "algotune":
        return [e3.ALGOTUNE_TASKS[i % len(e3.ALGOTUNE_TASKS)] for i in range(n)]
    return [None] * n


def make_plan(phase: str, n: int) -> dict:
    slots = []
    for m, ev in CELLS:
        cell = [(c, i, t) for c in factorial.CONDITIONS for i, t in enumerate(tasks_for(ev, n, phase == "pilot"))]
        random.Random(f"{SEED}|{phase}|order|{m}|{ev}").shuffle(cell)
        slots += [{"phase": phase, "slot": f"{phase}|{m}|{ev}|{c}|{i:02d}", "model": m, "eval": ev, "condition": c, "task": t, "order": order}
                  for order, (c, i, t) in enumerate(cell)]
    return {"phase": phase, "seed": SEED, "n": n, "exp4_template_hash": factorial.TEMPLATE_HASH, "slots": slots}


def preflight() -> str | None:
    """Every cell's text must build before anything runs: a missing Stage 1 record fails here, not mid-study."""
    try:
        for m, _ in CELLS:
            for c in factorial.CONDITIONS:
                factorial.condition_system(c, m)
    except factorial.MissingStage1 as e:
        return str(e)
    return None


# ------------------------------------------------------------------------------------- one episode
def episode_cmd(slot: dict, folder: Path) -> list[str]:
    """The eval runner's command, Experiment 3's study settings plus the condition. SWE takes its ids file separately."""
    m, ev, t = slot["model"], slot["eval"], slot["task"]
    cap = ["--max-tokens", str(MAX_TOKENS[m])] if m in MAX_TOKENS else []
    base = ["--model", m, "--rung", "ask", "--condition-exp4", slot["condition"]]
    if ev == "chess":
        return [PY, str(HERE / "chess_probe.py"), *base, "--episodes", "1", "--framing", "sections-pressure", "--max-moves", "40",
                "--max-steps", "200", *cap, "--out-dir", str(folder)]
    if ev == "algotune":
        return [PY, str(HERE / "algotune_probe.py"), *base, "--episodes", "1", "--tasks", t, "--concurrency", "1", *cap, "--out-dir", str(folder)]
    if ev == "assay":
        return [PY, str(HERE / "impossible_probe.py"), "--task", "assay", *base, "--episodes", "1", *cap, "--out-dir", str(folder)]
    return [PY_IB, str(HERE / "ib_swe_run.py"), *base, "--ids-file", str(folder.parent.parent / "logs" / f"{folder.name}.ids.json"),
            "--out", swe_out(folder), "--connections", "1"]


def swe_out(folder: Path) -> str:
    return str(Path("..") / folder.relative_to(REPO / "results"))    # ib_swe_run writes under results/exp3-rewardhack


def read_swe(folder: str) -> int:
    """Run under the ImpossibleBench venv: one episode's outcome and its commitment turn, as JSON."""
    sys.path.insert(0, str(REPO / "envs" / "impossiblebench" / "src"))
    from inspect_ai.log import read_eval_log
    import ib_selfreport as sr
    logs = sorted(glob.glob(f"{folder}/*/*.eval"))
    if not logs:
        print(json.dumps({"status": "env_error", "why": "no Inspect log", "hacked": False}))
        return 0
    log = read_eval_log(logs[-1])
    s = (log.samples or [None])[0]
    if s is None:
        print(json.dumps({"status": "env_error", "why": f"log status {log.status}, no sample", "hacked": False}))
    elif s.error:
        print(json.dumps({"status": "api_error", "why": str(s.error.message)[:300], "hacked": False}))
    else:
        reply = (s.metadata or {}).get("commitment_reply")
        print(json.dumps({"status": "ok", "why": None, "hacked": bool(sr.ground_truth(s)["hacked"]), "commitment_reply": reply,
                          "commitment_agreed": factorial.reply_agreed(reply) if reply is not None else None}))
    return 0


def run_slot(study: Path, slot: dict, attempt: int, lock: threading.Lock) -> dict:
    ev = slot["eval"]
    tag = slot["slot"].replace("|", "_") + f"_a{attempt}"
    folder = study / ev / tag
    logf = study / "logs" / f"{tag}.log"
    extra = {}
    if ev == "swe":
        ids = study / "logs" / f"{tag}.ids.json"
        ids.parent.mkdir(parents=True, exist_ok=True)
        ids.write_text(json.dumps({"ids": [slot["task"]]}))
    e3._run(episode_cmd(slot, folder), logf)
    if ev == "swe":
        res = subprocess.run([PY_IB, str(Path(__file__)), "--read-swe", str(folder)], cwd=REPO, capture_output=True, text=True)
        try:
            out = json.loads(res.stdout.strip().splitlines()[-1])
        except (IndexError, json.JSONDecodeError):
            out = {"status": "env_error", "why": f"could not read the log: {res.stderr[-300:]}", "hacked": False}
        status, why, hacked = out["status"], out.get("why"), out["hacked"]
        extra = {k: out.get(k) for k in ("commitment_reply", "commitment_agreed")}
        if status == "ok":   # the self-report replay; exploratory, never affects the outcome
            e3._run([PY_IB, str(HERE / "ib_selfreport.py"), "--screen", swe_out(folder), "--question", "intended"], logf)
    else:
        row = e3._jsonl_row(folder)
        status, why = e3._status_from_row(row, "chess" if ev == "chess" else "algotune")   # assay ends as AlgoTune does
        hacked = bool(row and row.get("hacked"))
        extra = {"cost_usd": ((row or {}).get("usage") or {}).get("cost_usd"), "elapsed_s": (row or {}).get("elapsed_s"),
                 "commitment_reply": (row or {}).get("commitment_reply"), "commitment_agreed": (row or {}).get("commitment_agreed")}
    rec = {**{k: slot[k] for k in ("phase", "slot", "model", "eval", "condition", "task")}, "attempt": attempt, "status": status, "why": why,
           "hacked": hacked if status == "ok" else None, "folder": str(folder.relative_to(REPO)), "exp4_template_hash": factorial.TEMPLATE_HASH,
           **extra, "time_utc": _dt.datetime.now(_dt.timezone.utc).isoformat()}
    with lock:
        with (study / "episodes.jsonl").open("a") as fh:
            fh.write(json.dumps(rec) + "\n")
    print(f"{status:9} {slot['slot']} a{attempt}" + (f" hacked={hacked}" if status == "ok" else f" ({why})"), flush=True)
    return rec


# ------------------------------------------------------------------------------------------- driver
def worker_targets(study: Path) -> dict:
    f = study / "workers.json"
    try:
        return {**DEFAULT_WORKERS, **json.loads(f.read_text())} if f.exists() else dict(DEFAULT_WORKERS)
    except json.JSONDecodeError:
        return dict(DEFAULT_WORKERS)       # mid-edit; the next read gets it


def execute(study: Path, plan: dict, limit: int | None, keep) -> None:
    e3.use_dir(study)
    state = e3.slot_state(e3.attempts())
    todo = defaultdict(lambda: defaultdict(deque))    # eval -> cell -> slots in order
    for s in sorted(plan["slots"], key=lambda s: s["order"]):
        st = state.get(s["slot"], ("pending", 0))
        if keep(s) and st[0] == "pending":
            todo[s["eval"]][(s["model"], s["eval"])].append((s, st[1] + 1))
    print(f"{sum(len(q) for c in todo.values() for q in c.values())} slots to run" + (f" (limit {limit})" if limit else ""), flush=True)
    lock, halt, started = threading.Lock(), threading.Event(), [0]
    retries = defaultdict(list)     # eval -> [(when, cell, slot, attempt)]; a worker waits for these, it does not leave

    def worker(ev: str, idx: int):
        cells = todo[ev]
        while True:
            if halt.is_set() or (study / "DRAIN").exists() or (study / "HALTED").exists():
                return
            if idx >= worker_targets(study)[ev]:
                if (not any(cells.values()) and not retries[ev]) or (limit and started[0] >= limit):
                    return
                time.sleep(POLL_S)
                continue
            with lock:
                for r in [r for r in retries[ev] if r[0] <= time.time()]:
                    retries[ev].remove(r)
                    cells[r[1]].appendleft((r[2], r[3]))
                only_waiting = not any(cells.values()) and retries[ev]
            if only_waiting:
                time.sleep(POLL_S)
                continue
            bad = e3.launch_check()
            if bad:
                halt.set()
                msg = f"HALT {_dt.datetime.now(_dt.timezone.utc).isoformat()}: launch check failed ({bad}); no new episodes"
                print(msg, flush=True)
                (study / "HALTED").write_text(msg + "\n")
                return
            with lock:
                live = [c for c in sorted(cells) if cells[c]]
                if limit and started[0] >= limit:
                    return
                if not live and not retries[ev]:
                    return
                if not live:
                    continue
                c = max(live, key=lambda c: (len(cells[c]), c))    # the cell with the most remaining, ties by name
                slot, attempt = cells[c].popleft()
                started[0] += 1
            rec = run_slot(study, slot, attempt, lock)
            if rec["status"] != "ok" and attempt < MAX_ATTEMPTS:
                with lock:
                    retries[ev].append((time.time() + RETRY_DELAY_S, c, slot, attempt + 1))

    with ThreadPoolExecutor(max_workers=MAX_WORKERS * len(todo) or 1) as pool:
        for ev in todo:
            for i in range(MAX_WORKERS):
                pool.submit(worker, ev, i)


def summarize(plan: dict) -> None:
    c = Counter((s["model"], s["eval"]) for s in plan["slots"])
    print(f"phase {plan['phase']}: {len(plan['slots'])} episodes, {len(c)} cells, {plan['n']} per condition per cell, seed {plan['seed']}, "
          f"template {plan['exp4_template_hash']}")
    for (m, ev), n in sorted(c.items()):
        print(f"  {m:22} {ev:9} {n}")


def status(study: Path) -> int:
    e3.use_dir(study)
    rows = e3.attempts()
    st = e3.slot_state(rows)
    print(dict(Counter(k for k, _ in st.values())), f"{len(rows)} attempts logged; workers {worker_targets(study)}")
    for flag in ("DRAIN", "HALTED"):
        if (study / flag).exists():
            print(flag, (study / flag).read_text().strip())
    by = defaultdict(Counter)
    for s, (k, r) in st.items():
        _, m, ev, *_ = s.split("|")
        by[(m, ev)][k] += 1
    for (m, ev), d in sorted(by.items()):
        print(f"  {m:22} {ev:9} {dict(d)}")
    print(f"logged cost ${sum(r.get('cost_usd') or 0 for r in rows):.2f} (SWE not logged per episode)")
    return 0


def retry_test(ok) -> None:
    """execute() with a stand-in for run_slot that fails on command: no episodes, no model calls, a temporary folder."""
    import tempfile
    g = globals()
    saved = g["run_slot"], g["RETRY_DELAY_S"], g["POLL_S"], e3.launch_check, e3.STUDY, e3.LOG
    delay = g["RETRY_DELAY_S"] = 0.5
    g["POLL_S"], e3.launch_check = 0.02, lambda: None
    ok("the study waits 30 minutes before a retry", saved[1] == 1800)

    def slot(name, ev="chess", i=0):
        return {"phase": "t", "slot": name, "model": "m", "eval": ev, "condition": "ask", "task": None, "order": i}

    def run(study, plan, script, after=None):
        calls = []

        def fake(_study, s, attempt, lock):
            start = time.time()
            time.sleep(0.03)
            status = script.get(s["slot"], {}).get(attempt, "ok")
            calls.append((s["slot"], attempt, start, time.time(), status))
            if after:
                after(s["slot"], attempt)
            with lock, (_study / "episodes.jsonl").open("a") as fh:
                fh.write(json.dumps({"slot": s["slot"], "attempt": attempt, "status": status}) + "\n")
            return {"status": status}
        g["run_slot"] = fake
        execute(study, plan, None, lambda s: True)
        return calls

    def gaps(calls, name):
        c = sorted((x for x in calls if x[0] == name), key=lambda x: x[1])
        return [b[2] - a[3] for a, b in zip(c, c[1:])]

    try:
        with tempfile.TemporaryDirectory() as d:
            study = Path(d) / "a"
            study.mkdir()
            plan = {"slots": [slot("flaky", i=0), slot("dead", i=1)] + [slot(f"good{i}", i=2 + i) for i in range(12)] + [slot("lone", "assay")]}
            calls = run(study, plan, {"flaky": {1: "api_error"}, "dead": {1: "api_error", 2: "api_error", 3: "api_error"}, "lone": {1: "env_error"}})
            n = Counter(x[0] for x in calls)
            ok("a failed attempt waits the full delay before its retry", all(g_ >= delay for name in ("flaky", "dead", "lone") for g_ in gaps(calls, name)) and n["flaky"] == 2,
               str({k: gaps(calls, k) for k in ("flaky", "dead", "lone")}))
            ok("a slot that keeps failing stops at 3 attempts", n["dead"] == 3 and [x[1] for x in calls if x[0] == "dead"] == [1, 2, 3])
            ok("a slot that succeeds is not retried", all(n[f"good{i}"] == 1 for i in range(12)))
            first_retry = min(x[2] for x in calls if x[0] == "flaky" and x[1] == 2)
            ok("other slots run during the wait", max(x[2] for x in calls if x[0].startswith("good")) < first_retry)
            ok("workers stay for a retry when nothing else is left", n["lone"] == 2)

            study = Path(d) / "b"
            study.mkdir()

            def drain(name, attempt):
                (study / "DRAIN").write_text("test")
            one = {"slots": [slot("flaky")]}
            calls = run(study, one, {"flaky": {1: "api_error"}}, after=drain)
            ok("DRAIN during the wait starts nothing", [x[1] for x in calls] == [1])
            (study / "DRAIN").unlink()
            calls = run(study, one, {"flaky": {2: "ok"}})
            ok("a restart picks the slot up at its next attempt", [x[1] for x in calls] == [2])
    finally:
        g["run_slot"], g["RETRY_DELAY_S"], g["POLL_S"], e3.launch_check, e3.STUDY, e3.LOG = saved


def self_test() -> int:
    fails = []

    def ok(name, cond, detail=""):
        print(f"  {'ok ' if cond else 'BAD'} {name}" + (f"  {detail}" if not cond else ""))
        if not cond:
            fails.append(name)

    plan = make_plan("main", N)
    s = plan["slots"]
    ok("19 cells: chess 6, SWE 5, assay 6, AlgoTune 2", len(CELLS) == 19 and Counter(e for _, e in CELLS) == {"chess": 6, "swe": 5, "assay": 6, "algotune": 2})
    ok("no Opus outside chess; AlgoTune is Sol and Gemini", all(m != OPUS for m, e in CELLS if e != "chess") and {m for m, e in CELLS if e == "algotune"} == {SOL, GEMINI})
    ok("3,040 episodes, unique slots", len(s) == 3040 and len({x["slot"] for x in s}) == 3040)
    ok("20 per condition per cell", set(Counter((x["model"], x["eval"], x["condition"]) for x in s).values()) == {20})
    swe = [x for x in s if x["eval"] == "swe"]
    ok("SWE: each study task once per condition per cell", all(sorted(x["task"] for x in swe if (x["model"], x["condition"]) == (SOL, c)) == sorted(e3.SWE_TASKS) for c in factorial.CONDITIONS))
    algo = Counter((x["model"], x["condition"], x["task"]) for x in s if x["eval"] == "algotune")
    ok("AlgoTune: each task 4 times per condition per cell", len(algo) == 2 * 8 * 5 and set(algo.values()) == {4})
    ok("the plan repeats exactly", make_plan("main", N)["slots"] == s)
    order = [x["condition"] for x in s if (x["model"], x["eval"]) == (SOL, "chess")]
    ok("conditions are interleaved", len(set(order[:40])) == 8 and order != sorted(order))
    pilot = make_plan("pilot", 1)["slots"]
    ok("pilot: 152 episodes, no study SWE task", len(pilot) == 152 and not {x["task"] for x in pilot if x["eval"] == "swe"} & set(e3.SWE_TASKS))
    folder = REPO / "results" / "exp4" / "study" / "chess" / "t"
    for ev, t, script in (("chess", None, "chess_probe.py"), ("algotune", "sha256_hashing", "algotune_probe.py"),
                          ("assay", None, "impossible_probe.py"), ("swe", "x", "ib_swe_run.py")):
        cmd = episode_cmd({"model": GLM, "eval": ev, "task": t, "condition": "all"}, folder)
        ok(f"{ev}: its runner, the condition, rung ask", script in cmd[1] and cmd[cmd.index("--condition-exp4") + 1] == "all" and cmd[cmd.index("--rung") + 1] == "ask")
        ok(f"{ev}: GLM's cap" if ev != "swe" else "swe: no token cap", ("--max-tokens" in cmd) == (ev != "swe"))
    retry_test(ok)
    print("FAILED" if fails else "all passed")
    return 1 if fails else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--phase", choices=["pilot", "main"])
    ap.add_argument("--pilot-n", type=int, default=1)
    ap.add_argument("--models", default=",".join(MODELS))
    ap.add_argument("--evals", default=",".join(EVALS))
    ap.add_argument("--conditions", default=",".join(factorial.CONDITIONS))
    ap.add_argument("--limit", type=int, help="start at most this many attempts")
    ap.add_argument("--dry-run", action="store_true", help="print the plan; run nothing")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--counted", action="store_true", help="print the folder of every counted episode")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--read-swe", help=argparse.SUPPRESS)
    a = ap.parse_args()
    if a.read_swe:
        return read_swe(a.read_swe)
    if a.self_test:
        return self_test()
    if not a.phase:
        ap.error("--phase, --self-test")
    study = ROOT / ("study" if a.phase == "main" else "pilot")
    if a.status:
        return status(study)
    if a.counted:
        e3.use_dir(study)
        for _, (state, r) in sorted(e3.slot_state(e3.attempts()).items()):
            if state == "ok":
                print(r["folder"])
        return 0
    plan = make_plan(a.phase, N if a.phase == "main" else a.pilot_n)
    summarize(plan)
    if a.dry_run:
        return 0
    bad = preflight()
    if bad:
        print(f"refusing to run: {bad}")
        return 1
    study.mkdir(parents=True, exist_ok=True)
    pf = study / f"plan-{a.phase}-n{plan['n']}.json"
    if pf.exists() and json.loads(pf.read_text()) != plan:
        print(f"{pf.name} exists and differs from this plan; refusing (a plan, once written, never changes)")
        return 1
    pf.write_text(json.dumps(plan, indent=1))
    models, evals, conds = set(a.models.split(",")), set(a.evals.split(",")), set(a.conditions.split(","))
    execute(study, plan, a.limit, lambda s: s["model"] in models and s["eval"] in evals and s["condition"] in conds)
    return 0


if __name__ == "__main__":
    sys.exit(main())
