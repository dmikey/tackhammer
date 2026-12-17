"""Interpolate related checkpoints and compare validation families separately."""
from pathlib import Path
import json,sys
import numpy as np
import mlx.core as mx
from mlx_lm import load
from train_plan import question
import plan_multistep
from plan_critic import LABELS
from inference.collect import encode
from inference.adapter_bank import AdapterBank
from mlx_lm.models.base import create_attention_mask


def sweep(d):
    mx.set_cache_limit(128*1024**2)
    model,tok=load(str(Path('model-fast').resolve()))
    head=model.model.embed_tokens(mx.array([tok.encode(k,add_special_tokens=False)[0] for k in LABELS]))
    multi={question(g,p) for g,p,_ in plan_multistep.validation()}
    rows=[json.loads(x)['messages'] for x in (d/'valid.jsonl').read_text().splitlines()]
    ids=[encode(tok,q['content']) for q,a in rows]
    labels=np.array([list(LABELS).index(a['content']) for q,a in rows])
    extra=np.array([q['content'] in multi for q,a in rows])
    assert extra.sum()==128
    bank=AdapterBank(model)
    cache=[]
    for i in range(0,len(ids),8):
        b=ids[i:i+8]
        w=max(map(len,b))
        x=model.model.embed_tokens(mx.array([t+[0]*(w-len(t)) for t in b]))
        mask=create_attention_mask(x)
        for layer in model.layers[:-8]:
            x=layer(x,mask)
        mx.eval(x)
        cache.append((x,mx.array([len(t)-1 for t in b])))
    print('cached',len(cache))
    old,new=[mx.load(str(d/n/'adapters.safetensors')) for n in ('previous','verdict')]
    assert old.keys()==new.keys()
    for step in (0,8,4):
        alpha=step/8
        folder=d/f'mix{step}'
        folder.mkdir(exist_ok=True)
        weights={k:((1-alpha)*old[k]+alpha*new[k]).astype(mx.bfloat16) for k in old}
        mx.save_safetensors(str(folder/'adapters.safetensors'),weights)
        (folder/'adapter_config.json').write_bytes((d/'verdict/adapter_config.json').read_bytes())
        bank.select(folder)
        scores=[]
        for x,pos in cache:
            mask=create_attention_mask(x)
            for layer in model.layers[-8:]:
                x=layer(x,mask)
            logits=model.model.norm(x[mx.arange(len(x)),pos])@head.T
            scores.extend(logits.astype(mx.float32).tolist())
        np.savez(d/f'mix{step}.npz',scores=scores,extra=extra,labels=labels)
        hits=np.argmax(scores,axis=1)==labels
        print(step,hits.sum(),hits[~extra].sum(),hits[extra].sum())


if __name__=='__main__':
    sweep(Path(sys.argv[1]))
