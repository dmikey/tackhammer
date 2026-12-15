import json, time, statistics
from mlx_lm import load
from mlx_lm.models.cache import make_prompt_cache, trim_prompt_cache
import mlx.core as mx
from inference.prompts import TRAIN

def encode(tok, question):
    messages=question if isinstance(question,list) else [dict(role='user',content=question)]
    return tok.apply_chat_template(messages,add_generation_prompt=True,tokenize=True,enable_thinking=False)

if __name__=='__main__':
    model,tok=load('model')
    print(mx.device_info())
    ids=encode(tok,TRAIN[0])
    cache=make_prompt_cache(model)
    mx.eval(model(mx.array([ids]),cache=cache))
    costs={}
    for width in [1,2,3,4,5,6,7,8,9]:
        times=[]
        for _ in range(13):
            start=time.perf_counter()
            mx.eval(mx.argmax(model(mx.array([ids[:width]]),cache=cache),axis=-1))
            times.append(time.perf_counter()-start)
            trim_prompt_cache(cache,width)
        costs[width]=statistics.median(times[3:])*1000
        print(width,costs[width])
    json.dump(costs,open('experiments/data/costs.json','w'))
    with open('traces.jsonl','w') as f:
        for i,q in enumerate(TRAIN):
            cache=make_prompt_cache(model)
            ids=encode(tok,q)
            seq=mx.array([ids])
            out=[]
            start=time.perf_counter()
            for _ in range(96):
                seq=mx.argmax(model(seq,cache=cache)[:,-1,:],axis=-1,keepdims=True)
                t=seq.item()
                if t in tok.eos_token_ids: break
                out.append(t)
            print(i,len(out),round(len(out)/(time.perf_counter()-start),2))
            print(json.dumps([ids,out]),file=f,flush=True)
