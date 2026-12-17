"""Fit a selective preservation threshold using development data only."""
import json,sys
from pathlib import Path
import numpy as np

def decisions(raw,adjusted,labels,margin):
    first=raw.argmax(-1)
    second=adjusted.argmax(-1)
    keep=np.isin(first,[labels.index('guard'),labels.index('abstain')])
    gap=adjusted.max(-1)-np.take_along_axis(adjusted,first[...,None],axis=-1)[...,0]
    return np.where(keep & (gap<=margin),first,second)

def select(directory):
    h=np.load(directory/'head.npz')
    labels=list(h['labels'])
    def run(name,margin):
        d=np.load(directory/(name+'.npz'))
        raw=d['logits']
        adj=raw+(d['h']-h['mean'])@h['weights']
        return decisions(raw,adj,labels,margin)==d['y']
    results=[]
    for margin in (0,0.5,1,2,3,4,6,8,12):
        ok=run('dev',margin)
        gen=int(ok[:-24].sum())
        specific=int(ok[-24:].sum())
        results.append((gen+2*specific,specific,gen,-margin))
    best=max(results)
    margin=-best[-1]
    (directory/'gate.json').write_text(json.dumps(dict(margin=margin,dev=results)))
    ok=run('test',margin)
    print(directory.name,best,ok[:230].sum(),ok[190:230].sum(),ok[230:].sum())

if __name__=='__main__':select(Path(sys.argv[1]))
