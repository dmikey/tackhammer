import statistics,time
from inference.collect import load,encode,mx,make_prompt_cache,trim_prompt_cache
from inference.fused import fuse
from inference.prompts import TRAIN
model,tok=load('model')
ids=encode(tok,TRAIN[1])
x=mx.array([ids])
cache=make_prompt_cache(model)
mx.eval(model(x,cache=cache))
ref={}
for kind in ['stock','metal','mlx']:
    if kind=='metal': fuse(model)
    if kind=='mlx':
        for layer in model.layers: layer.mlp.metal=False
    for n in [1,8]:
        batch=x[:,:n]
        times=[]
        for _ in range(18):
            start=time.perf_counter()
            logits=model(batch,cache=cache)
            y=mx.argmax(logits,axis=-1)
            mx.eval(y)
            times.append((time.perf_counter()-start)*1000)
            assert trim_prompt_cache(cache,n)==n
        if kind=='stock': ref[n]=logits
        print(kind,n,round(statistics.median(times[3:]),2),'ms, same argmax',
              mx.array_equal(y,mx.argmax(ref[n],axis=-1)).item(),
              'max abs drift',mx.max(mx.abs(logits-ref[n])).item(),flush=True)
