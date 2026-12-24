"""Advice-only expert competition. No history is persisted at runtime."""
from functools import lru_cache
from pathlib import Path
import re
import numpy as np
from tiny_policy import features, predict, weights

FILE=Path(__file__).with_suffix('.npz')
EXPERTS=('recall','edit','explain','fresh','follow')
HINTS=('Quote only the requested prior detail. Check the speaker and avoid guessing.',
       'Revise the existing draft directly, preserving facts and constraints.',
       'Explain the reasoning behind the earlier choice with a concrete consequence.',
       '', 'Use the prior subject to answer the new question directly. Avoid repeating the previous reply.')

def inputs(rows):
    """Match conversational structure across domains without storing text vectors."""
    from vectors import encoder
    q=[t[:400].lower().strip() for a,b,t,*_ in rows]
    users=[a[:600] for a,b,*_ in rows]
    replies=[b[:600] for a,b,*_ in rows]
    x=features(q,users)
    vec=encoder()
    a=vec.encode(replies)
    both=vec.encode([u+' '+v for u,v in zip(users,replies)])
    sim=(x[:,:256]*both).sum(1)
    reply=(x[:,:256]*a).sum(1)
    patterns=[
        r'^(?:why|how come)\b',r'\b(?:reasons?|reasoning|rationale|justify|prefer\w*|motiv\w*|advantage\w*|instead of|rather than|basis|behind)\b',
        r'\b(?:should|could|would|might|ought|recommend|next|else|best|easiest)\b',
        r'\b(?:can|may|will|if)\b',r'\b(?:did|was|were|had|said|again|before|previously|supposed|chosen|original\w*)\b',
        r'^(?:what|which|where|when|who|how many|how much|how long)\b',r'^how\b',
        r'\b(?:i|we|you|my|our|your)\b',r'\b(?:this|that|it|them|its|those|these|their|there|here)\b',
        r'\?$',r'^(?:remind|repeat|recall|recap)\b',r'\b(?:mention\w*|suggested|picked|posted|listed|specified|according to)\b',
        r'^(?:who|when|where|which|what|how|why|can|could|is|are|should|might|may|do|does|did|will|would)\b',
        r'\b(?:of|the|on|in|at)\b',r'\b(?:second|first|last|both|earlier|after|before|later)\b',
        r'\b(?:more|less|without|keep|instead|but|into|shorter|longer)\b',
        r'^what (?:makes?|made|led|drove|prompted|inspired|influenced|motivated|convinced|tipped)\b',
        r'\b(?:who|what|which|when|where|how)\b.*\b(?:do|does|can|could|should|would|may|might|will) (?:i|we|they)\b',
        r'\b(?:could|can|may|should|would|might|will|must|ought)\b.*\b(?:a|the|some|their|an|to|for|of|with|without|in)\b',
        r'\b(?:according to|remind|repeat|recap|original|originally|again|previously|earlier)\b',
        r'^(?:what|which|where|when|who)\b.*\b(?:second|third|first|last|next|prior|before|after|original|mentioned|said|previous)\b',
        r'\b(?:good|best|better|suit\w*|appropriate|ideal|safest|easiest|possible|helpful)\b',
        r'^why\b.*\b(?:you|this|that|these|those|it|we|instead|over|rather)\b',
        r'^how (?:do|can|would|could|should|might) (?:i|we)\b',
        r'\b(?:first|second|third|fourth|fifth|sixth|last|next|previous|final|\d+(?:st|nd|rd|th))\b',
        r'\b(?:which|what)\b.*\b(?:would|suit\w*|fits?|appropriate|suitable|best|good|useful|ideal)\b',
        r'\b(?:according to|as (?:written|stated|noted)|per (?:your|the)|in (?:the|your) (?:draft|plan|list|text|response|message|answer))\b',
        r'^(?:which|what|who)\b.*\b(?:comes?|goes?|appears?|is|was|runs?|starts?|ends?|happens?) (?:first|second|third|fourth|fifth|last|next|before|after|\d+(?:st|nd|rd|th))\b',
        r'^(?:name|convert|define|list|describe|explain|tell|suggest|calculate|identify|teach)\b']
    flags=np.array([[float(bool(re.search(f,t))) for f in patterns] for t in q])
    stop=set('a an and as at be by do does did for from has have how in is it its of on or our that the this to was we what when where which who why with you your'.split())
    def terms(t):return {w[:5] for w in re.findall(r"[a-z]+",t.lower()) if len(w)>2 and w not in stop}
    shared=np.array([[bool(terms(t)&terms(u)),bool(terms(t)&terms(v))] for t,u,v in zip(q,users,replies)])
    s=np.column_stack([x[:,-3],reply,sim])
    link=np.tanh((sim-.16)*6)
    # Tense and discourse roles transfer across subjects even when names change.
    motive=flags[:,[0,1,16]].max(1)
    interrogative=flags[:,12]
    past=flags[:,4]
    deictic=flags[:,[7,8,19,20]].max(1)
    modal=flags[:,[2,3]].max(1)
    cross=np.column_stack((motive,interrogative,past,deictic,modal,
                           past*deictic,interrogative*(1-motive),
                           flags[:,5]*(1-modal)*(1-motive),flags[:,6]*(1-motive),
                           flags[:,5]*past,flags[:,5]*deictic*(1-modal)))
    g=np.column_stack((np.ones(len(q)),flags,shared,s*2,link,flags*link[:,None],
                        cross,cross*link[:,None])).astype('f')
    return g/np.maximum(.001,np.linalg.norm(g,axis=1,keepdims=True))

def compete(x,m):
    w,bank,labels=m
    score=x@w
    sim=x@bank.T
    idx=np.argsort(-sim,axis=1)[:,:4]
    hits=np.take_along_axis(sim,idx,axis=1)
    weight=np.exp(20*(hits-hits[:,0:1]))
    weight/=weight.sum(1,keepdims=True)
    vote=(labels[idx]*weight[:,:,None]).sum(1)*np.clip((hits[:,0:1]-.65)*3,0,1)
    # Only adjust close decisions where multiple nearby situations agree.
    final=score+.18*vote*(vote.max(1,keepdims=True)>.4)
    best=final.argmax(1)
    a=np.sort(final,axis=1)
    signals=np.column_stack((np.ones(len(x)),a[:,-1],a[:,-1]-a[:,-2],hits[:,0],
                             vote.max(1),best==score.argmax(1),best==labels[idx[:,0]].argmax(1)))
    return best,signals

@lru_cache(maxsize=1)
def load():
    with np.load(FILE,allow_pickle=False) as f:
        data=tuple(f[k] for k in ('w','bank','labels','risk'))
    if not all(np.isfinite(a).all() for a in data):raise ValueError('Invalid expert model')
    return data

def decide(prompt,history):
    if not history or not prompt or len(prompt)>400 or prompt.lstrip().startswith('/'):return ''
    row=history[-1]
    if not isinstance(row,dict) or row.get('outcome')=='needs-work' or any(row.get(k) for k in
        ('pending_tool','observation','source_paths','timer_setup','attachments','origin_chat')):return ''
    try:
        x=inputs([(row.get('user') or '',row.get('assistant') or '',prompt)])
        *m,risk=load()
        best,s=compete(x,m)
        error=1/(1+np.exp(-np.clip(s@risk,-30,30)))
        if error[0]>.20 or s[0,2]<.24:return ''
        return HINTS[int(best[0])]
    except (ValueError,TypeError,KeyError,IndexError,OSError,EOFError,RuntimeError):return ''
