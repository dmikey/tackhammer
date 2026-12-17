"""Use one Qwen forward pass with a calibrated fallback on disputed guard calls."""
import sys,shutil,json
from pathlib import Path
import numpy as np
from residual_head import LABELS, reconcile


def fit(old,new,cache,out):
    if (old/'adapters.safetensors').read_bytes()!=(new/'adapters.safetensors').read_bytes():
        raise ValueError('Different hidden-state sources')
    a,b=[np.load(p/'repair_head.npz') for p in (old,new)]
    assert np.array_equal(a['mean'],b['mean']) and tuple(a['labels'])==tuple(b['labels'])==LABELS
    def scores(split):
        data=np.load(cache/(split+'.npz'))
        features=data['h']-a['mean']
        return data['y'],*[data['logits']+features@head['weights'] for head in (a,b)]
    y,prior,current=scores('dev')
    guard=y==LABELS.index('guard')
    best=None
    for margin in (0,.5,1,2,4,8,16,32):
        hits=reconcile(prior,current,margin)==y
        rank=(int(hits.sum()+hits[guard].sum()),int(hits[guard].sum()),-margin)
        if best is None or rank>best:best=rank
    margin=-best[-1]
    out.mkdir(exist_ok=False)
    for f in ('adapters.safetensors','adapter_config.json'):
        shutil.copyfile(old/f,out/f)
    np.savez(out/'repair_head.npz',weights=b['weights'],prior=a['weights'],mean=a['mean'],labels=LABELS,margin=margin)
    print('dev',best)
    y,prior,current=scores('test')
    for name,pred in [('reference',prior.argmax(1)),('candidate',reconcile(prior,current,margin))]:
        good=pred==y
        print(name,good[:230].sum(),good[190:230].sum(),good[230:].sum())


if __name__=='__main__':
    fit(*map(Path,sys.argv[1:]))
