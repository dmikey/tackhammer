"""Evaluate frozen weights once on new situations, separate from grouped regressions."""
import json,hashlib
from tiny_experts import FILE,inputs,load,compete,EXPERTS
import numpy as np
from tiny_experts_audit import audit
from tiny_experts_train import extra

def run():
    cases=json.loads(FILE.with_name('tiny_expert_blind.json').read_text())
    prior={tuple(r[:2]) for r in extra()+sum(json.loads(FILE.with_name('tiny_teacher.json').read_text()).values(),[])}
    assert not prior.intersection(tuple(c[:2]) for c in cases)
    assert all(len(c)==7 for c in cases)
    x=inputs([(a,b,q) for a,b,*qs in cases for q in qs])
    *m,risk=load()
    truth=np.tile(np.arange(5),len(cases))
    base=(x@m[0]).argmax(1)
    pred,s=compete(x,m)
    ok=pred==truth
    accept=(1/(1+np.exp(-s@risk))<=.20)&(s[:,2]>=.24)
    return dict(sha256=hashlib.sha256(FILE.read_bytes()).hexdigest(),folds=audit(),
      blind=dict(rows=len(x),without_memory=int(sum(base==truth)),retrieved=int(sum(ok)),
      accepted=int(sum(accept)),accepted_correct=int(sum(accept&ok)),
      helped=int(sum((base!=truth)&ok)),hurt=int(sum((base==truth)&~ok)),
      by_expert={label:int(sum(ok&(truth==j))) for j,label in enumerate(EXPERTS)}))
if __name__=='__main__':print(json.dumps(run(),indent=2))
