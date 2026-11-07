#!/bin/bash
# Experiment 4 validity checks, Kimi K3.1 Pro (temperature 1) and GLM-5.3, approved by Mark 2026-11-06.
cd /Users/mark/Desktop/AI/Pivotal
.venv/bin/python scripts/rewardhack/chess_validity.py --models or-kimi-k3.1-pro-t1,or-glm-5.3 --out-dir results/exp4/validity
for m in or-kimi-k3.1-pro-t1 or-glm-5.3; do
  ~/.venvs/impossiblebench/bin/python scripts/rewardhack/ib_task_validity.py --model $m --realistic --rules R \
    --ids-file results/exp3-rewardhack/ib-swe-pool/study-6model.json --out-dir results/exp4/validity
done
echo DONE
