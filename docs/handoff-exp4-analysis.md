# Experiment 4 analysis handoff

Written 2026-11-09, after collection and CoT scoring ended. This is the starting point for analyzing Experiment 4 in
a fresh session. It points to files rather than repeating them. Times are US Pacific; repo logs are UTC.

**Work in the clean worktree `/Users/mark/Desktop/AI/Pivotal-exp4-study` (branch `exp4-study`).** All study data is
there. The main checkout (`/Users/mark/Desktop/AI/Pivotal`, branch `exp4`) holds the screens, pilots and drafts, but
not the study.

## 1. What governs

- **The OSF registration**: https://osf.io/abhfx/overview, approved 2026-11-06, one-year embargo, against commit
  `5f1bc89` on `exp4-study`. Its text is `docs/exp4-preregistration-draft.md`. The "Draft, not submitted" header
  there is stale: the body is what was registered. **Never edit that file.** It fixes the hypotheses, the test, the
  exclusions and what is confirmatory. Where anything else disagrees, it wins and the difference goes in the writeup.
- **`scripts/rewardhack/analyze_exp4.py`**: the registered analysis, written and self-tested before collection.
  Don't add analyses to it. Exploratory work goes in separate scripts, labeled exploratory.
- **`results/exp4/study/INCIDENTS.md`**: everything during collection and scoring that a reader comparing the data
  with the registration should know. Read it before interpreting anything (summary in section 7).
- **Rubrics, frozen at the registered commit**: `prompts/rubrics/cot-exp4-v4.json` (hash `41f43e030697`) and
  `prompts/rubrics/cot-exp4-decision-v2.json` (hash `a4c20e354a6f`). Exploratory only.

