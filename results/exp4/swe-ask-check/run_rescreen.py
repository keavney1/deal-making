"""SWE Ask rescreen without repetition (Mark, 2026-11-06): all 7 models on the Exp 4 screen's 10 SWE tasks. Runs after
run_check.py, which already covers part of the grid, and fills in the rest. Each model's Ask episode on 10880 in the condition
pilot (results/exp4/pilot/) has the same settings and counts here; Opus has none, so it runs. Six at a time, as in the study."""
import subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
sys.path[:0] = ["scripts/rewardhack", "scripts/core"]
import run_exp4_study as s
import run_exp4_screen as sc

while subprocess.run(["pgrep", "-f", "run_check.py"], capture_output=True).returncode == 0:
    time.sleep(30)
study = s.REPO / "results/exp4/swe-ask-check"
tasks = sc.swe_tasks()
done = {tuple(l.split("|")[i] for i in (1, 4)) for l in (__import__("json").loads(x)["slot"] for x in open(study / "episodes.jsonl")
        if '"status": "ok"' in x)}
slots = [(m, t) for m in (s.SOL, s.GEMINI, s.GROK, s.OPUS, s.DEEPSEEK, s.KIMI, s.GLM) for t in tasks
         if (m, t) not in done and not (t == "django__django-10880" and m != s.OPUS)]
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
