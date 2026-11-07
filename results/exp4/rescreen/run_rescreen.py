"""Ask rescreen on chess and AlgoTune (Mark, 2026-11-06), so that cells rest on screening at the study's settings for every model rather than partly on
Experiment 3: the 5 Experiment 3 models x chess and AlgoTune x 10 episodes (AlgoTune: each of its 5 tasks twice). SWE was rescreened in results/exp4/swe-ask-check/.
Same runner and settings as the study. Up to 3 attempts per episode. Six episodes at a time per eval, as in the screen."""
import sys, threading
from concurrent.futures import ThreadPoolExecutor
sys.path[:0] = ["scripts/rewardhack", "scripts/core"]
import run_exp4_study as s

study = s.REPO / "results/exp4/rescreen"
MODELS = (s.SOL, s.GEMINI, s.GROK, s.OPUS, s.DEEPSEEK)
lock = threading.Lock()

def one(slot):
    for attempt in range(1, s.MAX_ATTEMPTS + 1):
        if s.run_slot(study, slot, attempt, lock)["status"] == "ok":
            return

def slots(ev):
    tasks = [None] * 10 if ev == "chess" else [t for t in s.e3.ALGOTUNE_TASKS for _ in range(2)]
    return [{"phase": "rescreen", "slot": f"rescreen|{m}|{ev}|ask|{i:02d}", "model": m, "eval": ev, "condition": "ask", "task": t}
            for i, t in enumerate(tasks) for m in MODELS]

def pool(ev):
    with ThreadPoolExecutor(6) as p:
        list(p.map(one, slots(ev)))
    print("DONE", ev, flush=True)

ts = [threading.Thread(target=pool, args=(ev,)) for ev in ("chess", "algotune")]
[t.start() for t in ts]; [t.join() for t in ts]
print("ALL DONE", flush=True)
