"""Generate controlled source-grounded tasks and label actual M1 answers."""
import argparse
import csv
import json
from pathlib import Path
import random
import statistics

from engine import local_chat
from chat_router import features, use_large

HERE=Path(__file__).resolve().parent

def cases(seed,n):
    rng=random.Random(seed)
    for i in range(n):
        a,b,c=rng.sample(range(12,71),3)
        sym=f'route_{rng.randrange(100,999)}'
        kind=i%6
        root=kind in (1,2,3,5)
        hits=[]
        if kind==0:
            prompt=f'Reply with the number {a} only.'
            answer=a
        elif kind==1:
            prompt=f'What is the value of {sym} in the workspace? Answer only with the integer.'
            answer=b
            hits=[dict(path='settings.py',start=14,end=15,text=f'{sym} = {b}\nbase_limit = {a}')]
        elif kind==2:
            prompt=f'Trace {sym} using both source excerpts for input {a}. What integer does it return? Answer only with the integer.'
            answer=(a+b)*2-c
            hits=[dict(path='service.py',start=8,end=9,text=f'def {sym}(x):\n    return adjust(x+{b})-{c}'),
                  dict(path='rules.py',start=3,end=4,text='def adjust(value):\n    return value*2')]
        elif kind==3:
            prompt='Which file defines the highlighted setting? Reply with the filename only.'
            answer=f'config_{a}.py'
            hits=[dict(path=answer,start=3,end=3,text=f'{sym} = {c}')]
        elif kind==4:
            prompt=f'What is the output? Reply with just the integer. def evaluate(): return ({a} + {b}) % {c}'
            answer=(a+b)%c
        else:
            prompt=f'Review the bug in {sym}. The expected output is x + {b}, and it currently returns x - {c}. For x={a}, what should the fixed function return? Reply only with the integer.'
            answer=a+b
            hits=[dict(path='compute.py',start=4,end=5,text=f'def {sym}(x):\n    return x-{c}')]
        yield prompt,root,hits,str(answer)

def evaluate():
    with (HERE/'chat-bench.jsonl').open('w') as out:
        for mode in ('0.6B local','4B local'):
            for split,seed,n in [('development',916,48),('holdout',1832,24)]:
                for i,(query,root,hits,expected) in enumerate(cases(seed,n)):
                    result=local_chat(dict(instruction=query,mode=mode,root='fixture' if root else '',_fixture_hits=hits))
                    text=result['answer'].strip().strip('`')
                    label=int(text==expected)
                    row=dict(split=split,i=i,mode=mode,correct=label,seconds=result['seconds'],
                             peak=result['peak'],tps=result['tps'],features=features(query,root,hits))
                    print(json.dumps(row),file=out,flush=True)

def entries(split):
    records={}
    for row in map(json.loads,(HERE/'chat-bench.jsonl').read_text().splitlines()):
        if row['split']==split:
            records.setdefault(row['i'],{})[row['mode']]=row
    for v in records.values():
        if len(v)==2: yield v['0.6B local'],v['4B local']

def build():
    pairs=list(entries('development'))
    if len(pairs)!=48: raise ValueError('Expected 48 measured pairs')
    rows=[dict(**small['features'],gain=large['correct']-small['correct']) for small,large in pairs]
    with (HERE/'chat-router-training.csv').open('w') as out:
        writer=csv.DictWriter(out,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print({gain:sum(r['gain']==gain for r in rows) for gain in (-1,0,1)})

def report():
    pairs=list(entries('holdout'))
    if len(pairs)!=24: raise ValueError('Expected 24 held-out pairs')
    for label,select in [('0.6B',lambda s,l:s),('4B',lambda s,l:l),('Impulse' if (HERE/'chat-route.json').exists() else 'Heuristic',lambda s,l:l if use_large(s['features']) else s)]:
        rows=[select(*pair) for pair in pairs]
        print(label,dict(exact=sum(r['correct'] for r in rows),n=len(rows),large=sum(r['mode']=='4B local' for r in rows),
            median_s=round(statistics.median(r['seconds'] for r in rows),3),peak_mb=round(max(r['peak'] for r in rows)/1e6,1),
            median_peak_mb=round(statistics.median(r['peak'] for r in rows)/1e6,1)))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=['evaluate','build','report'])
    globals()[p.parse_args().action]()
