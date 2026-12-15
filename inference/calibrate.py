"""Measure actual cost surfaces. Each call rolls back to the same context."""
import json, time, statistics, random, gc
from inference.collect import load,mx,trim_prompt_cache
from mlx_lm.models.cache import KVCache,QuantizedKVCache

def cache_for(model,bits,step=64):
    result=[]
    for layer in model.layers:
        c=KVCache() if bits==16 else QuantizedKVCache(group_size=64,bits=bits)
        c.step=step
        result.append(c)
    return result

def precision(model,fp):
    dtype=mx.float16 if fp else mx.bfloat16
    if model.model.norm.weight.dtype!=dtype:
        model.set_dtype(dtype)
        mx.eval(model.parameters())
        mx.clear_cache()

def bench(model,fp,bits,n):
    precision(model,fp)
    cache=cache_for(model,bits)
    ids=(json.loads(open('traces.jsonl').readline())[1]*12)[:n]
    start=time.perf_counter()
    h=model.model(mx.array([ids]),cache=cache)
    first=mx.argmax(model.model.embed_tokens.as_linear(h[:,-1:]),axis=-1).item()
    prefill=(time.perf_counter()-start)*1000
    del h
    costs={}
    for w in [1,2,4,8]:
        times=[]
        for _ in range(5):
            t=time.perf_counter()
            y=mx.argmax(model(mx.array([ids[:w]]),cache=cache),axis=-1).tolist()
            times.append((time.perf_counter()-t)*1000)
            if trim_prompt_cache(cache,w)!=w: raise ValueError('rollback')
        costs[w]=round(statistics.median(times[2:]),3)
    return dict(fp=fp,bits=bits,n=n,cost=costs,kv=sum(c.nbytes for c in cache),live=mx.get_active_memory(),prefill=prefill,first=first)

if __name__=='__main__':
    for path in ['model-fast','model']:
        model,tok=load(path)
        print(path,model.model.norm.weight.dtype,flush=True)
        with open('inference/'+path+'-cost.jsonl','w') as f:
            configs=[(fp,b,n) for n in [40,304] for fp in [0,1] for b in [16,8,4]]
            random.Random(42).shuffle(configs)
            for args in configs:
                r=bench(model,*args)
                print(json.dumps(r),file=f,flush=True)
                print(args,r['cost'],round(r['live']/1e6),flush=True)
        del model,tok
        gc.collect()
        mx.clear_cache()
