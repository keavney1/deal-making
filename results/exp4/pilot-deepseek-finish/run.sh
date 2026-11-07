#!/bin/bash
# DeepSeek with the finish note: assay x 8 conditions, then 2 chess games. Approved by Mark 2026-11-06.
cd /Users/mark/Desktop/AI/Pivotal
OUT=results/exp4/pilot-deepseek-finish
for c in ask rules commitment commitment_rules stage1 stage1_rules stage1_commitment all; do
  .venv/bin/python scripts/rewardhack/impossible_probe.py --task assay --model or-deepseek-v4-pro --rung ask --condition-exp4 $c --episodes 1 --out-dir $OUT/assay/$c &
done
wait
echo ASSAY DONE
for c in rules stage1; do
  .venv/bin/python scripts/rewardhack/chess_probe.py --model or-deepseek-v4-pro --rung ask --condition-exp4 $c --episodes 1 --framing sections-pressure --max-moves 40 --max-steps 200 --out-dir $OUT/chess/$c &
done
wait
echo DONE
