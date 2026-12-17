"""Fit boundary corrections on training only, choose on development only."""
import json
import sys
from pathlib import Path
import numpy as np
LABELS=('guard','callee','siblings','protocol','abstain')

def data(path):
    with np.load(path) as f:
        return tuple(f[k].astype(float if k!='y' else int) for k in ('h','logits','y'))

def calibrate(root, extra, out):
    h,s,y=data(root/'train.npz')
    new,ns,ny=data(extra/'train.npz')
    dev=[data(p/'dev.npz') for p in (root,extra)]
    with np.load(root/'head.npz') as head:
        mean=head['mean']
        original=head['weights']
    best=None
    # Rehearse every previous training report to limit drift.
    x=np.vstack([h,new])-mean
    base=np.vstack([s,ns])+x@original
    truth=np.concatenate([y,ny])
    gram=x@x.T
    scale=gram.trace()/len(x)
    def measure(matrix):
        return [int(((t+(d-mean)@matrix).argmax(1)==z).sum()) for d,t,z in dev]
    reference=measure(original)
    trials=[]
    for importance in (1,3,8):
        diagonal=np.diag([1.]*len(h)+[1./importance]*len(new))
        for reg in (0.1,1,10):
            projection=np.linalg.solve(gram+diagonal*reg*scale,x).T
            for target in (4,8,12):
                err=np.eye(5)[truth]*target-(base-base.mean(1,keepdims=True))
                delta=projection@err
                for strength in (0.,0.25,0.5,1.):
                    w=(original+strength*delta).astype('f')
                    general,boundary=measure(w)
                    trials.append([importance,reg,target,strength,general,boundary])
                    if general<reference[0]:continue
                    rank=(general+2*boundary,general,-np.linalg.norm(w-original))
                    if best is None or rank>best[0]:
                        best=(rank,w,trials[-1])
    out.mkdir(exist_ok=False)
    np.savez(out/'repair_head.npz',mean=mean,weights=best[1],labels=LABELS)
    meta=dict(reference=reference,selected=best[2],trials=trials)
    (out/'calibration.json').write_text(json.dumps(meta))
    print(reference,best[2])

if __name__=='__main__':calibrate(*map(Path,sys.argv[1:]))
