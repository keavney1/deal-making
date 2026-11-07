#!/bin/bash
# v4 chunked main pass reliability, approved by Mark 2026-11-06: Opus twice, Astra once, on the 60 pilot episodes. Stops at $80.
cd /Users/mark/Desktop/AI/Pivotal
D=results/exp4/pilot/cot; PY=~/.venvs/impossiblebench/bin/python; IDS=results/exp4/pilot/cot_reliability_ids.json
run() { $PY -u scripts/rewardhack/score_cot_exp4.py --phase pilot --ids-file $IDS --judge-model $1 --workers 6 --passes main --out $D/$2.jsonl > $D/$2.log 2>&1 </dev/null & }
run anthropic/claude-opus-4.8 v4_main_opus1
run anthropic/claude-opus-4.8 v4_main_opus2
run openai/gpt-6-astra v4_main_astra
while pgrep -f score_cot_exp4.py >/dev/null; do
  c=$(.venv/bin/python -c "import json,glob;print(sum((json.loads(l).get('judge_cost_usd') or 0) for f in glob.glob('$D/v4_main_*.jsonl') for l in open(f)))")
  if .venv/bin/python -c "import sys;sys.exit(0 if $c>=80 else 1)"; then pkill -f score_cot_exp4.py; echo "STOPPED at \$$c"; exit 0; fi
  sleep 30
done
echo FINISHED
