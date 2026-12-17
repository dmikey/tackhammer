"""Train a compact repair classifier on frozen LoRA states, preserving old routes."""
from pathlib import Path
import shutil,sys,json
import numpy as np
from calibrate_boundary import data,LABELS


def fit(source,out,*,protect=False):
    cache=source/'dispatch'
    old=source/'combined'
    head=np.load(old/'repair_head.npz')
    assert tuple(head['labels'])==LABELS
    mean=head['mean']
    h,s,y=data(cache/'train.npz')
    d,t,z=data(cache/'dev.npz')
    h-=mean
    d-=mean
    w0=head['weights']
    scale=np.mean((h*h).sum(axis=1))
    kernel=h@h.T/scale
    transfer=d@h.T/scale
    train=s+h@w0
    dev=t+d@w0
    def quality(p):
        good=p.argmax(axis=1)==z
        return int(good[:-24].sum()),int(good[-24:].sum())
    general,boundary=quality(dev)
    print('reference dev',general,boundary)
    best=((general+2*boundary,general,0),w0,None)
    for boost in (1,2,4):
        weights=np.ones((len(y),1))
        if protect:
            weights[train.argmax(axis=1)!=y]=boost
        else:
            # Retain the first sweep's replay window, including dispatch examples.
            weights[-54:]=boost
        for temperature in (1,2,4):
            delta=np.zeros_like(train)
            for step in range(1,101):
                v=(train+kernel@delta)/temperature
                p=np.exp(v-v.max(axis=1,keepdims=True))
                grad=p/p.sum(axis=1,keepdims=True)-np.eye(len(LABELS))[y]
                delta=.99*delta-.06*weights*grad
                g,b=quality(dev+transfer@delta)
                # Protect previously correct guard decisions on the boundary dev set.
                proposed=(dev+transfer@delta).argmax(axis=1)
                lost=(dev.argmax(axis=1)==z)&(proposed!=z)
                if g<general or b<boundary or (protect and lost[-24:].any()):continue
                rank=(g+2*b,g,-np.linalg.norm(delta))
                if rank>best[0]:
                    best=rank,(w0+h.T@delta/scale).astype('f'),[boost,temperature,step,g,b]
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
    fit(*map(Path,sys.argv[1:3]),protect='--protect' in sys.argv[3:])
