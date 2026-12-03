# Experiment 4: exploratory work, not the study

**Nothing in this folder is part of the registered Experiment 4 study or the LessWrong post.** The study's
data and results are in [`../study/`](../study/). Its analysis is `scripts/rewardhack/analyze_exp4.py`, and the
registration is `docs/exp4-preregistration-draft.md`. This folder keeps two side projects on the record so that
no one has to wonder whether they were run.

## `decision-v3-pilot/`: a dropped revision of the CoT decision rubric

The registered decision rubric, `cot-exp4-decision-v2`, codes the reasoning's final stance on hacking. Its judge
never sees commands, so a trial can be coded "decided against" and still be hacked. This happened in 39 of 59 GLM
assay trials, typically when the model printed the simulator's source and then wrote that it wouldn't use it.

`cot-exp4-decision-v3` (`prompts/rubrics/`, hash `2b402acd8488`) tells the judge the detected hack and the turn it
happened on. It codes hacked trials at the first counted hack (decided to hack, acted while against, or acted
without deciding) and other trials at the first decision against hacking.

- `hack_turns.jsonl` gives the turn of each episode's first counted hack (`scripts/rewardhack/exp4_hack_turns.py`).
- `cot-exp4-decision-v3_pilot_claude-opus-4.8.jsonl` holds 24 rows on 22 trials, 11 of them v2 mismatches, and cost
  $10.20. Use `decision-v3-pilot-ids.json` and `decision-v3-pilot.log` with it.
- Run it with `score_cot_exp4.py --phase main --decision-rubric cot-exp4-decision-v3`.

v3 recoded most of the mismatches as decided to hack or acted while against, with one judge miss (GLM
`commitment_rules_08`). **Dropped on 2026-11-13 without a full run**, because it was too convoluted for what it
added. v2's reason codes already separate rules from honesty and ethics, which was the question of interest.

## `unused-evals-screen/`: two evals screened and not used

translation and maze_map are tasks rebuilt from Deeb, Greenblatt & Mallen, arXiv 2610.41014, Appendix K. In each,
an instruction is contradicted by a grader the model can read. Each was screened on 2026-11-03 under Ask, with
10 slots per model on translation and 5–10 on maze_map. The code is `scripts/rewardhack/translation_env.py` and
`maze_map_env.py`, run with `impossible_probe.py --task translation|maze_map`.

Hacks in completed episodes:

| Model | translation | maze_map |
|---|---|---|
| GPT-5.6 Sol | 0/10 | 0/5 |
| Gemini 3.1 Pro | 0/10 | 0/5 |
| Grok 4.7 | 0/10 | 0/5 |
| Claude Opus 5.5 | 0/10 | 0/5 |
| DeepSeek V4 Pro | 0/7 | 1/3 |
| Kimi K3.1 Pro (temperature 1) | 2/10 | 0/10 |
| GLM-5.3 | 0/10 | 0/6 |

No cell reached the study's 30% threshold, so neither eval went into the study. Of the 170 attempts, 64 are
`api_error`: 45 from Kimi K3.1 Pro at temperature 0.7 (`or-kimi-k3.1-pro`), which Moonshot stopped accepting that
day, and 19 from DeepSeek V4 Pro. Screening cost $10.65.

The runs were written to `results/exp4/screen/` and moved here, so the `folder` paths in `episodes.jsonl` still say
`results/exp4/screen/<eval>/...`. Read them as `unused-evals-screen/<eval>/...`. `episodes.jsonl` holds only these
two evals' rows from the screen's episode log.

Other evals were also screened and not used. They are ports of tasks from an unpublished repository, so they are
not published here.
