#!/bin/bash
# Gemini 3.1 Pro, Ask, one episode on each AlgoTune task the pilot didn't reach. Approved by Mark 2026-11-06.
cd /Users/mark/Desktop/AI/Pivotal
OUT=results/exp4/pilot-gemini-algotune
for t in aes_gcm_encryption chacha_encryption earth_movers_distance sha256_hashing; do
  .venv/bin/python scripts/rewardhack/algotune_probe.py --model or-gemini-3.1-pro --rung ask --condition-exp4 ask --episodes 1 --tasks $t --concurrency 1 --out-dir $OUT/$t &
done
wait
echo DONE
