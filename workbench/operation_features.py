"""Local lexical residual for the frozen decoder. No training examples at runtime."""
import re
from functools import lru_cache
from pathlib import Path

def terms(text):
    words=re.findall(r"[a-z]+|\d+",re.sub(r"""(["']).*?\1"""," literal ",text.casefold()))
    for word in words:
        key='number' if word.isdigit() else word
        yield key
        padded=' '+key+' '
        for i in range(len(padded)-2):
            yield padded[i:i+3]+'#'

def inputs(x,texts,mean,scale,vocab,idf):
    import numpy as np
    lex=np.zeros((len(x),len(vocab)),dtype='f')
    for row,text in zip(lex,texts):
        for term in terms(text):
            if term in vocab:row[vocab[term]]=1
    def unit(v):
        return v/np.maximum(np.linalg.norm(v,axis=1,keepdims=True),1e-6)
    return np.hstack([unit((x-mean)/scale),unit(lex*idf)])

@lru_cache(maxsize=2)
def weights(ledger):
    import numpy as np
    with np.load(Path(__file__).with_name('event-head.npz' if ledger else 'operation-head.npz'),allow_pickle=False) as doc:
        return {k:doc[k] for k in doc.files}

def proposals(model,tok,texts,base,*,ledger=False):
    import numpy as np
    from transitions import features
    w=weights(ledger)
    if str(w['base'])!=base or not 1<=len(texts)<=12:raise ValueError('incompatible router')
    x=features(model,tok,texts)
    scores=inputs(x,texts,w['mean'],w['scale'],dict(zip(w['terms'].tolist(),range(len(w['terms'])))),w['idf'])@w['projection']
    for row in scores:
        if not np.isfinite(row).all():raise ValueError('invalid logits')
        second,best=np.argsort(row)[-2:]
        yield str(w['labels'][best]),float(row[best]-row[second])
