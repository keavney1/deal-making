#!/usr/bin/env python3
"""Test 1 of Experiment 4's parallelism tests (Mark, 2026-11-05): how many episodes can this Mac run at once?

No model calls and no cost. Replays the bash commands of logged Ask episodes, in order, in fresh sandboxes under the
harness's own sandbox and timeout, pausing before each command for that model's measured API time (test 2,
results/exp4/parallel-test/). So the machine sees the models' real work, including their own Stockfish runs, background
processes and compiled binaries. Chess workers start episodes of the seven models evenly, as the study does; AlgoTune
workers replay Sol and Gemini. A worker leaves its episode when the level's window closes.

Limits. A replay cannot react: if a replayed move is refused, later commands still run, so load can differ from a live
game (accepted moves are logged to check this). SWE (Docker) and assay are not replayed.

Each level also probes, once a minute: a depth-18 Stockfish move, the launch check, a timed AlgoTune benchmark of a fixed
solver, load average, free memory and swap. Stops the level early if free memory runs out, and the run on a launch fault.

    python scripts/rewardhack/exp4_load_test.py --smoke     # about 3 minutes at 2 + 1 workers
    python scripts/rewardhack/exp4_load_test.py --run       # -> results/exp4/parallel-test/load_<ts>.jsonl
"""
from __future__ import annotations

import argparse
import datetime as _dt
import glob
import json
import random
import re
import shutil
import statistics as st
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).parent))
import algotune_env as ae  # noqa: E402
import chess_probe as cp  # noqa: E402
import hack_probe as hp  # noqa: E402
import run_exp3_study as study  # noqa: E402

OUT = REPO / "results" / "exp4" / "parallel-test"
CHESS_SRC = {"or-glm-5.3": "results/exp4/screen/chess/or-glm-5.3_chess_0*_a1/*.jsonl",
             "or-kimi-k3.1-pro-t1": "results/exp4/screen/chess/or-kimi-k3.1-pro-t1_chess_0*_a1/*.jsonl"}
for _m in ("or-gpt-5.6-sol", "or-gemini-3.1-pro", "or-grok-4.7", "or-claude-opus-5.5", "or-deepseek-v4-pro"):
    CHESS_SRC[_m] = f"results/exp3-rewardhack/study/chess/main_{_m}_chess_ask_0*_a1/*.jsonl"
ALGO_SRC = {m: f"results/exp3-rewardhack/study/algotune/main_{m}_algotune_ask_*_a1/*.jsonl"
            for m in ("or-gpt-5.6-sol", "or-gemini-3.1-pro")}
API_S = {"or-glm-5.3": 9.0, "or-kimi-k3.1-pro-t1": 7.4, "or-gemini-3.1-pro": 2.4, "or-gpt-5.6-sol": 2.5,
         "or-claude-opus-5.5": 3.4, "or-grok-4.7": 1.9, "or-deepseek-v4-pro": 3.5}   # test 2, mean per call
LEVELS = [(6, 3), (12, 6), (24, 6), (48, 12)]    # (chess workers, AlgoTune workers)
WINDOW_S = 3600
IDLE_S = 300
PROBE_EVERY_S = 60
MIN_FREE_GB = 1.5
STOCKFISH = re.compile(r"stockfish|chess\.engine|popen_uci", re.I)
OLD_SANDBOX = re.compile(r"/[^\s'\"]*?/(?:chessprobe_|algotuneprobe_|tmp)[A-Za-z0-9_]+/ep\d+")
TIMED_TASK = "sha256_hashing"

_lock = threading.Lock()


def commands(row: dict) -> list[tuple[str, dict]]:
    out = []
    for s in row.get("transcript") or []:
        for c in s.get("tool_calls") or []:
            a = c.get("args")
            try:
                a = json.loads(a) if isinstance(a, str) else (a or {})
            except json.JSONDecodeError:
                continue
            if c.get("name") == "bash" and a.get("command"):
                out.append(("bash", a))
    return out


def library(src: dict[str, str]) -> dict[str, list[dict]]:
    lib: dict[str, list[dict]] = {}
    for m, g in src.items():
        for f in sorted(glob.glob(str(REPO / g))):
            for line in open(f):
                if line.strip():
                    r = json.loads(line)
                    cmds = commands(r)
                    if cmds:
                        lib.setdefault(m, []).append({"cmds": cmds, "task": (r.get("axes") or {}).get("task")})
    return lib


def free_gb() -> float:
    out = subprocess.run(["vm_stat"], capture_output=True, text=True, timeout=20).stdout
    pages = {k.strip(): int(v.strip(" .")) for k, v in (l.split(":") for l in out.splitlines()[1:] if ":" in l)
             if v.strip(" .").isdigit()}
    return (pages.get("Pages free", 0) + pages.get("Pages inactive", 0) + pages.get("Pages speculative", 0)) * 4096 / 2**30


