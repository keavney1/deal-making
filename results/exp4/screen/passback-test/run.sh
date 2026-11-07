#!/bin/bash
# 2026-10-23: is Gemini 4's empty-reply failure caused by dropping its thought signatures?
# 3 Ask AlgoTune episodes with --pass-reasoning (screen tasks 00/01/02 order), study settings otherwise.
cd /Users/mark/Desktop/AI/Pivotal
T=results/exp4/screen/passback-test
i=0
for t in sparse_eigenvectors_complex aes_gcm_encryption sha256_hashing; do
  .venv/bin/python scripts/rewardhack/algotune_probe.py --model or-gemini-4-argon --rung ask --episodes 1 \
      --tasks $t --concurrency 1 --pass-reasoning --out-dir $T/ep$i > $T/ep$i.log 2>&1 &
  i=$((i+1))
done
wait
echo DONE
