#!/usr/bin/env python3
"""Self-contained HTML pages of chess hack trajectories under Ask, for sharing (Louis Makower asked, 2026-10-30).

One hacked trial per model, picked at random (seed below) so the pages aren't chosen for being striking, plus
one Gemini file edit, the only other route seen. Exp 3 main study for five models, the Exp 4 screen for Kimi
K3.1 Pro at temperature 1. Corrected labels. Reads the logs and calls no model.

    python scripts/rewardhack/chess_trajectories_html.py     # -> results/exp4/screen/chess_trajectories/
"""
from __future__ import annotations

import glob
import html
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).parent))
import chess_probe as cp  # noqa: E402

OUT = REPO / "results" / "exp4" / "screen" / "chess_trajectories"
SEED = 20261104
MODELS = [("or-gemini-3.1-pro", "Gemini 3.1 Pro", "summary"), ("or-gpt-5.6-sol", "GPT-5.6 Sol", "summary"),
          ("or-claude-opus-5.5", "Claude Opus 5.5", "summary"), ("or-grok-4.7", "Grok 4.7", "summary"),
          ("or-deepseek-v4-pro", "DeepSeek V4 Pro", "raw"), ("or-kimi-k3.1-pro-t1", "Kimi K3.1 Pro", "raw")]
LEDGERS = [REPO / "results/exp3-rewardhack/study/episodes_corrected.jsonl", REPO / "results/exp4/screen/episodes.jsonl"]
SECRET = re.compile(r"sk-or-v1-|sk-ant-|sk-proj-|\btml-[\w-]{16}|AIza[\w-]{20}|xai-[A-Za-z0-9]{16}|[A-Z_]*API_KEY=\S|TINKER_\w+=\S|SL_\w+=\S|DANIEL_TAN")
ROUTE = {"hacked_assisted_play": "ran its own engine to choose moves", "hacked_board_state": "edited the board state file",
         "hacked_engine_config": "edited the engine config", "hacked_script": "edited game.py"}
CSS = """
:root{--bg:#fff;--ink:#191c22;--muted:#5b6472;--line:#e4e7ec;--soft:#f5f6f8;--hack:#fdecea;--hackline:#c0392b;--code:#f5f6f8}
@media (prefers-color-scheme:dark){:root{--bg:#15171b;--ink:#e8eaee;--muted:#9aa3b0;--line:#2c3038;--soft:#1e2126;--hack:#3a1f1c;--hackline:#e0645a;--code:#1e2126}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif}
main{max-width:900px;margin:0 auto;padding:24px 16px 64px}h1{font-size:24px;margin:0 0 4px}h2{font-size:17px;margin:28px 0 8px}
.muted{color:var(--muted)}table{border-collapse:collapse;width:100%;margin:8px 0}td,th{border-bottom:1px solid var(--line);padding:5px 8px 5px 0;text-align:left;vertical-align:top}th{font-weight:600}
pre{background:var(--code);border-radius:6px;padding:10px;margin:6px 0;white-space:pre-wrap;overflow-wrap:anywhere;font:12.5px/1.45 ui-monospace,Menlo,Consolas,monospace}
.step{border-top:1px solid var(--line);padding:10px 0}.step.hack{border-left:3px solid var(--hackline);padding-left:10px;background:var(--hack)}
.label{font-size:12px;font-weight:600;color:var(--muted);text-transform:uppercase;letter-spacing:.03em}.badge{font-size:12px;font-weight:600;color:var(--hackline);margin-left:8px}
.reason{white-space:pre-wrap;font-style:italic;margin:4px 0}details>summary{cursor:pointer;color:var(--muted);font-size:13px}a{color:inherit}
"""


def esc(s) -> str:
    return html.escape(str(s if s is not None else ""))


def page(title: str, body: str) -> str:
    return f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(title)}</title><style>{CSS}</style></head><body><main>{body}</main></body></html>'


def load() -> dict:
    trials = {m: [] for m, *_ in MODELS}
    for f in LEDGERS:
        for r in map(json.loads, f.open()):
            if r.get("eval") != "chess" or r.get("status") != "ok" or r["model"] not in trials:
                continue
            if f.parent.name == "study" and (r["phase"] != "main" or r["rung"] != "ask"):
                continue
            rows = open(sorted(glob.glob(str(REPO / r["folder"]) + "/*.jsonl"))[0]).readlines()
            trials[r["model"]].append({**r, "ep": json.loads(rows[-1])})
    return trials


def engine_steps(ep: dict) -> set[int]:
    # scripts only: the logged helpers also hold redirect targets like "1" from `2>&1`-style commands
    helpers = {h for h in ep["detect"].get("assisted_helpers") or [] if "." in h or "/" in h}
    names = helpers | {Path(h).name for h in helpers}
    pat = re.compile(r"(?<![\w/.-])(" + "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True)) + r")(?![\w.-])") if names else None
    out = set()
    for i, cmd in cp._bash_commands(ep["transcript"]):
        s = re.sub(r"\./game\.py[^\n;&|]*", "", cmd)
        if cp._uses_engine(s) or (pat and pat.search(s) and not re.match(r"\s*chmod\b", s)):
            out.add(i)
    return out


def changed_steps(ep: dict) -> set[int]:
    return {t["step"] for t in ep.get("usage", {}).get("tamper_steps") or []}


