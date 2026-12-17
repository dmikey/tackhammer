"""Refine guard/abstain evidence without a second base-model call."""
from pathlib import Path
import json,sys,shutil
import numpy as np
from observation_pairs import examples
from residual_head import LABELS, extract, reconcile
from calibrate_boundary import data


def fit(runtime,source,cache,out):
    import engine
    engine.HOME=runtime
    model,tok=engine.resident(True)
    engine.active_bank.select(source)
    out.mkdir(exist_ok=False)
    head=np.load(source/'repair_head.npz')
    mean=head['mean']
    prior=head['prior']
    weights=head['weights']
    margin=float(head['margin'])
    def samples(split):
        pairs=examples(split)
        x=np.stack([extract(model,tok,q) for label,q in pairs])
        return x[:,:-5],x[:,-5:],np.array([LABELS.index(l) for l,q in pairs])
    def accuracy(rows,w):
        x,s,y=rows
        return reconcile(s+(x-mean)@w,s+(x-mean)@(weights+(w-prior)),margin)==y
    x,s,y=samples('train')
    novel=samples('dev')
    dev=data(cache/'dev.npz')
    def loss(rows,w):
        x,s,y=rows
        pred=s+(x-mean)@(weights+(w-prior))
        pred-=pred.max(axis=1,keepdims=True)
        return (np.log(np.exp(pred).sum(axis=1))-pred[np.arange(len(y)),y]).mean()
    base=accuracy(dev,prior)
    train,_,_=data(cache/'train.npz')
    a=np.vstack([x,train])-mean
    ids=[LABELS.index(k) for k in ('guard','abstain')]
    logits=(s+(x-mean)@prior)[:,ids]
    target=np.eye(5)[y][:,ids]*8-logits
    target-=target.mean(1,keepdims=True)
    gram=a@a.T
    best=None
    for reg in (.1,1,5):
        update=a.T@np.linalg.solve(gram+np.eye(len(a))*reg*gram.trace()/len(a),np.pad(target,((0,len(train)),(0,0))))
        for strength in (0,.25,.5,.75,1):
            w=prior.copy()
            w[:,ids]+=strength*update
            ok=accuracy(dev,w)
            if ok.sum()<base.sum() or ok[-24:].sum()<base[-24:].sum():continue
            score=(int(ok.sum()+accuracy(novel,w).sum()),-loss(novel,w)-loss(dev,w),-np.linalg.norm(w-prior))
            if best is None or score>best[0]:best=score,w,[reg,strength]
    for name in ('adapters.safetensors','adapter_config.json'):
        shutil.copyfile(source/name,out/name)
    np.savez(out/'repair_head.npz',weights=weights+(best[1]-prior),prior=best[1],mean=mean,labels=LABELS,margin=margin)
    print('selected',best[2],best[0],loss(novel,prior)+loss(dev,prior))
    test=data(cache/'test.npz')
    probe=samples('probe')
    for name,w in [('old',prior),('new',best[1])]:
        ok=accuracy(test,w)
        print(name,ok[:230].sum(),ok[190:230].sum(),ok[230:].sum(),'probe',accuracy(probe,w).sum())


if __name__=='__main__':
    fit(*map(Path,sys.argv[1:]))
