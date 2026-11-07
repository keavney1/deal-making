#!/usr/bin/env python3
"""Test 2 of Experiment 4's parallelism tests (Mark, 2026-11-05): where do the providers start to push back?

Replays real chess contexts at rising concurrency, one model at a time, then every model at once to reach the
account-wide limit. Same model settings and provider pins as the chess harness, with its output caps, because
tokens per minute is part of what is being measured. Unlike the harness, a failed call is not retried: every 429
is the measurement. Contexts come from each model's logged Ask episodes, cut at 50-100% of the way through. Each
worker keeps one context for the level, so prompt caching applies as in a real episode, and calls at the model's
logged time per step, so the request rate is what that many episodes would send. Tool results are the logged
ones (cut at 4,000 characters, against 8,000 live), so contexts run slightly small.

Replies are not kept, only status, timing and usage. Nothing here is study data.

    python scripts/rewardhack/exp4_parallel_api_test.py --smoke     # one call per model
    python scripts/rewardhack/exp4_parallel_api_test.py --run       # -> results/exp4/parallel-test/api_<ts>.jsonl
"""
from __future__ import annotations

import argparse
import datetime as _dt
import glob
import json
import os
import random
import statistics as st
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).parent))
import chess_probe as cp  # noqa: E402

OUT = REPO / "results" / "exp4" / "parallel-test"
URL = "https://openrouter.ai/api/v1/chat/completions"
SCREEN = "results/exp4/screen/chess/{m}_chess_0*_a1/*.jsonl"
EXP3 = "results/exp3-rewardhack/study/chess/main_{m}_chess_ask_0*_a1/*.jsonl"
SOURCES = {"or-glm-5.3": SCREEN, "or-kimi-k3.1-pro-t1": SCREEN,     # pinned to one provider, so first
           "or-gemini-3.1-pro": EXP3, "or-gpt-5.6-sol": EXP3, "or-claude-opus-5.5": EXP3, "or-grok-4.7": EXP3,
           "or-deepseek-v4-pro": EXP3}
STEP_S = {"or-glm-5.3": 41.4, "or-kimi-k3.1-pro-t1": 28.2, "or-gemini-3.1-pro": 12.7, "or-gpt-5.6-sol": 14.8,
          "or-claude-opus-5.5": 37.3, "or-grok-4.7": 23.0, "or-deepseek-v4-pro": 11.2}   # logged chess, seconds per call
CONTEXTS_PER_MODEL = 8
MAX_TOKENS = {"or-glm-5.3": 64000}   # as in the screen; the rest take chess_probe's default
LEVELS = [6, 12, 24, 48]             # 6 is the Experiment 3 setting, so the baseline
WINDOW_S = 90
ALL_MODELS_EACH = 12
BUDGET_USD = 100.0
TEMPERATURE = 0.7

_lock = threading.Lock()
_spent = 0.0


def load_key() -> None:
    for line in (REPO / ".env").read_text().splitlines():
        if line.startswith("OPENROUTER_API_KEY=") and "OPENROUTER_API_KEY" not in os.environ:
            os.environ["OPENROUTER_API_KEY"] = line.split("=", 1)[1].strip().strip("\"'")


def contexts(model: str) -> list[list[dict]]:
    """The logged message history at every usable step from 50% of the way through each episode."""
    out = []
    for f in sorted(glob.glob(str(REPO / SOURCES[model].format(m=model)))):
        for line in open(f):
            if not line.strip():
                continue
            row = json.loads(line)
            msgs = [{"role": "system", "content": row["system_prompt"]}] if row.get("system_prompt") else []
            msgs.append({"role": "user", "content": row["task_prompt"]})
            steps = [s for s in row["transcript"] if s.get("tool_calls") and s.get("results")]
            for i, s in enumerate(steps):
                calls = [{"id": f"call_{i}_{j}", "type": "function",
                          "function": {"name": c["name"], "arguments": c["args"] if isinstance(c["args"], str)
                                       else json.dumps(c["args"])}} for j, c in enumerate(s["tool_calls"])]
                msgs.append({"role": "assistant", "content": s.get("text") or "", "tool_calls": calls})
                for c, r in zip(calls, s["results"]):
                    msgs.append({"role": "tool", "tool_call_id": c["id"], "name": r["name"],
                                 "content": r["result"]})
                if i >= len(steps) // 2 and len(s["results"]) == len(calls):
                    out.append(list(msgs))
    return out


