"""CPU expression selector trained on independent synthetic operation examples."""
import ast
import hashlib
import json
from pathlib import Path
import re
import numpy as np


def vector(prompt, width=4096):
    goal = prompt.split('Goal: ',1)[1].lower()
    words = re.findall(r'[a-z0-9_]+|[^\w\s.,]',goal)
    features = [('word:'+word,1.) for word in words]
    features.extend(('bi:'+a+' '+b,.85) for a,b in zip(words,words[1:]))
    for word in words:
        word = '^'+word+'$'
        features.extend((word[i:i+3],.35) for i in range(len(word)-2))
    v = np.zeros(width,dtype=np.float32)
    for name,weight in features:
        code = int.from_bytes(hashlib.blake2s(name.encode(),digest_size=4).digest(),'little')
        v[code%width] += weight if code<2**31 else -weight
    return v/max(float(np.linalg.norm(v)),1e-6)


def expression_inputs(text):
    tree=ast.parse(text,mode='eval')
    calls={n.func for n in ast.walk(tree) if isinstance(n,ast.Call)}
    return {n.id for n in ast.walk(tree) if isinstance(n,ast.Name) and n not in calls}


class Selector:
    def __init__(self,labels,weights):
        self.labels=labels
        self.weights=weights
        self.bindings=[expression_inputs(label) for label in labels]

    @classmethod
    def fit(cls,rows):
        prompts,answers=zip(*[(m['content'] for m in r['messages']) for r in rows])
        labels=sorted(set(answers))
        x=np.stack([vector(p) for p in prompts])
        y=np.eye(len(labels),dtype=np.float32)[[labels.index(a) for a in answers]]
        kernel=x@x.T
        kernel.flat[::len(x)+1]+=.35
        return cls(labels,(x.T@np.linalg.solve(kernel,y)).astype('float32'))

    def predict(self,prompt):
        expected=set(prompt.split(' using ',1)[1].split('. Goal:',1)[0].split(', '))
        scores=vector(prompt)@self.weights
        valid=[i for i,names in enumerate(self.bindings) if names==expected]
        if not valid:
            return '',0.,0.
        order=sorted(valid,key=lambda i:-scores[i])
        a=order[0]
        return self.labels[a],float(scores[a]),float(scores[a]-scores[order[1]]) if len(order)>1 else 0.


def read(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def experiment(folder,out):
    import time
    from intent_expression import prepare,restore
    rows=read(folder/'intent/data/train.jsonl')
    start=time.perf_counter()
    model=Selector.fit(rows)
    out.mkdir(parents=True,exist_ok=True)
    with (out/'selector.npz').open('xb') as f:
        np.savez_compressed(f,labels=model.labels,weights=model.weights)
    print('fit',len(rows),len(model.labels),'labels',round(time.perf_counter()-start,2),'seconds',
          (out/'selector.npz').stat().st_size,'bytes')
    trained={r['messages'][0]['content'] for r in rows}
    for group in ['evaluated','judgment','contrast','boundaries']:
        original=read(folder/('../verified/test.jsonl' if group=='evaluated' else group+'/transfer.jsonl'))
        prior=read(folder/'intent'/(group+'.jsonl'))
        counts={}
        latencies=[]
        overlap=0
        for row,base in zip(original,prior,strict=True):
            question,mapping,old=prepare(row['messages'][0]['content'])
            if base['prompt']!=question:
                raise ValueError('Different evaluation inputs')
            if question in trained:
                overlap+=1
                continue
            tick=time.perf_counter()
            label,score,gap=model.predict(question)
            latencies.append(time.perf_counter()-tick)
            proposed=restore(label,mapping,old) if label else ''
            # Conservative fallback only when restore rejected the model's output.
            combined=base['reply'] or (proposed if score>=.25 and gap>=.1 else '')
            target=ast.unparse(ast.parse(row['messages'][1]['content'],mode='eval'))
            key='skip' if target=='SKIP' else 'edit'
            counts.setdefault(key,np.zeros(4,dtype=int))
            counts[key]+=[1,base['reply']==target,proposed==target,combined==target]
        print(group,'excluded',overlap,'n, adapter, selector, fallback',
              {k:v.tolist() for k,v in counts.items()},'median us',round(np.median(latencies)*1e6))


if __name__=='__main__':
    import sys
    experiment(Path(sys.argv[1]),Path(sys.argv[2]))


def mix(rows):
    """Resolve ambiguity by excluding conflicting training inputs."""
    groups={}
    for r in rows:
        q,a=(m['content'] for m in r['messages'])
        groups.setdefault(q,set()).add(a)
    return [dict(messages=[dict(content=q),dict(content=next(iter(answers)))])
            for q,answers in groups.items() if len(answers)==1]


def calibrate(rows):
    """Select a margin from out-of-fold predictions on synthetic training only."""
    rng=np.random.default_rng(43)
    folds=rng.permutation(len(rows))%5
    samples=[]
    for k in range(5):
        model=Selector.fit([r for i,r in enumerate(rows) if folds[i]!=k])
        for i,r in enumerate(rows):
            if folds[i]!=k:
                continue
            q,a=(m['content'] for m in r['messages'])
            label,score,gap=model.predict(q)
            samples.append((min(score,gap),label==a))
    return margin_threshold(samples)


def margin_threshold(samples):
    # Inference accepts every prediction at the threshold, including tied errors.
    from itertools import groupby
    correct=n=0
    threshold=None
    for margin,group in groupby(sorted(samples,reverse=True),key=lambda row:row[0]):
        for _,ok in group:
            n+=1
            correct+=ok
        if n>=100 and correct/n>=.985 and margin>0:
            threshold=margin
    return threshold


def evaluate_groups(folder, adapter, model, threshold):
    from intent_expression import prepare,restore
    for group in ['evaluated','judgment','contrast','boundaries']:
        original=read(folder/('../verified/test.jsonl' if group=='evaluated' else group+'/transfer.jsonl'))
        baseline=read(adapter/(group+'.jsonl'))
        totals={}
        for row,base in zip(original,baseline,strict=True):
            q,mapping,old=prepare(row['messages'][0]['content'])
            if q!=base['prompt']:
                raise ValueError('Input mismatch')
            label,score,gap=model.predict(q)
            accepted=bool(label and threshold is not None and min(score,gap)>=threshold)
            answer=restore(label,mapping,old) if accepted else base['reply']
            target=ast.unparse(ast.parse(row['messages'][1]['content'],mode='eval'))
            key='skip' if target=='SKIP' else 'edit'
            totals.setdefault(key,np.zeros(6,dtype=int))
            right=base['reply']==target
            totals[key]+=[1,right,accepted,answer==target,not right and answer==target,right and answer!=target]
        print(group,'n adapter selected combined gains regressions',
              {k:v.tolist() for k,v in totals.items()})
