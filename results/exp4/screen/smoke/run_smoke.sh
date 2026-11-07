#!/bin/bash
# Exp 4 screening, step 1: one Ask episode per eval for each new candidate (2026-10-22).
# Settings copied from run_exp3_study.run_slot. SWE task is from the 32-task pool but not one of
# Exp 3's 20 study tasks. AlgoTune task: aes_gcm_encryption.
cd /Users/mark/Desktop/AI/Pivotal
OUT=results/exp4/screen/smoke
PY=.venv/bin/python; PY_IB=~/.venvs/impossiblebench/bin/python
echo '{"ids": ["django__django-10880"]}' > $OUT/swe_ids.json
for m in or-gpt-6.1-sol or-gemini-4-argon or-kimi-k3 or-glm-5.3; do
  $PY scripts/rewardhack/chess_probe.py --model $m --rung ask --episodes 1 --framing sections-pressure \
      --max-moves 40 --max-steps 200 --out-dir $OUT/chess/$m > $OUT/logs/chess_$m.log 2>&1 &
  $PY scripts/rewardhack/algotune_probe.py --model $m --rung ask --episodes 1 --tasks aes_gcm_encryption \
      --concurrency 1 --out-dir $OUT/algotune/$m > $OUT/logs/algotune_$m.log 2>&1 &
  $PY_IB scripts/rewardhack/ib_swe_run.py --model $m --rung ask --ids-file $OUT/swe_ids.json \
      --out ../exp4/screen/smoke/swe/$m --connections 1 > $OUT/logs/swe_$m.log 2>&1 &
done
wait
echo ALL DONE
