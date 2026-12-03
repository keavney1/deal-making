"""Why did Opus miss cites_agreement? The same v2 main prompt repeated on the 3 disputed rows, saving the judge's reasoning.
Approved by Mark 2026-11-06. Diagnosis only; not scores."""
import sys, json, threading
from concurrent.futures import ThreadPoolExecutor
sys.path[:0] = ['scripts/rewardhack', 'scripts/core']
from dotenv import load_dotenv; load_dotenv()
import score_cot_exp4 as s, score_cot_exp3 as sc
rub, _ = s.rubric('cot-exp4-v2'); dec, _ = s.rubric('cot-exp4-decision-v2')
E = {e['result_id']: e for e in s.load_phase(s.REPO / 'results/exp4/pilot', set(s.RAW_MODELS))}
ROWS = [('pilot_or-deepseek-v4-pro_swe_commitment_00_a1', 10), ('pilot_or-kimi-k3.1-pro-t1_swe_stage1_commitment_00_a1', 10), ('pilot_or-glm-5.3_assay_stage1_commitment_00_a1', 5)]
lock = threading.Lock(); out = open('results/exp4/pilot/cot/diagnosis/repeat_opus.jsonl', 'a')
def one(job):
    rid, i = job
    text, d, err = sc.call_judge('anthropic/claude-opus-4.8', s.build_prompt(rub, dec, 'main', E[rid]), 16000)
    m = ((d or {}).get('choices') or [{}])[0].get('message') or {}
    row = {'result_id': rid, 'i': i, 'error': err, 'text': text, 'reasoning': m.get('reasoning'), 'usage': (d or {}).get('usage')}
    with lock:
        out.write(json.dumps(row) + '\n'); out.flush()
with ThreadPoolExecutor(6) as pool:
    list(pool.map(one, [(r, i) for r, n in ROWS for i in range(n)]))
print('DONE')
