"""Compare guidance with and without retrieval on grouped, synthetic labels."""
import json
import numpy as np
from tiny_experts import FILE,EXPERTS,inputs,compete
from tiny_experts_train import train,extra

def audit():
    batches=json.loads(FILE.with_name('tiny_teacher.json').read_text())
    grouped={}
    for b in batches.values():
        for a,b0,q,k in b:
            grouped.setdefault((a,b0),[]).append((a,b0,q,k))
    assert all(sorted(r[3] for r in group)==sorted(EXPERTS) for group in grouped.values())
    rows=sum(grouped.values(),[])
    size=len(rows)
    assert not ({r[:2] for r in extra()} & set(grouped))
    rows.extend(extra())
    x=inputs(rows)
    y=np.eye(len(EXPERTS),dtype='f')[[EXPERTS.index(r[-1]) for r in rows]]
    folds=[]
    for fold in range(3):
        test=(np.arange(len(rows))//5%3==fold)&(np.arange(len(rows))<size)
        *m,risk=train(x[~test],y[~test])
        plain=(x[test]@m[0]).argmax(1)
        truth=y[test].argmax(1)
        pred,signals=compete(x[test],m)
        accept=(1/(1+np.exp(-signals@risk))<=.20)&(signals[:,2]>=.24)
        folds.append(dict(fold=fold,rows=len(pred),without_memory=int(sum(plain==truth)),
            retrieved=int(sum(pred==truth)),accepted=int(sum(accept)),
            accepted_correct=int(sum(accept&(pred==truth))),abstained_errors=int(sum(~accept&(pred!=truth))),
            improved=int(sum((plain!=truth)&(pred==truth))),worsened=int(sum((plain==truth)&(pred!=truth)))))
    return folds

if __name__=='__main__':print(json.dumps(audit(),indent=2))
