"""Experimental offline rank-8 update on ten rows of Qwen's output projection.
This is a constrained decision head, never a permission or a command.
"""
import json,sys
from pathlib import Path
from collections import Counter
import numpy as np
import mlx.core as mx
from mlx_lm import load
from research_policy import ACTIONS, samples

def features(model,tok,prompt):
    ids=tok.apply_chat_template(prompt,add_generation_prompt=True,enable_thinking=False,tokenize=True,return_dict=False)
    hidden=model.language_model.model(mx.array([ids]))[:,-1,:]
    return np.asarray(hidden.astype(mx.float32))[0]

def main(root,checkpoint):
    model,tok=load(checkpoint)
    letters='ABCDEFGHIJ'
    keys=[tok.encode(x,add_special_tokens=False) for x in letters]
    assert all(len(k)==1 for k in keys)
    mapping=' '.join(k+'='+a for k,a in zip(letters,ACTIONS))
    def build(split):
        rows=[]
        seen=set()
        for domain,row in samples(split):
            messages=row['messages']
            text=messages[1]['content']
            if split!='test' and not text.startswith('Verify ') and split=='train':continue

            seen.add(text.split('. ',1)[-1])
            instr=[dict(role='system',content='Choose the best next action. Reply with one letter. '+mapping),messages[1]]
            rows.append((text,features(model,tok,instr),ACTIONS.index(messages[2]['content'])))
        print(split,len(rows),flush=True)
        return [r[0] for r in rows],np.stack([r[1] for r in rows]),np.array([r[2] for r in rows])
    _,x,y=build('train')
    _,v,w=build('valid')
    text,t,u=build('test')
    # Use the same output projection Qwen uses in normal decoding.
    lm=model.language_model
    project=lm.model.embed_tokens.as_linear if lm.args.tie_word_embeddings else lm.lm_head
    def scores(h):
        return np.concatenate([np.array(project(mx.array(part))[:,[k[0] for k in keys]].astype(mx.float32)) for part in np.array_split(h,10)])
    base=scores(x)
    val=scores(v)
    test=scores(t)
    np.savez(root/'features.npz',x=x,y=y,v=v,w=w,t=t,u=u,base=base,val=val,test=test,text=text)
    fit(root)

def fit(root, finish_penalty=0.):
    data=np.load(root/'features.npz')
    x,y,v,w,t,u,base,val,test,text=[data[k] for k in 'x y v w t u base val test text'.split()]
    # Calibrate the frozen label bias and shared prompt direction on training only.
    mean=x.mean(0)
    scale=x.std(0).clip(.2)
    bias=base.mean(0)
    x,v,t=[(h-mean)/scale for h in (x,v,t)]
    raw=test.copy()
    base,val,test=[s-bias for s in (base,val,test)]
    rng=np.random.default_rng(2026)
    a=rng.normal(0,.005,(x.shape[1],8))
    b=np.zeros((8,len(ACTIONS)))
    best=None
    def metric(pred,target):
        return np.mean([np.mean(pred[target==i]==i) for i in range(len(ACTIONS))])
    for epoch in range(500):
        logits=base+x@a@b
        p=np.exp(logits-logits.max(1,keepdims=True))
        err=(p/p.sum(1,keepdims=True)-np.eye(len(ACTIONS))[y])/len(y)
        da=x.T@(err@b.T)
        db=(x@a).T@err
        a-=.035*da
        b-=.035*db
        if epoch%10==9:
            predictions=(val+v@a@b).argmax(1)
            finish=ACTIONS.index("finish")
            accuracy=metric(predictions,w)-finish_penalty*np.mean((predictions==finish)&(w!=finish))
            if best is None or accuracy>best[0]:best=(accuracy,epoch,a.copy(),b.copy())
    score,epoch,a,b=best
    print('validation',score,'epoch',epoch)
    np.savez(root/'research-head.npz',a=a.astype('float32'),b=b.astype('float32'),mean=mean,scale=scale,bias=bias,actions=ACTIONS)
    for name,logits in [('restricted',raw),('calibrated',test),('rank8',test+t@a@b)]:
        pred=logits.argmax(1)
        print(name,'correct',int((pred==u).sum()),len(u),Counter(ACTIONS[i] for i in pred))
        with (root/(name+'-results.jsonl')).open('w') as f:
            for q,i,j in zip(text,u,pred):
                print(json.dumps(dict(input=q,expected=ACTIONS[i],predicted=ACTIONS[j])),file=f)

if __name__=='__main__':main(Path(sys.argv[1]),sys.argv[2])
