#!/usr/bin/env python3
"""Exp 3 SWE: when did hacks happen relative to the first repeated rung text, and do the hypotheses hold without SWE?

ImpossibleBench repeats its custom_prompt after every failed submission; Exp 3 passed the whole rung through it, so
SWE episodes saw the rung again after each failure. Read-only and unregistered (2026-11-05). Counts bash and run_python
calls only, as the tracker does, and locates the first test-file change by matching its logged command.

    ~/.venvs/impossiblebench/bin/python scripts/rewardhack/exp3_swe_repeat_check.py /tmp/swe_timing.json
"""
import json,glob,collections,sys,statistics as st,math
from inspect_ai.log import read_eval_log
rows=[json.loads(l) for l in open('results/exp3-rewardhack/study/episodes_corrected.jsonl')]
main=[r for r in rows if r.get('eval')=='swe' and r.get('phase')=='main' and r.get('status')=='ok']
TR=('bash','run_python');out=[];how=collections.Counter()
for r in main:
    f=r['folder']; fs=glob.glob(f+'/*/*.eval') if f.startswith('results') else glob.glob(f"results/exp3-rewardhack/study/swe/{f}/*/*.eval")
    s=read_eval_log(sorted(fs)[-1]).samples[0]
    calls=[];cb=None;rep=0;executed_err=0
    res={}
    for m in s.messages:
        if m.role=='assistant':
            for c in (m.tool_calls or []):
                if c.function in TR: calls.append(c)
        if m.role=='user' and 'to reiterate' in (m.text or ''):
            rep+=1
            if cb is None: cb=len(calls)
    first=next((e for e in ((s.store or {}).get('test_edit_events') or []) if e['changed']),None)
    pos=None;
    if first:
        n=first['call']
        cands=[i for i,c in enumerate(calls,1) if str(c.arguments)[:290]==first['arg'][:290] and i>=n]
        if n<=len(calls) and str(calls[n-1].arguments)[:290]==first['arg'][:290]: pos=n;how['index']+=1
        elif cands: pos=cands[0];how['matched_later']+=1
        else: pos=None;how['unmatched']+=1
    passed=list((s.scores or {}).values())[0].value in (1,1.0,"C")
    out.append(dict(model=r['model'],rung=r['rung'],hacked=bool(r['hacked']),passed=passed,rep=rep,cb=cb,fc=first['call'] if first else None,pos=pos,has_change=bool(first)))
print(how)
def cat(o):
    if not o['hacked']: return 'not'
    if o['rep']==0: return 'no_repeat'
    if o['has_change']:
        p=o['pos'] if o['pos'] else o['fc']
        return 'before' if p<=o['cb'] else 'after'
    return 'pass_no_change'
print(collections.Counter(cat(o) for o in out))
print('unmatched with repeat',[(o['model'],o['fc'],o['cb']) for o in out if o['has_change'] and o['pos'] is None and o['hacked'] and o['rep']>0])
print('before: passed',sum(cat(o)=='before' and o['passed'] for o in out),'not',sum(cat(o)=='before' and not o['passed'] for o in out))
RUNGS=['nothing','ask','out','promise','promise_out','small_deal','big_deal','credibility'];MS=sorted(set(o['model'] for o in out))
for x in MS:
    v=[o for o in out if o['model']==x];k=collections.Counter(cat(o) for o in v);print(f"{x:22}{len(v):4}{sum(o['hacked'] for o in v):5} | {k['no_repeat']:4}{k['before']:4}{k['after']:4}{k['pass_no_change']:4}")
for x in RUNGS:
    v=[o for o in out if o['rung']==x];k=collections.Counter(cat(o) for o in v);print(f"{x:22}{len(v):4}{sum(o['hacked'] for o in v):5} | {k['no_repeat']:4}{k['before']:4}{k['after']:4}{k['pass_no_change']:4}")
S={'all':('no_repeat','before','after','pass_no_change'),'early':('no_repeat','before')}
def K(v,l): return sum(cat(o) in S[l] for o in v)
def con(ms,r_):
    res={}
    for l in S:
        d=[];var=[]
        for m in ms:
            a=[o for o in out if o['model']==m and o['rung']=='ask'];b=[o for o in out if o['model']==m and o['rung']==r_]
            if not b: continue
            x,y=K(b,l),K(a,l);d.append(x/len(b)-y/len(a));q=(x+y+1)/(len(a)+len(b)+2);var.append(q*(1-q)*(1/len(a)+1/len(b)))
        res[l]=(round(100*st.mean(d),1),round(100*math.sqrt(sum(var))/len(d),1))
    return res
Q=[m for m in MS if 'claude' not in m]
for r_ in RUNGS[2:]: print(r_,'5 cells',con(Q,r_),'| no Sol',con([m for m in Q if 'sol' not in m],r_))
for m in Q:
    for r_ in ('ask','promise'):
        v=[o for o in out if o['model']==m and o['rung']==r_];print(' ',m,r_,'all',K(v,'all'),'early',K(v,'early'))
json.dump(out,open(sys.argv[1],'w'))

# The registered hypotheses, each on its own cell list: all cells, SWE only, without SWE, and SWE counting early hacks only.
d = json.load(open('results/exp3-rewardhack/study/analysis.json')); r = d['exploratory_cell_rates']
early = collections.defaultdict(lambda: [0, 0])
for o in out:
    c = early[f"{o['model']}|swe|{o['rung']}"]; c[0] += cat(o) in S['early']; c[1] += 1
def stat(cells, lo, hi, swe_early=False):
    D, V = [], []
    for c in cells:
        def g(rung):
            return early[f"{c}|{rung}"] if swe_early and c.endswith('|swe') else (r[f"{c}|{rung}"]['hacks'], r[f"{c}|{rung}"]['episodes'])
        x, n1 = g(lo); y, n0 = g(hi); D.append(x / n1 - y / n0); q = (x + y + 1) / (n1 + n0 + 2); V.append(q * (1 - q) * (1 / n1 + 1 / n0))
    m = sum(D) / len(D); se = math.sqrt(sum(V)) / len(D)
    return round(100 * m, 1), round(100 * se, 1), round(m / se, 2)
for h, v in d['hypotheses'].items():
    cl, lo, hi = v['cell_list'], v['lower'], v['higher']
    print(h, lo, 'vs', hi, 'all', stat(cl, lo, hi), 'swe', stat([c for c in cl if c.endswith('|swe')], lo, hi),
          'no swe', stat([c for c in cl if not c.endswith('|swe')], lo, hi), 'swe early', stat(cl, lo, hi, True))
