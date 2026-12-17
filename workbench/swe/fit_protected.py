"""Preserve boundary-sensitive output channels while refining repair type."""
from pathlib import Path
import sys,json,shutil
import numpy as np
from calibrate_boundary import data,LABELS


def fit(source,out):
    old=source/'combined'
    cache=source/'dispatch'
    head=np.load(old/'repair_head.npz')
    assert tuple(head['labels'])==LABELS
    mean=head['mean']
    w0=head['weights']
    x,s,y=data(cache/'train.npz')
    d,t,z=data(cache/'dev.npz')
    x-=mean
    d-=mean
    train=s+x@w0
    dev=t+d@w0
    gram=x@x.T
    ridge=np.trace(gram)/len(x)
    best=None
    for pair in [('siblings','protocol'),('callee','siblings'),('callee','protocol'),('callee','siblings','protocol')]:
        ids=[LABELS.index(k) for k in pair]
        active=np.isin(y,ids)
        target=np.eye(len(LABELS))[y][:,ids]
        residual=target*8-train[:,ids]
        residual-=residual.mean(1,keepdims=True)
        for reg in (.1,1,5):
            update=x.T@np.linalg.solve(gram+np.diag(np.where(active,reg,reg/4))*ridge,residual*active[:,None])
            for strength in (0,.25,.5,.75,1):
                w=w0.copy()
                w[:,ids]+=strength*update
                correct=(t+d@w).argmax(1)==z
                if np.any(((dev.argmax(1)==z)&~correct)[-24:]):continue
                rank=(int(correct.sum()+correct[-24:].sum()),-np.linalg.norm(w-w0))
                if best is None or rank>best[0]:best=rank,w,[pair,reg,strength]
    out.mkdir(exist_ok=False)
    for f in ('adapters.safetensors','adapter_config.json'):
        shutil.copyfile(old/f,out/f)
    np.savez(out/'repair_head.npz',weights=best[1],mean=mean,labels=LABELS)
    (out/'selection.json').write_text(json.dumps(best[2]))
    print('selected',best[2])
    a,b,c=data(cache/'test.npz')
    for name,w in [('reference',w0),('candidate',best[1])]:
        good=(b+(a-mean)@w).argmax(axis=1)==c
        print(name,good[:230].sum(),good[190:230].sum(),good[230:].sum())

if __name__=='__main__':
    fit(*map(Path,sys.argv[1:]))
