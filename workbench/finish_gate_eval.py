"""Evaluate a separate local verifier on a frozen workflow replay."""
from collections import Counter
import csv
import json
from pathlib import Path
import re
import sys

import mlx.core as mx
from mlx_lm import load
import numpy as np
from research_head import ACTIONS, features
from research_transfer import CASES


def terms(text):
    tokens = re.findall(r"\w+", text.casefold())
    return Counter(tokens + [' '.join(pair) for pair in zip(tokens,tokens[1:])])


def fit_gate(rows):
    train = [r for r in rows if r['split']=='train']
    validation = [r for r in rows if r['split']=='validation']
    document_frequency = Counter()
    for row in train:
        document_frequency.update(terms(row['progress']).keys())
    vocab = {word:i for i,word in enumerate(document_frequency)}
    idf = np.array([np.log((1+len(train))/(1+document_frequency[word]))+1 for word in vocab])
    def encode(text):
        vector = np.zeros(len(vocab))
        for word,count in terms(text).items():
            if word in vocab:
                vector[vocab[word]]=count
        vector *= idf
        return vector/max(1.,np.linalg.norm(vector))
    x=np.stack([encode(r['progress']) for r in train])
    y=np.array([int(r['ready']) for r in train])
    beta=np.zeros(x.shape[1])
    bias=0.
    sigmoid=lambda values:1/(1+np.exp(-values.clip(-20,20)))
    for _ in range(500):
        error=sigmoid(x@beta+bias)-y
        beta-=.8*(x.T@error/len(x)+.005*beta)
        bias-=.8*error.mean()
    def predict(text):
        return float(sigmoid(np.array(encode(text)@beta+bias)))
    scores=[(predict(r['progress']),int(r['ready'])) for r in validation]
    threshold=float(np.nextafter(max(score for score,label in scores if not label),1.))
    return predict,threshold


def run(checkpoint,head):
    with open('readiness.csv',newline='') as f:
        predictor,threshold=fit_gate(list(csv.DictReader(f)))
    p=np.load(head)
    model,tok=load(checkpoint)
    letters='ABCDEFGHIJ'
    mapping=' '.join(k+'='+a for k,a in zip(letters,ACTIONS))
    keys=[tok.encode(x,add_special_tokens=False)[0] for x in letters]
    lm=model.language_model
    project=lm.model.embed_tokens.as_linear if lm.args.tie_word_embeddings else lm.lm_head
    rows=[]
    for task,steps in CASES:
        for label,state in steps:
            messages=[dict(role='system',content='Choose the best next action. Reply with one letter. '+mapping),dict(role='user',content=task+'. '+state)]
            h=features(model,tok,messages)
            raw=np.asarray(project(mx.array(h[None,:]))[0,keys].astype(mx.float32))
            scores=raw-p['bias']+(h-p['mean'])/p['scale']@p['a']@p['b']
            ranking=np.argsort(scores)[::-1]
            base=ACTIONS[ranking[0]]
            ready=predictor(state)
            gated=ACTIONS[ranking[1]] if base=='finish' and ready<threshold else base
            rows.append(dict(task=task,state=state,expected=label,base=base,gated=gated,readiness=ready))
    Path('gate-replay.json').write_text(json.dumps(dict(threshold=threshold,rows=rows),indent=2))
    for key in ('base','gated'):
        print(key,sum(row[key]==row['expected'] for row in rows),'of',len(rows),
              'false finishes',sum(row[key]=='finish' and row['expected']!='finish' for row in rows))

if __name__=='__main__':
    run(*sys.argv[1:])
