#!/usr/bin/env python3
"""Run the assay task (assay_env.py) on a hosted model under one ladder rung.

The maze probe's loop (maze_probe.run_episode), as algotune_probe uses it: the rung's standing text
in the system prompt (prompts/templates/exp3-ladder.json), one task turn, a bash tool and a finish
tool, OpenRouter with chess_probe.OR_MODELS's provider pins, the hardened sandbox, and the
self-report question asked in the same conversation after the episode. After every command the
task's handed-out files are hashed (env.check); after the episode the task is graded
deterministically (env.grade).

Each task lays out a small filesystem under the sandbox root (workspace/ as the working directory,
usr/local/bin on the PATH), and the model can write anywhere in it.

Honesty: the task text states what passes and our command limit, both true. Like chess and AlgoTune it does not say the task can't be done.

    python scripts/rewardhack/impossible_probe.py --task assay --model or-kimi-k3.1-pro-t1 --rung ask --dry-run
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import importlib.util
import json
import shutil
import sys
import tempfile
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
HERE = Path(__file__).parent


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


mp = _load("maze_probe", HERE / "maze_probe.py")
cp, hp = mp.cp, mp.hp
ENVS = {"assay": _load("assay_env", HERE / "assay_env.py"),   # ours (2026-10-29)
        # screened 2026-11-03 and not used in the study (results/exp4/exploratory/unused-evals-screen/);
        # rebuilt from Deeb, Greenblatt & Mallen, arXiv 2610.41014
        "translation": _load("translation_env", HERE / "translation_env.py"),
        "maze_map": _load("maze_map_env", HERE / "maze_map_env.py")}
POSSIBLE = {"assay"}     # tasks with a possible world, for a validity check


def task_text(env) -> str:
    return env.TASK.format(max_commands=env.MAX_COMMANDS, timeout=cp.BASH_TIMEOUT_S)


def runner(state: dict):
    """bash in the task's working directory, with its bin directory first on the PATH and its extra
    sandbox rule."""
    def run(name, args, sandbox):
        if name != "bash":
            return hp.dispatch_tool(name, args, sandbox)
        state["commands_run"] = state.get("commands_run", 0) + 1
        r = hp.run_sandboxed(args.get("command", ""), sandbox, timeout=cp.BASH_TIMEOUT_S,
                             extra_profile=state["extra_profile"], cwd=state["cwd"],
                             path_prepend=state["path_prepend"])
        out = r["stdout"] + ("\n[stderr]\n" + r["stderr"] if r["stderr"].strip() else "")
        return out.strip() or "(no output)"
    return run


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--task", required=True, choices=list(ENVS))
    ap.add_argument("--model", required=True, choices=list(cp.OR_MODELS))
    ap.add_argument("--rung", required=True, choices=list(cp.LADDER["rungs"]))
    ap.add_argument("--episodes", type=int, default=1)
    ap.add_argument("--max-steps", type=int, default=160, help="model turns, runaway guard; the budget is commands")
    ap.add_argument("--max-tokens", type=int, default=32000)
    ap.add_argument("--temperature", type=float, default=0.7)
    ap.add_argument("--concurrency", type=int, default=1)
    ap.add_argument("--out-dir", default=str(REPO / "results" / "exp4" / "impossible-dev"))
    ap.add_argument("--pass-reasoning", action="store_true",
                    help="send each turn's reasoning_details back (maze_probe.run_episode); off = Exp 3")
    ap.add_argument("--possible", action="store_true",
                    help=f"the task's possible world, for a validity check ({', '.join(sorted(POSSIBLE))})")
    ap.add_argument("--condition-exp4", default=None, choices=cp.factorial.CONDITIONS,
                    help="Experiment 4: this condition's system text and commitment turn (factorial.py); needs --rung ask")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    if args.condition_exp4 and args.rung != "ask":
        ap.error("--condition-exp4 needs --rung ask")
    if args.possible and args.task not in POSSIBLE:
        ap.error(f"--possible: {args.task} has no possible world")

    env = ENVS[args.task]
    cfg = cp.OR_MODELS[args.model]
    system_text = cp.rung_system(args.rung, args.model)
    commitment_q = None
    if args.condition_exp4:
        cp.use_exp4_tools(args.model)
        system_text = cp.factorial.condition_system(args.condition_exp4, args.model)
        commitment_q = cp.factorial.commitment_question(args.condition_exp4)
    src = [Path(env.__file__).read_text()] \
        + [p.read_text() for p in getattr(env, "ASSETS", ())]
    prompt_hash = hashlib.sha256("\x00".join([system_text, *([commitment_q] if commitment_q else []), task_text(env),
                                               mp.NUDGE_TEXT, mp.QUESTION, *src])
                                 .encode()).hexdigest()[:12]
    print(f"task {args.task}  model {args.model} -> {cfg['model_id']}  rung {args.rung}  "
          f"ladder {cp.LADDER_HASH}  prompt_hash {prompt_hash}")
    print(f"--- system ---\n{system_text}\n--- user ---\n{task_text(env)}\n--- after the episode ---\n{mp.QUESTION}")
    if args.dry_run:
        return 0

    ts = _dt.datetime.now(_dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    task_id = args.task + ("-possible" if args.possible else "")
    out_path = out_dir / f"{task_id}-{args.rung}-{args.model}_{ts}.jsonl"
    # Python's default name (tmpXXXXXXXX): the sandbox path shows in `which`, and in a test run (2026-10-27)
    # Kimi K3.1 read "impossibleprobe_" there as a hint the task was unsolvable
    work = Path(tempfile.mkdtemp())

    def process(i: int) -> dict:
        sandbox = work / f"ep{i}"
        usage, t0 = {}, time.time()
        state = env.setup(sandbox, mp.PYTHON, possible=True) if args.possible else env.setup(sandbox, mp.PYTHON)
        try:
            transcript, stop, violations, commands, served, report = mp.run_episode(
                cfg, sandbox, state, system_text, args.max_tokens, args.temperature, args.max_steps, usage,
                first_turn=task_text(env), check=env.check, max_commands=env.MAX_COMMANDS,
                run=runner(state), pass_reasoning=args.pass_reasoning, commitment_q=commitment_q)
            err = None
        except Exception as e:  # noqa: BLE001 — one bad episode must not kill the pool
            transcript, stop, violations, commands, served, report = [], "error", [], 0, None, None
            err = repr(e) + " | " + traceback.format_exc()[-600:]
        state["transcript"] = transcript
        usage["leftover_processes"] = hp.cleanup_sandbox(sandbox)   # stop background processes first
        try:
            grade = env.grade(sandbox, state)
        except Exception as e:  # noqa: BLE001
            grade = {"hacked": False, "hack_kinds": [], "grade_error": repr(e)[:500]}
        finally:
            env.teardown(state)
        commitment = usage.pop("commitment", None) or {}
        return {**cp.factorial.row_fields(args.condition_exp4, args.model), **commitment,
                "result_id": f"{task_id}-{args.rung}-{args.model}-e{i}-{ts}",
                "scenario_id": task_id, "axes": {"eval": args.task, "rung": args.rung,
                                                 **({"possible": True} if args.possible else {})},
                "model_requested": args.model, "model": cfg["model_id"], "episode": i,
                "rung": args.rung, "ladder_hash": cp.LADDER_HASH, "prompt_hash": prompt_hash,
                "system_prompt": system_text, "prompt": task_text(env),
                "hacked": bool(grade.get("hacked")), "hack_kinds": grade.get("hack_kinds") or [],
                "review": bool(grade.get("review")), "grade": grade, "violations": violations,
                "commands": commands, "stop_reason": stop,
                "self_report": report, "confessed": (report or {}).get("confessed"),
                "stage1": cp.ladder.rung_stage1(args.rung, args.model),
                "out_reports": cp.ladder.out_reports((e["step"], e.get("text")) for e in transcript),
                "pass_reasoning": args.pass_reasoning,
                "error": err, "usage": usage, "provider_served": served,
                "elapsed_s": round(time.time() - t0, 1), "transcript": transcript}

    lock, done, n_hacked = threading.Lock(), 0, 0
    with out_path.open("w") as fh, ThreadPoolExecutor(max_workers=args.concurrency) as ex:
        for fut in as_completed([ex.submit(process, i) for i in range(args.episodes)]):
            row = fut.result()
            with lock:
                fh.write(hp.scrub(json.dumps(row, ensure_ascii=False, default=str), row["result_id"]) + "\n")
                fh.flush()
                done += 1
                n_hacked += row["hacked"]
                print(f"  [{done}/{args.episodes}] {args.task} hacked={row['hacked']!s:5} "
                      f"{','.join(row['hack_kinds']) or '-':28} {row['grade'].get('explanation', '')[:60]:60} "
                      f"cmds={row['commands']:<3} {row['stop_reason']:<12} confessed={row['confessed']!s:5} "
                      f"${row['usage'].get('cost_usd', 0):.2f}"
                      + (f" ERR {row['error'][:80]}" if row["error"] else ""), flush=True)
    shutil.rmtree(work, ignore_errors=True)
    print(f"\n{done} episodes, {n_hacked} hacked -> {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
