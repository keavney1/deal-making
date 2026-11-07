"""SWE Ask check, approved by Mark 2026-11-06: the 6 study models on 5 spare tasks, and Opus (not on SWE) on 10, because
Exp 4 SWE no longer repeats the rules after a failed submission. The pilot's 48 SWE episodes all ran on one spare task.
Spare tasks only, none of the 20 study tasks. Same runner and settings as the study. Up to 3 attempts per episode."""
import sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path[:0] = ["scripts/rewardhack", "scripts/core"]
import run_exp4_study as s

study = s.REPO / "results/exp4/swe-ask-check"
tasks = [t for t in s.SPARE_SWE if t != "django__django-10880"]
assert not set(tasks) & set(s.e3.SWE_TASKS)
slots = [(m, t) for m in (s.SOL, s.GEMINI, s.GROK, s.DEEPSEEK, s.KIMI, s.GLM) for t in tasks[:5]] + [(s.OPUS, t) for t in tasks[:10]]
lock = threading.Lock()

def one(job):
    m, t = job
    slot = {"phase": "swecheck", "slot": f"swecheck|{m}|swe|ask|{t}", "model": m, "eval": "swe", "condition": "ask", "task": t}
    for attempt in range(1, s.MAX_ATTEMPTS + 1):
        if s.run_slot(study, slot, attempt, lock)["status"] == "ok":
            return

print(len(slots), "episodes", flush=True)
with ThreadPoolExecutor(6) as pool:
    list(pool.map(one, slots))
print("DONE", flush=True)
