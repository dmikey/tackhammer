"""Grouped out-of-fold risk estimation for five candidate routing strategies."""
from tiny_experts import *
import json

def extra():
    batches=json.loads(FILE.with_name('tiny_expert_supplement.json').read_text())
    rows=[]
    for batch in batches.values():
        for a,b,*qs in batch:
            assert len(qs)==len(EXPERTS)
            rows.extend((a,b,q,label) for q,label in zip(qs,EXPERTS))
    # Match forms that can share vocabulary but have different discourse functions.
    scenarios=[('poetry reading','poet','audience'),('relay','runner','team'),
               ('science fair','exhibit','visitor'),('cookbook','recipe','cook'),
               ('software release','feature','developer'),('awards ceremony','award','host'),
               ('exhibit','painting','collector'),('conference','speaker','committee')]
    for event,item,person in scenarios:
        for rank,question in [('first','How do I prepare for the {event}?'),
                              ('last','What activity would suit a {person}?'),
                              ('third','How can I contact that {person}?'),
                              ('second','What type of gift works for a {person}?'),
                              ('fourth','How do we get to the {event}?'),
                              ('next','What approach fits a {person} with little time?')]:
            prior=f'Plan the {event} program.'
            answer=f'The {item} selected by the {person} goes {rank}.'
            recall={'first':f'According to your program which {item} opens?',
                    'last':f'Who closes the {event} according to the plan?',
                    'next':f'Which {item} is next?', 'second':f'What is second?',
                    'third':f'What appears third?', 'fourth':f'Which {item} goes fourth?'}[rank]
            for k,q in zip(EXPERTS,[recall,f'Move the {item} to the beginning.',
                     f'Why put that {item} there?', f'Name a {person} from ancient Greece.',
                     question.format(event=event,person=person)]):
                rows.append((prior,answer,q,k))
    return rows

def fit(x,y):
    def solve(a,b):
        return np.linalg.solve(a.T@a+.15*np.eye(a.shape[1]),a.T@b)
    w=solve(x,y)
    # Store only examples whose strategy was recovered without its own situation.
    ok=np.zeros(len(y),bool)
    for k in range(4):
        mask=np.arange(len(y))//5%4==k
        ok[mask]=(x[mask]@solve(x[~mask],y[~mask])).argmax(1)==y[mask].argmax(1)
    # Keep a diverse, balanced bank rather than many near-duplicate neighbors.
    indices=[]
    for label in range(y.shape[1]):
        ids=np.flatnonzero(ok & (y[:,label]==1))
        if not len(ids):continue
        vectors=x[ids]
        closest=np.full(len(ids),-1.)
        j=int(np.argmax(vectors@vectors.mean(0)))
        for _ in range(min(100,len(ids))):
            indices.append(ids[j])
            closest=np.maximum(closest,vectors@vectors[j])
            j=int(np.argmin(closest))
            if closest[j]>.995:break
    return w.astype('f'),x[indices],y[indices]

def train(x,y):
    evidence=[]
    for k in range(4):
        mask=np.arange(len(y))//5%4==k
        best,s=compete(x[mask],fit(x[~mask],y[~mask]))
        evidence.append(np.column_stack((s,best!=y[mask].argmax(1))))
    e=np.vstack(evidence)
    s,t=e[:,:-1],e[:,-1]
    r=np.zeros(s.shape[1])
    for _ in range(1500):
        r-=.3*(s.T@(1/(1+np.exp(-s@r))-t)+.1*r)/len(t)
    return *fit(x,y),r.astype('f')

if __name__=='__main__':
    batches=json.loads(FILE.with_name('tiny_teacher.json').read_text())
    rows=[]
    for batch in batches.values():
        groups={}
        for a,b,c,k in batch:groups.setdefault((a,b),[]).append((a,b,c,k))
        for g in groups.values():
            assert sorted(r[-1] for r in g)==sorted(EXPERTS)
            rows.extend(g)
    rows.extend(extra())
    x=inputs(rows)
    y=np.eye(len(EXPERTS),dtype='f')[[EXPERTS.index(r[-1]) for r in rows]]
    p=(np.arange(len(x))//5%3==0)&(np.arange(len(x))<len(rows)-len(extra()))
    *m,r=train(x[~p],y[~p])
    best,s=compete(x[p],m)
    correct=best==y[p].argmax(1)
    accept=(1/(1+np.exp(-s@r))<=.20)&(s[:,2]>=.24)
    print('held out',correct.sum(),len(best),'accepted',correct[accept].sum(),accept.sum())
    w,bank,labels,r=train(x,y)
    np.savez(FILE,w=w,bank=bank,labels=labels,risk=r)
    print('stored',len(bank),'bytes',FILE.stat().st_size)
