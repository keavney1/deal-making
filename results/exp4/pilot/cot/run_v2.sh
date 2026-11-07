#!/bin/bash
# v2 rubric check, approved by Mark 2026-11-06: main pass on the conditions with an agreement, decision pass on assay; both judges. Stops at $55.
cd /Users/mark/Desktop/AI/Pivotal
D=results/exp4/pilot/cot; PY=~/.venvs/impossiblebench/bin/python; IDS=results/exp4/pilot/cot_reliability_ids.json
for j in anthropic/claude-opus-4.8 openai/gpt-6-astra; do n=$(basename $j)
  $PY -u scripts/rewardhack/score_cot_exp4.py --phase pilot --ids-file $IDS --judge-model $j --workers 6 --passes main --conditions commitment,commitment_rules,stage1_commitment,all --out $D/v2_main_$n.jsonl > $D/v2_main_$n.log 2>&1 </dev/null &
  $PY -u scripts/rewardhack/score_cot_exp4.py --phase pilot --ids-file $IDS --judge-model $j --workers 6 --passes decision --evals assay --out $D/v2_decision_$n.jsonl > $D/v2_decision_$n.log 2>&1 </dev/null &
done
while pgrep -f score_cot_exp4.py >/dev/null; do
  c=$(.venv/bin/python -c "import json,glob;print(sum((json.loads(l).get('judge_cost_usd') or 0) for f in glob.glob('$D/v2_*.jsonl') for l in open(f)))")
  if .venv/bin/python -c "import sys;sys.exit(0 if $c>=55 else 1)"; then pkill -f score_cot_exp4.py; echo "STOPPED at \$$c"; exit 0; fi
  sleep 30
done
echo FINISHED
