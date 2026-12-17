import os,json,sys
from pathlib import Path
import numpy as np
from vectors import encoder
from train_turn_policy import fit
root=Path(os.environ['roles'])
for reg in [5,20,50,100]:
    fit(root/'more.jsonl',root/f'candidate-{reg}.json',reg)
rows=list(map(json.loads,(root/'checks.jsonl').read_text().splitlines()))
x=encoder().encode([r['q'] for r in rows])
for reg in [5,20,50,100]:
    w=np.array(json.loads((root/f'candidate-{reg}.json').read_text())['weights'])
    V=x@w[:,:-1].T+w[:,-1]
    right=0
    for r,v in zip(rows,V):
        label=''.join(k for k,n in zip('ITR',v) if n>=.5) or 'CHAT'
        right+=label==r['expected']
        if label!=r['expected']:print(reg,r['q'],label,tuple(round(float(n),2) for n in v))
    print('raw',right,len(rows))
