"""Fit on synthetic cases only. Report held-out batch performance."""
import json
from pathlib import Path
import numpy as np
from action_judge import features,LABELS,FILE

def data(path):
    rows=json.loads(Path(path).read_text())
    assert all(len(r)==4 and all(isinstance(v,str) and v.strip() for v in r) and r[1] in LABELS for r in rows)
    assert len(set(r[0].casefold() for r in rows))==len(rows)
    x=features([r[0] for r in rows])
    a=features([r[0] for r in rows for _ in range(2)],[v for r in rows for v in r[2:]])
    return x,np.eye(len(LABELS))[ [LABELS.index(r[1]) for r in rows] ],a,np.tile([-1.,1.],len(rows))

def fit(x,y,scale,reg):
    # Fold the embedding scale back into the exported coefficients.
    weights=np.ones(x.shape[1],dtype='f')
    weights[:256]=scale
    z=x*weights
    matrix=z.T@np.linalg.solve(z@z.T+reg*np.eye(len(x)),y)
    return (matrix*weights.reshape((-1,)+(1,)*(matrix.ndim-1))).astype('f')

def select(batches,column):
    folds=[row[column:column+2] for row in batches]
    def score(params):
        correct=0
        for i,(u,v) in enumerate(folds):
            x,y=map(np.concatenate,zip(*(fold for j,fold in enumerate(folds) if i!=j)))
            out=u@fit(x,y,*params)
            correct+=int(sum(out.argmax(1)==v.argmax(1)) if column==0 else sum(np.sign(out)==v))
        return correct
    best=max(((s,r) for s in (.25,.5,1,1.5,2) for r in (.05,.2,.6,2,5)),key=score)
    print('cross-validation',column,score(best),best)
    return fit(*map(np.concatenate,zip(*folds)),*best)

if __name__=='__main__':
    root=Path(__file__).parent/'training'/'actions'
    train=sorted((root/'v2').glob('*/*.json'))
    test=sorted(root.glob('*.json'))
    def joined(paths):
        return tuple(map(np.concatenate,zip(*(data(p) for p in paths))))
    def prompts(paths):
        return [' '.join(r[0].casefold().split()) for p in paths for r in json.loads(p.read_text())]
    assert train and test and not set(prompts(train)).intersection(prompts(test))
    batches=list(map(data,train))
    u,v,c,d=joined(test)
    action,completion=select(batches,0),select(batches,2)
    print('held out action',sum((u@action).argmax(1)==v.argmax(1)),len(u),'completion',sum(np.sign(c@completion)==d),len(c))
    np.savez(FILE,action=action,completion=completion)
