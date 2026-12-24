"""Experimental routing only. Never runs an action or changes permissions."""
from pathlib import Path
from functools import lru_cache

GUIDANCE={
    'code':'Trace the original expression and its types, then apply the new operation to the requested intermediate value.',
    'quantity':'Identify which numbers count units and which count groups. Recalculate after each change. Return the evaluated value.',
    'edit':'Start with the previous text. Preserve spelling, order, punctuation and case outside the requested edit.'
}

@lru_cache(maxsize=1)
def weights():
    import numpy as np
    with np.load(Path(__file__).with_name('route_delta.npz'),allow_pickle=False) as archive:
        return tuple(archive[key] for key in ('A','B','mean','scale','labels'))

def suggest(model,tok,prior,current):
    if not prior or len(prior)+len(current)>600:
        return
    import mlx.core as mx
    import numpy as np
    A,B,mean,scale,ids=weights()
    message='Classify the task using its previous context. Answer A for programming, B for arithmetic with quantities, C for editing prose. Output just the letter.\nPrevious: '+prior+' Current: '+current
    tokens=tok.apply_chat_template([dict(role='user',content=message)],add_generation_prompt=True,enable_thinking=False,tokenize=True)
    if len(tokens)>240:
        return
    lm=getattr(model,'language_model',model)
    h=lm.model(mx.array([tokens]))[:,-1,:]
    z=(lm.lm_head(h) if hasattr(lm,'lm_head') else lm.model.embed_tokens.as_linear(h))[:,mx.array(ids.tolist())]
    mx.eval(h,z)
    scores=np.array(z.astype(mx.float32))+((np.array(h.astype(mx.float32))-mean)/scale)@A@B
    ranked=np.sort(scores.ravel())
    if np.isfinite(ranked).all() and ranked[-1]-ranked[-2]>=2:
        return tuple(GUIDANCE)[int(scores.argmax())]