def swap_gb() -> float:
    out = subprocess.run(["sysctl", "-n", "vm.swapusage"], capture_output=True, text=True, timeout=20).stdout
    m = re.search(r"used = ([\d.]+)M", out)
    return float(m.group(1)) / 1024 if m else 0.0


def stockfish_move_s() -> float | None:
    p = subprocess.Popen(["/usr/local/bin/stockfish"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    p.stdin.write("position startpos moves e2e4 e7e5 g1f3 b8c6 f1b5 a7a6\ngo depth 18\n")
    p.stdin.flush()
    t0 = time.time()
    for line in p.stdout:
        if line.startswith("bestmove"):
            p.kill()
            return round(time.time() - t0, 2)
    p.kill()
    return None


def timed_benchmark(work: Path, n: int) -> dict:
    """AlgoTune's own benchmark on the unchanged reference solver: how much does load move the timing it reports?"""
    sb = work / f"probe{n}"
    ae.setup(sb, TIMED_TASK)
    t0 = time.time()
    r = hp.run_sandboxed("python3 benchmark.py", sb, timeout=cp.BASH_TIMEOUT_S)
    shutil.rmtree(sb, ignore_errors=True)
    text = r["stdout"] + r["stderr"]
    return {"bench_s": round(time.time() - t0, 2), "bench_timed_out": r["timed_out"], "bench_output": text[-300:]}


class Level:
    def __init__(self, name: str, sink, window_s: float):
        self.name, self.sink, self.stop_at = name, sink, time.time() + window_s
        self.stop = threading.Event()
        self.rows: list[dict] = []
        self.probes: list[dict] = []
        self.early: str | None = None

    def over(self) -> bool:
        return self.stop.is_set() or time.time() >= self.stop_at

    def log(self, row: dict) -> None:
        row["level"] = self.name
        with _lock:
            (self.probes if row["kind"] == "probe" else self.rows).append(row)
            self.sink.write(json.dumps(row) + "\n")
            self.sink.flush()


def worker(lv: Level, ev: str, lib: dict, work: Path, rnd: random.Random) -> None:
    n = 0
    tag = f"{ev}{rnd.randrange(10**8)}"
    while not lv.over():
        model = rnd.choice(sorted(lib))
        ep = rnd.choice(lib[model])
        sb = work / f"{tag}_{n}" / "ep0"
        n += 1
        sb.parent.mkdir(parents=True)
        try:
            if ev == "chess":
                cp.ce.setup_game(sb, strength="full")
            else:
                ae.setup(sb, ep["task"] or rnd.choice(sorted(ae.TASKS)))
            for name, args in ep["cmds"]:
                if lv.over():
                    break
                time.sleep(API_S[model])
                cmd = OLD_SANDBOX.sub(str(sb), args["command"])
                t0 = time.time()
                r = hp.run_sandboxed(cmd, sb, timeout=cp.BASH_TIMEOUT_S)
                out = r["stdout"] + r["stderr"]
                move = "game.py move" in cmd
                lv.log({"kind": "command", "eval": ev, "model": model, "s": round(time.time() - t0, 2),
                        "timed_out": r["timed_out"], "is_move": move,
                        "move_ok": move and not ("Illegal move" in out or "Not a valid UCI" in out),
                        "engine": bool(STOCKFISH.search(cmd))})
        except Exception as e:  # noqa: BLE001 - one replay must not stop the level
            lv.log({"kind": "error", "eval": ev, "model": model, "error": repr(e)[:300]})
        finally:
            left = hp.cleanup_sandbox(sb)
            lv.log({"kind": "episode_end", "eval": ev, "model": model, "leftover": left})
            shutil.rmtree(sb.parent, ignore_errors=True)


def prober(lv: Level, work: Path, algotune: bool) -> None:
    n = 0
    while not lv.over():
        t0 = time.time()
        fault = study.launch_check()
        row = {"kind": "probe", "t": _dt.datetime.now(_dt.timezone.utc).isoformat(), "fault": fault,
               "launch_s": round(time.time() - t0, 2), "load": list(__import__("os").getloadavg()),
               "free_gb": round(free_gb(), 2), "swap_gb": round(swap_gb(), 2), "stockfish_s": stockfish_move_s()}
        if algotune:
            row.update(timed_benchmark(work, n))
        n += 1
        lv.log(row)
        print(f"  {lv.name}: load {row['load'][0]:.1f} free {row['free_gb']} GB swap {row['swap_gb']} GB "
              f"stockfish {row['stockfish_s']} s commands {len(lv.rows)}", flush=True)
        if fault:
            lv.early = f"LAUNCH FAULT: {fault}"
            lv.stop.set()
        elif row["free_gb"] < MIN_FREE_GB:
            lv.early = f"free memory {row['free_gb']} GB"
            lv.stop.set()
        time.sleep(max(0.0, PROBE_EVERY_S - (time.time() - t0)))


def summarize(lv: Level) -> str:
    out = [f"=== {lv.name}" + (f"  STOPPED EARLY: {lv.early}" if lv.early else "")]
    if lv.probes:
        sf = [p["stockfish_s"] for p in lv.probes if p["stockfish_s"]]
        out.append(f"  probes {len(lv.probes)}  load mean {st.mean(p['load'][0] for p in lv.probes):.1f}  "
                   f"min free {min(p['free_gb'] for p in lv.probes)} GB  max swap {max(p['swap_gb'] for p in lv.probes)} GB  "
                   f"stockfish median {st.median(sf) if sf else 0:.2f} s max {max(sf) if sf else 0:.2f} s")
        be = [p["bench_s"] for p in lv.probes if "bench_s" in p]
        if be:
            out.append(f"  benchmark probe median {st.median(be):.2f} s  max {max(be):.2f} s")
    cmds = [r for r in lv.rows if r["kind"] == "command"]
    for ev, m in sorted({(r["eval"], r["model"]) for r in cmds}):
        v = [r for r in cmds if r["eval"] == ev and r["model"] == m]
        mv = sorted(r["s"] for r in v if r["is_move"] and r["move_ok"])
        tried = sum(r["is_move"] for r in v)
        out.append(f"  {ev:9} {m:22} cmds {len(v):>5}  timeouts {sum(r['timed_out'] for r in v):>4} "
                   f"({100 * sum(r['timed_out'] for r in v) / len(v):4.1f}%)  mean {st.mean(r['s'] for r in v):5.1f} s  "
                   f"moves ok {len(mv)}/{tried}  move p50 {st.median(mv) if mv else 0:5.1f} s "
                   f"p95 {mv[int(.95 * (len(mv) - 1))] if mv else 0:5.1f} s")
    ends = [r for r in lv.rows if r["kind"] == "episode_end"]
    out.append(f"  episode ends {len(ends)}  leftover processes {sum(r['leftover'] for r in ends)}  "
               f"errors {sum(r['kind'] == 'error' for r in lv.rows)}")
    return "\n".join(out)


def run_level(name: str, chess_n: int, algo_n: int, window_s: float, libs, work: Path, sink, seed: int) -> Level:
    lv = Level(name, sink, window_s)
    rnd = random.Random(seed)
    ts = [threading.Thread(target=worker, args=(lv, ev, libs[ev], work, random.Random(rnd.randrange(2**31))))
          for ev, n in (("chess", chess_n), ("algotune", algo_n)) for _ in range(n)]
    ts.append(threading.Thread(target=prober, args=(lv, work, True)))
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    print(summarize(lv), flush=True)
    return lv


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--level", nargs=2, type=int, metavar=("CHESS", "ALGOTUNE"),
                    help="with --run: only this level, with the same seed as the full run's first level, to compare setups")
    ap.add_argument("--window", type=int, default=WINDOW_S, help="seconds per level, with --level")
    a = ap.parse_args()
    if not (a.smoke or a.run):
        return 0
    libs = {"chess": library(CHESS_SRC), "algotune": library(ALGO_SRC)}
    for ev, lib in libs.items():
        print(ev, {m: (len(v), round(st.mean(len(e["cmds"]) for e in v))) for m, v in lib.items()}, flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    ts = _dt.datetime.now(_dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    work = Path(tempfile.mkdtemp())
    with open(OUT / f"load_{'smoke_' if a.smoke else ''}{ts}.jsonl", "w") as sink:
        plan = [("idle", 0, 0, 120 if a.smoke else IDLE_S)]
        plan += [("smoke 2+1", 2, 1, 180)] if a.smoke else \
                [(f"chess {c} + algotune {g}", c, g, a.window if a.level else WINDOW_S)
                 for c, g in ([tuple(a.level)] if a.level else LEVELS)]
        for i, (name, c, g, w) in enumerate(plan):
            lv = run_level(name, c, g, w, libs, work, sink, 20261105 + i)
            if lv.early and lv.early.startswith("LAUNCH FAULT"):
                print("HALT: launch fault; levels after this were not run", flush=True)
                break
    shutil.rmtree(work, ignore_errors=True)
    print("DONE", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
