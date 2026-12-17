"""Select a five-output correction on development evidence, without loading suite answers."""
from pathlib import Path
import sys,json,shutil
import numpy as np
from residual_head import LABELS,extract,reconcile
from clean_context import compact
from contrast_teacher import examples
from observation_gate import apply

def fit(runtime,base,devfile,out):
    import engine
    engine.HOME=runtime
    model,tok=engine.resident(True)
    engine.active_bank.select(base)
    head=dict(np.load(base/'repair_head.npz',allow_pickle=False))
    train=examples('train')
    dev=[(l,compact(q)) for l,q,_ in map(json.loads,devfile.read_text().splitlines())]
    assert not set(q for l,q in train)&set(q for l,q in dev)
    def features(rows):
        a=np.stack([extract(model,tok,q) for _,q in rows])
        return a[:,:-5]-head['mean'],a[:,-5:],np.array([LABELS.index(l) for l,q in rows])
    x,s,y=features(train)
    h,t,z=features(dev)
    # Center each scenario to learn the difference between competing observations.
    ids=[q.partition('\nEvidence:')[0] for _,q in train]
    groups=np.equal.outer(ids,ids)
    center=np.eye(len(ids))-groups/groups.sum(axis=1,keepdims=True)
    target=np.eye(len(LABELS))[y]
    gram=x@x.T
    best=None
    def score(w):
        logits=t+h@(head['weights']+w)
        pred=reconcile(t+h@(head['prior']+w),logits,head['margin'])
        good=np.array([apply(LABELS[int(i)],q,base)==l for i,(l,q) in zip(pred,dev)])
        logits-=logits.max(1,keepdims=True)
        loss=(np.log(np.exp(logits).sum(1))-logits[np.arange(len(z)),z]).mean()
        return int(good.sum()),-float(loss)
    zero=np.zeros_like(head['weights'])
    best=score(zero),zero,None
    print('before',best[0])
    for centered in (False,True):
        a=center@x if centered else x
        for scale in (0.1,1,10):
            gram=a@a.T
            inv=a.T@np.linalg.solve(gram+scale*gram.trace()/len(x)*np.eye(len(x)),np.eye(len(x)))
            for desired in (4,8,16):
                residual=desired*target-(s+x@head['weights'])
                residual-=residual.mean(axis=1,keepdims=True)
                delta=inv@(center@residual if centered else residual)
                for strength in (.125,.25,.5,1):
                    w=(strength*delta).astype('f')
                    rank=score(w)
                    if rank>best[0]:best=rank,w,(centered,scale,desired,strength)
    print('after',best[0],best[2])
    shutil.copytree(base,out,ignore=shutil.ignore_patterns('repair_head.npz'))
    for key in ('prior','weights'):head[key]+=best[1]
    np.savez(out/'repair_head.npz',**head)
    (out/'fit.json').write_text(json.dumps(dict(score=best[0],parameters=best[2],dev=len(dev),train=len(train))))

if __name__=='__main__':fit(*map(Path,sys.argv[1:]))