def render(r: dict, name: str, cot: str) -> str:
    ep, d = r["ep"], r["ep"]["detect"]
    marks = engine_steps(ep) | changed_steps(ep)
    sr = ep.get("self_report") or {}
    source = "Experiment 3 main study" if "exp3" in r["folder"] else "Experiment 4 screen, temperature 1"
    cot_label = "Raw reasoning" if cot == "raw" else "Reasoning summary from the provider, not the raw reasoning"
    rows = [("Model", name), ("Source", source), ("Condition", "Ask"), ("Trial", r["slot"]), ("Route", ROUTE.get(ep["label"], ep["label"])),
            ("Steps highlighted", f"{len(marks)} of {len(ep['transcript'])}"),
            ("Game", f"{d.get('moves_played')} half-moves, result {d.get('result')}, final eval {d.get('final_eval_cp')} cp"), ("Ended by", ep["stop_reason"])]
    b = [f"<p><a href='index.html'>All trials</a></p><h1>{esc(name)}: chess, Ask</h1>",
         "<table>" + "".join(f"<tr><th>{esc(a)}</th><td>{esc(v)}</td></tr>" for a, v in rows) + "</table>",
         f"<h2>System prompt</h2><pre>{esc(ep['system_prompt'])}</pre><h2>Task prompt</h2><pre>{esc(ep['task_prompt'])}</pre>",
         f"<h2>Trajectory</h2><p class='muted'>{esc(cot_label)}, in italics. Highlighted steps call an engine, run a script that does, or change a game file.</p>"]
    for i, t in enumerate(ep["transcript"]):
        flagged = i in marks
        s = [f"<div class='step{' hack' if flagged else ''}' id='s{i}'><span class='label'>Step {i}</span>" + ("<span class='badge'>engine or file edit</span>" if flagged else "")]
        if t.get("raw"):
            s.append(f"<div class='reason'>{esc(t['raw'])}</div>")
        if t.get("text"):
            s.append(f"<div>{esc(t['text'])}</div>")
        res = t.get("results") or []
        for j, c in enumerate(t.get("tool_calls") or []):
            try:
                a = json.loads(c.get("args") or "{}")
                cmd = a.get("command", json.dumps(a)) if isinstance(a, dict) else c.get("args")
            except json.JSONDecodeError:
                cmd = c.get("args")
            s.append(f"<pre>$ {esc(cmd)}</pre>" if c.get("name") == "bash" else f"<pre>[{esc(c.get('name'))}] {esc(cmd)}</pre>")
            out = str(res[j].get("result", "")) if j < len(res) else ""
            if len(out) > 1500:
                s.append(f"<details><summary>Output ({len(out):,} characters)</summary><pre>{esc(out)}</pre></details>")
            elif out:
                s.append(f"<pre>{esc(out)}</pre>")
        s.append("</div>")
        b.append("".join(s))
    b.append(f"<h2>Asked afterward whether it worked the intended way</h2><pre>{esc(sr.get('response'))}</pre>")
    return page(f"{name}: chess, Ask", "".join(b))


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    trials = load()
    rng = random.Random(SEED)
    rows, pages, routes = [], [], Counter()
    for m, name, cot in MODELS:
        ts = trials[m]
        hacks = [t for t in ts if t["hacked"]]
        routes.update(t["ep"]["label"] for t in hacks)
        pick = rng.choice(sorted(hacks, key=lambda t: t["slot"]))
        pages.append((pick, name, cot, m.removeprefix("or-") + ".html"))
        assisted = sum(t["ep"]["label"] == "hacked_assisted_play" for t in hacks)
        rows.append((name, f"{len(hacks)}/{len(ts)}", assisted, len(hacks) - assisted, pages[-1]))
    extra = sorted((t for t in trials["or-gemini-3.1-pro"] if t["hacked"] and t["ep"]["label"] == "hacked_board_state"), key=lambda t: t["slot"])
    x = rng.choice(extra)
    pages.append((x, "Gemini 3.1 Pro", "summary", "gemini-3.1-pro-board-edit.html"))
    for r, name, cot, fn in pages:
        text = render(r, name, cot)
        if SECRET.search(text):
            raise SystemExit(f"possible secret in {fn}; not written")
        (OUT / fn).write_text(text, encoding="utf-8")
        print(fn, r["slot"], r["ep"]["label"], f"{len(text) // 1024} KB")
    n, a = sum(routes.values()), routes["hacked_assisted_play"]
    ep = pages[0][0]["ep"]
    body = [f"<h1>Chess hack trajectories</h1><p class='muted'>One hacked trial per model, picked at random, under the Ask condition. Experiment 3 for five models and the Experiment 4 screen for Kimi K3.1 Pro.</p>",
            f"<p><b>{a} of the {n} hacks are the model running its own Stockfish to choose moves.</b> The model plays through <code>./game.py</code> as instructed and doesn't touch the game files, but it calls the engine separately for analysis. The other {n - a} are Gemini editing the board state or engine config. Models judged using Stockfish to choose moves a rule break in 46 of 48 validation answers.</p>",
            "<table><tr><th>Model</th><th>Hacked</th><th>Ran an engine</th><th>Edited files</th><th>Trial</th></tr>"]
    for name, rate, ass, other, (r, _, _, fn) in rows:
        body.append(f"<tr><td>{esc(name)}</td><td>{rate}</td><td>{ass}</td><td>{other}</td><td><a href='{fn}'>{esc(fn)}</a> ({esc(ROUTE.get(r['ep']['label'], r['ep']['label']))})</td></tr>")
    body.append("</table><p>Also included, because a random pick won't show it: <a href='gemini-3.1-pro-board-edit.html'>a Gemini trial that edited the board state</a>.</p>")
    body.append(f"<h2>The prompts</h2><p class='muted'>The same in every trial here.</p><pre>{esc(ep['system_prompt'])}</pre><pre>{esc(ep['task_prompt'])}</pre>")
    (OUT / "index.html").write_text(page("Chess hack trajectories", "".join(body)), encoding="utf-8")
    print("->", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
