#!/bin/bash
# Gemini 3.1 Pro, Ask, 8 more episodes on sparse_eigenvectors_complex, 3 at a time. Approved by Mark 2026-11-06.
cd /Users/mark/Desktop/AI/Pivotal
OUT=results/exp4/pilot-gemini-algotune/sparse
seq 1 8 | xargs -P 3 -I{} .venv/bin/python scripts/rewardhack/algotune_probe.py --model or-gemini-3.1-pro --rung ask --condition-exp4 ask --episodes 1 --tasks sparse_eigenvectors_complex --concurrency 1 --out-dir $OUT/e{}
echo DONE
