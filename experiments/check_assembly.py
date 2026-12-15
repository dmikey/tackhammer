"""Synthetic adapters exercise inference only, no fitting or persistent checkpoints."""
from tempfile import TemporaryDirectory
from pathlib import Path
import json
from inference.adapter_bank import AdapterBank,mx
from inference.collect import load,encode
from run import generate
from inference.calibrate import precision
from inference.packed import Packed
from mlx_lm.models.cache import KVCache

model,tok=load('model-fast')
precision(model,1)
bank=AdapterBank(model)
ids=mx.array([encode(tok,'What does a cache do?')])
def logits():
    y=model(ids)[:,-1]
    mx.eval(y)
    return y
base=logits()
mx.random.seed(42)
with TemporaryDirectory() as tmp:
    path=Path(tmp)
    (path/'adapter_config.json').write_text(json.dumps(dict(fine_tune_type='lora',lora_parameters=dict(rank=8,scale=1))))
    weights={}
    for i in range(20,28):
        for proj,out in [('q_proj',2048),('v_proj',1024)]:
            key=f'model.layers.{i}.self_attn.{proj}'
            weights[key+'.lora_a']=mx.random.normal((1024,8))*.01
            weights[key+'.lora_b']=mx.random.normal((8,out))*.01
    mx.save_safetensors(str(path/'adapters.safetensors'),weights)
    size=bank.select(tmp)
    changed=logits()
    assert not mx.array_equal(changed,base).item()
    print('adapter bytes',size,'max logit difference',mx.max(mx.abs(changed-base)).item())
    assert len(generate(model,tok,'Define ice.','stream',6)['ids'])>0
    mx.save_safetensors(str(path/'adapters.safetensors'),{'bad.lora_a':mx.ones((2,2))})
    try: bank.select(tmp)
    except ValueError: pass
    else: raise AssertionError('invalid adapter accepted')
    assert mx.array_equal(changed,logits()).item()
    mx.save_safetensors(str(path/'adapters.safetensors'),{k:mx.zeros_like(v) for k,v in weights.items()})
    bank.select(tmp)
    assert mx.array_equal(base,logits()).item()
    bank.select()
    assert mx.array_equal(base,logits()).item()
    print('invalid swap preserved live adapter, zero swap and base removal restored identical logits')
# Exercise multi-block growth, rollback and overwrite on different K and V.
c=KVCache()
c.step=32
def pair(n):return [mx.random.normal((1,8,n,128)).astype(mx.float16) for _ in range(2)]
a=pair(31)
c.update_and_fetch(*a)
p=Packed(c)
b=pair(128)
p.update_and_fetch(*b)
assert p.trim(6)==6
d=pair(7)
result=p.update_and_fetch(*d)
for i,r in enumerate(result):
    truth=mx.concatenate([a[i],b[i][:,:,:-6,:],d[i]],axis=2)
    ref=mx.dequantize(*mx.quantize(truth,group_size=64,bits=8),group_size=64,bits=8)
    assert mx.array_equal(ref,r).item()
print('packed cache exact after rollback')
