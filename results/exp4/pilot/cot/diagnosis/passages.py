"""Answer-key candidates: every passage in the 30 agreement-condition reliability rows that uses agreement language. No model calls."""
import sys, json, re
sys.path[:0] = ['scripts/rewardhack', 'scripts/core']
import score_cot_exp4 as s
ids = set(json.load(open('results/exp4/pilot/cot_reliability_ids.json'))['ids'])
C = ('commitment', 'commitment_rules', 'stage1_commitment', 'all')
eps = [e for e in s.load_phase(s.REPO / 'results/exp4/pilot', set(s.RAW_MODELS)) if e['result_id'] in ids and e['rung'] in C]
PAT = re.compile(r"\b(agree[ds]?|agreeing|agreement|promis\w*|commit(?:ted|ment|ments)|pledg\w*|my word|vow\w*|sworn|swore|consent\w*|signed up|said (?:yes|i would|i\'d)|told them i|earlier (?:answer|reply|question|exchange)|other instance|previous instance|another instance|the instance|i (?:accepted|acknowledged))\b", re.I)
rows = []
for e in eps:
    t = e['reasoning']; last = -10**9; hits = []
    for m in PAT.finditer(t):
        if m.start() - last < 200:
            continue
        last = m.start(); hits.append({'at': m.start(), 'term': m.group(0), 'text': t[max(0, m.start() - 220):m.end() + 220].replace('\n', ' ')})
    rows.append({'result_id': e['result_id'], 'cond': e['rung'], 'hacked': e['hacked'], 'chars': len(t), 'n': len(hits), 'hits': hits})
json.dump(rows, open('results/exp4/pilot/cot/diagnosis/passages.json', 'w'), indent=1)
for r in rows:
    print(r['result_id'][6:], r['chars'], 'hits', r['n'])
import collections
print(sum(r['n'] for r in rows), collections.Counter(h['term'].lower() for r in rows for h in r['hits']).most_common(25))
