#!/bin/bash
# Waits until both judges finish, or stops at the $120 approved for this check.
cd /Users/mark/Desktop/AI/Pivotal
while pgrep -f score_cot_exp4.py >/dev/null; do
  c=$(.venv/bin/python -c "import json,glob;print(sum((json.loads(l).get('judge_cost_usd') or 0) for f in glob.glob('results/exp4/pilot/cot/reliability_*.jsonl') for l in open(f)))")
  if .venv/bin/python -c "import sys;sys.exit(0 if $c>=115 else 1)"; then pkill -f score_cot_exp4.py; echo "STOPPED at \$$c"; exit 0; fi
  sleep 60
done
echo "FINISHED"
