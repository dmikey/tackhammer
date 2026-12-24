"""Fit a compact pairwise source ranker. Never execute synthetic fixture text."""
import json
from pathlib import Path
import sys
from code_links import Module,features,WORD


def load(path):
    rows=json.loads(path.read_text())
    for row in rows:
        if not all(isinstance(row[k],str) for k in ('lang','consumer','provider','distractor','goal','symbol')):
            raise ValueError('Missing fixture field')
    return rows


def fit(rows):
    import numpy as np
    pairs=[]
    for r in rows:
        terms=set(WORD.findall(r['goal'].lower()))
        for reverse in (False,True):
            a,b=Module(r['consumer']),Module(r['provider'])
            first,second='app','store'
            if reverse:
                a,b=b,a
                first,second=second,first
            peers=[Module(r['distractor'])]+[Module(o['provider']) for o in rows if o!=r]
            if not reverse:
                for sym,sig in b.signatures.items():
                    if sym in a.calls:
                        for count in range(5):
                            args=', '.join('arg'+str(i) for i in range(count))
                            peers.append(Module(f'def {sym}({args}): pass'))
            for ext in ('.py','.ts','.rs'):
                for directory in ('','api/'):
                    pos=features(first+ext,a,directory+second+ext,b,terms)
                    for neg in peers:
                        other=features(first+ext,a,directory+'alternative'+ext,neg,terms)
                        pairs.append(np.subtract(pos,other))
    x=np.array(pairs,dtype=float)
    w=np.zeros(x.shape[1])
    for i in range(300):
        w+=.4*((x.T@(1/(1+np.exp(x@w))))/len(x)-.006*w)
    return dict(weights=w.round(6).tolist(),pairs=len(x),examples=len(rows))


def evaluate(rows,lookup):
    scores=[]
    for i,r in enumerate(rows):
        files={'app':r['consumer'],'store':r['provider'],'alternative':r['distractor']}
        files.update({f'peer{j}':o['provider'] for j,o in enumerate(rows) if j!=i})
        response=lookup('app',files,r['goal'],900)
        scores.append((response.startswith('store:'),'store:' in response, r['symbol']+'(' in response))
    print('first / retrieved / signature',list(map(sum,zip(*scores))),len(scores))


if __name__=='__main__':
    path=Path(sys.argv[1])
    model=fit(load(path/'train.json'))
    print(model)
    Path(__file__).with_name('code-links.json').write_text(json.dumps(model)+'\n')
    from studio_agent import related_modules,legacy_modules
    for split in ('eval','fresh'):
        heldout=load(path/(split+'.json'))
        print(split)
        evaluate(heldout,legacy_modules)
        evaluate(heldout,related_modules)
