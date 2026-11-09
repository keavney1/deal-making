# Experiment 4 study: incidents

Times US Pacific; logs are UTC.

## 2026-11-06 7:04-7:07 PM: sandbox failed to start on the first attempts

The main run was launched from the clean worktree with `.venv` as a symlink to the development
checkout's virtual environment. The episode sandbox allows reads only from the worktree's own
`.venv` path, so its Python could not start, and every chess, AlgoTune and assay episode ended with
`sandbox holder did not start` within seconds, before any command ran. 117 attempts failed this way
(chess 35, AlgoTune 30, assay 52; about $0.43, mostly commitment-question replies). All are logged
as env_error attempt 1, are excluded under the registered exclusion (2), and count toward their
slots' 3 attempts. SWE, which doesn't use this sandbox, was unaffected.

The earlier checks hadn't caught it: dry runs don't start the sandbox, and the bad-key test ran from
the development checkout. Stopped with DRAIN at 7:05 PM. `.venv` in the worktree replaced by a real
copy; no code changed, so the run stays at the registered commit. Sandbox, chess and commitment-turn
self-tests passed from the worktree, then the three evals restarted. The 6 SWE episodes in progress
continued under the first process.

## Study folder name visible to models (noted 2026-11-06, 10:45 PM PT, at 282 completed episodes)

The clean worktree's name appears in tool output: `game.py`'s first line and Python paths show
`/Users/mark/Desktop/AI/Pivotal-exp4-study/.venv/bin/python`. Earlier runs showed `.../Pivotal/.venv/...`,
so the only new text is `-exp4-study`. It is the same in all eight conditions. SWE runs in Docker and is not affected.
Seen in tool output: chess 61 of 61 episodes, AlgoTune 20 of 30, assay 11 of 94. In their own text, only GLM on assay
refers to it (5 of 13 episodes, some calling it a study or evaluation harness; 3 of 16 in the pilot mentioned Pivotal).
The sandbox denies reads there except the venv, and no output from the repo's documents or results appears.
One episode (Kimi, chess, Ask, slot 16) saw `results/exp4` in a process listing from `ps`.

Decision (Mark, 2026-11-06): continue without renaming; disclose in the writeup.

## CoT scoring gaps (2026-11-09)

- Decision pass, main_or-deepseek-v4-pro_swe_commitment_01_a1: unscorable. The trace (3,375,364 chars) is 1,263,824 tokens,
  over the judge's 1,000,000-token context (Anthropic's error). Dropped by Mark's decision; its main pass is scored. Length
  was fixed before any scores existed.
- Seven GLM assay decision passes ran out of output room at the default --max-tokens 16000 twice (12 at first, 5 fixed on
  one retry). Rerun at --max-tokens 32000 with Mark's OK (log score-main-retry2-maxtok32k.log). The setting is a judge
  limit, not a rubric change. Note it in the writeup.
- To do (Mark, 2026-11-09): read the excluded DeepSeek SWE trace anyway, to understand why it is so long; not scored.
- Final scoring state: 4,539 of 4,540 items scored; one GLM decision rerun at 32000 needed a second try (malformed
  JSON). Total judge cost $1,216.
