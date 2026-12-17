"""Fit a five-output additive low-rank update to Qwen's frozen decision logits."""
from pathlib import Path
import sys,json,random,hashlib
import numpy as np
LABELS=('guard','callee','siblings','protocol','abstain')

def extract(model,tok,q):
    from run import bounded_prefill,Plan,precision,cache_for
    from inference.collect import encode,mx
    ids=list(encode(tok,'Next repair: '+q[:500]))
    plan=Plan(len(model.layers)==28,ids,'stream')
    precision(model,plan.fp)
    cache=cache_for(model,16,plan.step)
    h=bounded_prefill(model,mx.array([ids]),cache,3)[0,-1]
    indices=[tok.encode(l,add_special_tokens=False)[0] for l in LABELS]
    logits=model.model.embed_tokens.as_linear(h[None,:])[0,mx.array(indices)]
    return np.asarray(mx.concatenate([h,logits]).astype(mx.float32))

def main(runtime,adapter,out,threshold=False):
    import engine,guard_teacher,trace_teacher,type_teacher,repair_teacher,repair_calibration,repair_lessons,absence_teacher,clean_teacher
    from clean_eval import evaluation_rows
    from clean_context import compact
    rng=random.Random(413)
    train=[]
    dev=[]
    for f in [guard_teacher.examples,trace_teacher.examples,type_teacher.examples,repair_teacher.examples,repair_teacher.concise_examples,repair_calibration.examples,absence_teacher.examples,clean_teacher.examples]:
        train+=rng.sample(f('train'),min(48,len(f('train'))))
        dev+=rng.sample(f('dev'),min(15,len(f('dev'))))
    if threshold:
        import threshold_teacher
        train+=list(threshold_teacher.examples('train'))+repair_calibration.examples('train')[:10]
        dev+=list(threshold_teacher.examples('dev'))
    train=list(dict.fromkeys(train+type_teacher.dispatch_examples('train')))
    dev=list(dict.fromkeys(dev))
    test=evaluation_rows()
    seen=set()
    for split in (train,dev,test):
        keys={compact(q) for _,q in split}
        assert not seen & keys
        seen.update(keys)
    engine.HOME=runtime
    model,tok=engine.resident(True)
    engine.active_bank.select(adapter)
    def features(split,name):
        rows=[]
        for i,(l,q) in enumerate(split):
            rows.append(extract(model,tok,q))
            if i%50==0: print(name,i,len(split),flush=True)
        x=np.stack(rows)
        y=np.array([LABELS.index(l) for l,q in split])
        np.savez(out/(name+'.npz'),h=x[:,:-5],logits=x[:,-5:],y=y)
        return x[:,:-5],x[:,-5:],y
    h,s,y=features(train,'train')
    d,t,z=features(dev,'dev')
    # Fit a rank <= 5 residual on training rows only. Select strength by dev.
    mean=h.mean(0)
    h=h-mean
    d=d-mean
    gram=h@h.T
    scale=np.trace(gram)/len(h)
    best=(-1,None)
    for target in (3,6,10):
        error=np.eye(5)[y]*target-(s-s.mean(1,keepdims=True))
        for reg in (0.1,1,5,20):
            w=h.T@np.linalg.solve(gram+np.eye(len(h))*scale*reg,error)
            for alpha in (0,0.25,0.5,0.75,1):
                m=w*alpha
                correct=(t+d@m).argmax(1)==z
                score=int(correct.sum())
                if threshold:
                    score+=int(correct[-len(list(threshold_teacher.examples('dev'))):].sum())
                if score>best[0]:best=(score,(m,target,reg,alpha))
    m,target,reg,alpha=best[1]
    np.savez(out/'head.npz',weights=m.astype('f'),mean=mean,labels=LABELS)
    print('dev',len(z),int((t.argmax(1)==z).sum()),best[0],target,reg,alpha,flush=True)
    a,b,c=features(test,'test')
    pred=(b+(a-mean)@m.astype('f')).argmax(1)
    print('scores',[(int((p[:230]==c[:230]).sum()),int((p[230:]==c[230:]).sum())) for p in [b.argmax(1),pred]],flush=True)

if __name__=='__main__':main(*map(Path,sys.argv[1:4]),threshold='--threshold' in sys.argv[4:])


def reconcile(prior,current,margin):
    guard=LABELS.index('guard')
    disputed=(prior.argmax(axis=-1)==guard)&(current.max(axis=-1)-current[...,guard]<=margin)
    return np.where(disputed,guard,current.argmax(axis=-1))


def predict(model,tok,report,head):
    with np.load(head,allow_pickle=False) as data:
        weights,mean=data['weights'],data['mean']
        prior=data.get('prior')
        if prior is not None:
            margin=float(data['margin'])
            if prior.shape!=weights.shape or not np.isfinite(margin) or margin<0:
                raise ValueError('Invalid consensus head')
        if tuple(data['labels'])!=LABELS or weights.shape!=(len(mean),len(LABELS)):
            raise ValueError('Incompatible routing head')
    row=extract(model,tok,report)
    logits=row[-len(LABELS):]+(row[:-len(LABELS)]-mean)@weights
    if prior is not None:
        reference=row[-len(LABELS):]+(row[:-len(LABELS)]-mean)@prior
        if not (np.isfinite(reference).all() and np.isfinite(logits).all()):
            return 'abstain'
        return LABELS[int(reconcile(reference,logits,margin))]
    return LABELS[int(logits.argmax())] if np.isfinite(logits).all() else 'abstain'