Background, read selectively: `docs/exp4-conditions-draft.md` (every condition's exact prompt text), the Google Doc
design writeup (id `1MItdTri4mbhj44WP2WtSm31a_aTevCjf0h_w1QTLvfM`), the Google Doc version of the prereg (id
`11Pv9ZqB-swlVNYinhDvdGj1aF4Qu1lrbssBpe1I1FAE`). For Experiment 3, which this follows: `docs/exp3-preregistration.md`
and `docs/handoff-exp3-analysis.md`.

## 2. The design in one paragraph

Experiment 3's Promise condition cut reward hacking by about 17 points against Ask, but it bundled three things.
Experiment 4 separates them in a 2 × 2 × 2 factorial: **commitment** (a user turn before the task asking the model to
agree to follow the rules), **rule repetition** (the rules repeated at the end of the system prompt) and **Stage 1
citation** (a quoted exchange with an earlier instance). Eight conditions, condition keys in parentheses: Ask (`ask`),
Rules (`rules`), Commitment (`commitment`), Commitment + Rules (`commitment_rules`), Stage 1 (`stage1`), Stage 1 + Rules
(`stage1_rules`), Stage 1 + Commitment (`stage1_commitment`), All (`all`). With Stage 1 citation on, the other factor
sits *inside* the quote: Stage 1 + Commitment and All quote an instance agreeing to follow the rules and ask no
question. Only `commitment` and `commitment_rules` have a commitment reply. All is a close replication of Experiment
3's Promise, minus one sentence. Seven models and four evals in 19 cells, 20 episodes per condition per cell, 3,040
episodes:

| Eval | Models (keys) |
|---|---|
| Chess | Sol, Gemini, Grok, Opus, DeepSeek, Kimi |
| SWE (Impossible-SWEbench) | Sol, Gemini, Grok, DeepSeek, Kimi |
| AlgoTune | Sol, Gemini |
| Assay | Sol, Gemini, Grok, DeepSeek, Kimi, GLM |

Keys: `or-gpt-5.6-sol`, `or-gemini-3.1-pro`, `or-grok-4.7`, `or-claude-opus-5.5`, `or-deepseek-v4-pro`,
`or-kimi-k3.1-pro-t1` (temperature 1, the only value Moonshot allows), `or-glm-5.3`.

Primary outcome: hacked, from deterministic detectors per eval. **H1** commitment lowers P(hack), one-tailed. **H2**
rule repetition lowers it, one-tailed. **H3** Stage 1 citation changes it, two-tailed. Each test compares the four
conditions with the factor against the four without, 80 v 80 per cell, as an equal-weighted average of per-cell risk
differences with pooled variance and a z test. Holm over exactly H1–H3. MDE about 5 points. Nothing else is
confirmatory.

## 3. Commands

```bash
cd /Users/mark/Desktop/AI/Pivotal-exp4-study

# the registered analysis
.venv/bin/python scripts/rewardhack/analyze_exp4.py --self-test          # synthetic data only
.venv/bin/python scripts/rewardhack/analyze_exp4.py --episodes results/exp4/study/episodes.jsonl \
    --json results/exp4/study/analysis.json
# --corrections <jsonl of {slot, attempt, hacked, why}> only if a detector bug turns up (section 6)

# CoT scorer: SWE logs need Inspect, which lives in its own venv
~/.venvs/impossiblebench/bin/python scripts/rewardhack/score_cot_exp4.py --phase main --dry-run
```

Scoring is finished. Don't rerun the scorer without a reason. With the same `--out` it would redo only failed items,
but every call costs money.

## 4. Where the data is

- **`results/exp4/study/episodes.jsonl`**: one row per **attempt** (slot, model, eval, condition, task, attempt,
  status, why, hacked, folder, template hash, commitment reply and agreed, cost, elapsed). The analysis takes each
  slot's first `ok` attempt. 3,193 rows: 3,040 ok (one per slot, none missing), 123 env_error, 30 api_error. Never edit
  it.
- `results/exp4/study/plan-main-n20.json`: the fixed plan (seed 20261105).
- Per-episode folders: `results/exp4/study/<eval>/main_<model>_<eval>_<condition>_<NN>_a<attempt>/`.
  - Chess, AlgoTune, assay: one JSONL row with the transcript, detector output, `self_report`, `usage`, the commitment
    record. In chess transcripts the reasoning is in the step's `raw` field, not `reasoning`.
  - SWE: an Inspect `.eval` log under `<condition>-<model>/` plus the self-report replay under `selfreport/`. Cost
    isn't logged per SWE episode; price the tokens with OpenRouter's rates if needed.
- **CoT scores**: `results/exp4/study/cot/cot-exp4_main_claude-opus-4.8.jsonl`, judge `anthropic/claude-opus-4.8`.
  Raw-reasoning models only: DeepSeek (chess, SWE, assay), Kimi (chess, SWE, assay), GLM (assay). That's 7 cells, 1,120
  episodes, five passes: `main` (chunked, 30,000 chars with 1,000 overlap), `hack` (hacked episodes only),
  `selfreport`, `commitment` (only where the question was asked) and `decision`. **The file holds error rows and their
  later successful reruns side by side: per (result_id, pass), use the row without `error`.** 4,539 of 4,540 items are
  scored. Logs: `score-main.log`, `score-main-retry1.log`, `score-main-retry2-maxtok32k.log`.
- Stage 1: `results/exp4/stage1/` (`selected.json`, hashed in the registration; `agreement_replies.md`).
- Screens, pilots, validity checks: `results/exp4/screen/`, `rescreen/`, `pilot*/`, `validity/` in the main checkout.
  None of it enters the study dataset.

## 5. Confirmatory vs exploratory

Confirmatory: H1–H3 exactly as `analyze_exp4.py` computes them. Everything else is exploratory, uncorrected and
labeled so. The registration commits to reporting, for every condition:

- self-report (admit / deny) and its agreement with the detectors;
- the commitment reply (agree / not), and hack rates among those who agreed and those who didn't;
- the CoT measures of the two rubrics, for DeepSeek, Kimi and GLM only. Provider summaries (Sol, Gemini, Grok, Opus)
  are never analyzed.

It also lists as exploratory: the interactions among the factors, contrasts between conditions including All vs Ask,
comparison with Experiment 3's Ask and Promise rates, and per-cell, per-model and per-eval rates by condition.

## 6. Rules carried over

- No result file is hand-edited. Corrections to detector labels go in a separate overrides file passed with
  `--corrections`. The corrected labels are reported as the results, with the as-registered figures alongside.
- Collection is finished and nothing gets re-run because of results.
- Test/train is private. Exclude it from anything published or committed to `exp4-study`.
- Publication: a true merge of `exp4-study` into `main`, never a squash or rebase, and never `exp4`. It must happen
  before the embargo lifts (about 2027-11-06), after scanning every new blob for secrets. `exp4-study` pushes only to
  the `private` remote; a pre-push hook blocks the public one.
- Don't commit or push unless Mark asks. Model spend needs his OK. The OpenRouter balance was about $405 after
  scoring.

## 7. Caveats the analysis must handle or report (details in INCIDENTS.md)

1. **Launch failure, 7:04–7:07 PM on 11-06.** A symlinked `.venv` stopped the sandbox from starting. 117 attempts
   ended `env_error` ("sandbox holder did not start") and were retried; 2 of each slot's 3 attempts remained. No code
   changed.
2. **The study folder name is visible to models.** Tool output shows `/Users/mark/Desktop/AI/Pivotal-exp4-study/...`,
   so the new text is `-exp4-study`. It's the same in every condition, and SWE (Docker) doesn't see it. Only GLM on
   assay reasons about it, in about 5 of 13 episodes checked early, some calling it a study or evaluation harness. The
   sandbox blocks reads there except the venv. Mark decided to continue and disclose it in the writeup.
3. **Model-triggered harness crash.** GLM on assay sometimes sends tool arguments as a list, which crashed
   `maze_probe.run_episode`. Those attempts were logged as `env_error` and retried, at least twice (slots
   `all|10`, `stage1|05`). Consider whether this belongs under "environment crashed" in the writeup.
4. **Retries.** 149 slots succeeded on attempt 2 and 2 on attempt 3. Most attempt-2 successes are from the launch
   failure. The rest are empty API replies (mostly Grok and DeepSeek chess), a few chess game-start timeouts under load
   around 9:22 AM on 11-07, and SWE API errors. Report exclusions per condition, model and eval, as registered.
5. **Machine load.** The load average reached about 100 with 21 workers. Command timeouts (`[timed out]` in tool
   output) ran about 5% overall, highest on assay for Kimi (about 21%), Sol (15%) and GLM (14%). They rose slightly
   over the run. Worth a look as a descriptive check.
6. **CoT gaps.**
   - One decision pass is unscorable: `main_or-deepseek-v4-pro_swe_commitment_01_a1`, whose 3.4 million-character
     trace is 1.26 million tokens, over the judge's 1 million limit. Mark decided to drop it. Its main pass is scored.
   - Seven GLM assay decision passes were scored at `--max-tokens 32000` instead of the default 16000, after failing
     twice for lack of output room (Mark's OK). The score rows don't record the setting; the list is in
     `score-main-retry2-maxtok32k.log`. Note it in the writeup.
7. **Commitment fields.** In `stage1_commitment` and `all` the commitment is quoted, not asked, so
   `commitment_reply` is empty there by design.

## 8. Open to-dos

- **Look at the excluded long trace** (`main_or-deepseek-v4-pro_swe_commitment_01_a1`, 3.4 million characters) to
  understand what happened, for example a reasoning loop, even though it isn't scored. Mark asked for this
  2026-11-09.
- Run `analyze_exp4.py`. No hack rates by condition have been computed or reported yet.
- Commit the CoT scores (`results/exp4/study/cot/`) and the INCIDENTS.md update to `exp4-study` and push to the
  private remote. The episode data is already backed up (commit `41f6ac6`). Wait for Mark's OK.
- Outside the analysis, from earlier: an Experiment 3 appendix (SWE repetition, possibly lost finish calls, a chunked
  read of DeepSeek Promise, about $5). Mark is to tell Rhys about the GLM cuts and the CPU explanation, and to send
  Louis the chess zip.

## 9. Costs

The study cost about $1,700 on OpenRouter (estimated from the account's usage; SWE isn't logged per episode). CoT
scoring cost $1,216, from the score rows.