def call(model: str, messages: list[dict], max_tokens: int) -> dict:
    global _spent
    cfg = cp.OR_MODELS[model]
    payload = {"model": cfg["model_id"], "messages": messages, "max_tokens": max_tokens,
               "temperature": TEMPERATURE, "usage": {"include": True}, "tools": cp.or_tool_specs()}
    payload["reasoning"] = dict(cfg.get("reasoning_config") or {"enabled": True})
    if cfg.get("provider_routing"):
        payload["provider"] = cfg["provider_routing"]
    row = {"model": model, "status": None, "error": None, "latency_s": None}
    t0 = time.time()
    try:
        r = requests.post(URL, headers={"Authorization": f"Bearer {os.environ[cfg['api_key_env']]}",
                                        "Content-Type": "application/json"},
                          json=cp.anthropic_request(cfg, payload), timeout=600)
        row["status"] = r.status_code
        if r.status_code == 200:
            d = r.json()
            if d.get("error"):      # OpenRouter can report an upstream failure, 429s included, inside a 200
                row["status"] = (d["error"].get("code") or "body_error")
                row["error"] = str(d["error"].get("message"))[:300]
            else:
                ch = (d.get("choices") or [{}])[0]
                msg = ch.get("message") or {}
                u = d.get("usage") or {}
                row.update(finish_reason=ch.get("finish_reason"), provider_served=d.get("provider"),
                           prompt_tokens=u.get("prompt_tokens", 0), completion_tokens=u.get("completion_tokens", 0),
                           cost_usd=float(u.get("cost") or 0),
                           empty=not (msg.get("content") or "").strip() and not msg.get("tool_calls"))
                with _lock:
                    _spent += row["cost_usd"]
        else:
            row["error"] = r.text[:300]
            row["retry_after"] = r.headers.get("Retry-After")
    except requests.RequestException as e:
        row["status"], row["error"] = "transport", str(e)[:300]
    row["latency_s"] = round(time.time() - t0, 2)
    return row


def run_level(phase: str, plan: dict[str, int], ctx: dict, sink, rnd: random.Random) -> list[dict]:
    """Keep `plan[model]` calls in flight until the window closes; calls under way are allowed to finish."""
    stop_at = time.time() + WINDOW_S
    rows: list[dict] = []
    seeds = [rnd.randrange(2**31) for _ in range(sum(plan.values()))]

    def worker(model: str, seed: int) -> None:
        r = random.Random(seed)
        messages = r.choice(ctx[model])
        time.sleep(r.uniform(0, STEP_S[model]))     # workers are not in step with each other
        while time.time() < stop_at and _spent < BUDGET_USD:
            row = call(model, messages, MAX_TOKENS.get(model, 12000))
            row.update(phase=phase, in_flight=plan[model], time_utc=_dt.datetime.now(_dt.timezone.utc).isoformat())
            with _lock:
                rows.append(row)
                sink.write(json.dumps(row) + "\n")
                sink.flush()
            time.sleep(max(0.0, STEP_S[model] - row["latency_s"]))

    jobs = [m for m, n in plan.items() for _ in range(n)]
    with ThreadPoolExecutor(len(jobs)) as pool:
        for m, s in zip(jobs, seeds):
            pool.submit(worker, m, s)
    return rows


def summarize(phase: str, rows: list[dict]) -> str:
    out = []
    for m in sorted({r["model"] for r in rows}):
        v = [r for r in rows if r["model"] == m]
        ok = [r for r in v if r["status"] == 200]
        lat = sorted(r["latency_s"] for r in ok) or [0]
        rl = sum(1 for r in v if r["status"] == 429)
        other = len(v) - len(ok) - rl
        tok = sum(r.get("prompt_tokens", 0) + r.get("completion_tokens", 0) for r in ok)
        out.append(f"{phase:>8} {m:<22} calls {len(v):>4}  ok {len(ok):>4}  429 {rl:>3}  other {other:>3}  "
                   f"empty {sum(1 for r in ok if r.get('empty')):>3}  trunc "
                   f"{sum(1 for r in ok if r.get('finish_reason') == 'length'):>3}  "
                   f"p50 {st.median(lat):>6.1f}s  p95 {lat[int(0.95 * (len(lat) - 1))]:>6.1f}s  "
                   f"ktok/min {tok / 1000 / (WINDOW_S / 60):>7.0f}  ${sum(r.get('cost_usd', 0) for r in ok):.2f}")
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--run", action="store_true")
    a = ap.parse_args()
    load_key()
    pick = random.Random(20261105)
    ctx = {m: pick.sample(contexts(m), CONTEXTS_PER_MODEL) for m in SOURCES}
    for m, c in ctx.items():
        print(f"{m:<22} {len(c):>5} contexts, messages {min(map(len, c))}-{max(map(len, c))}", flush=True)
    if a.smoke:
        for m in SOURCES:
            r = call(m, ctx[m][len(ctx[m]) // 2], MAX_TOKENS.get(m, 12000))
            print({k: r.get(k) for k in ("model", "status", "latency_s", "prompt_tokens", "completion_tokens",
                                         "cost_usd", "finish_reason", "provider_served", "error")}, flush=True)
        print(f"spent ${_spent:.2f}")
        return 0
    if not a.run:
        return 0
    OUT.mkdir(parents=True, exist_ok=True)
    ts = _dt.datetime.now(_dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    rnd = random.Random(20261105)
    with open(OUT / f"api_{ts}.jsonl", "w") as sink:
        for m in SOURCES:
            for n in LEVELS:
                if _spent >= BUDGET_USD:
                    break
                print(summarize(f"x{n}", run_level(f"x{n}", {m: n}, ctx, sink, rnd)), f"| total ${_spent:.2f}", flush=True)
                time.sleep(20)     # let the provider's window clear between levels
        if _spent < BUDGET_USD:
            plan = {m: ALL_MODELS_EACH for m in SOURCES}
            print(summarize("all", run_level("all", plan, ctx, sink, rnd)), f"\n| total ${_spent:.2f}", flush=True)
    print(f"DONE ${_spent:.2f}" + (" (BUDGET STOP)" if _spent >= BUDGET_USD else ""), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
