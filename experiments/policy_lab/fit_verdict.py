"""Train only the runtime's four-way decision using frozen Qwen prefixes."""
from pathlib import Path
import json,sys,random,time
root=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(root/'workbench'),str(root)]
from plan_critic import LABELS
from inference.collect import encode
import mlx.core as mx
import mlx.nn as nn
import mlx.optimizers as optim
from mlx.utils import tree_flatten
from mlx_lm import load
from mlx_lm.models.base import create_attention_mask
from mlx_lm.tuner.utils import linear_to_lora_layers

def fit(d,initial=None):
    mx.random.seed(173)
    rng=random.Random(173)
    mx.set_cache_limit(128*1024**2)
    model,tok=load(str(Path('model-fast').resolve()))
    assert model.args.tie_word_embeddings
    labels=list(LABELS)
    keys=[tok.encode(x,add_special_tokens=False)[0] for x in labels]
    assert len(set(keys))==len(labels)
    head=model.model.embed_tokens(mx.array(keys))
    cfg=dict(fine_tune_type='lora',num_layers=8,lora_parameters=dict(rank=8,scale=6.,dropout=0.,keys=['self_attn.q_proj','self_attn.v_proj','mlp.up_proj']))
    model.freeze()
    linear_to_lora_layers(model,8,cfg['lora_parameters'])
    if initial:
        if json.loads((initial/'adapter_config.json').read_text())!=cfg:
            raise ValueError('Incompatible starting configuration')
        params=mx.load(str(initial/'adapters.safetensors'))
        assert params.keys()==dict(tree_flatten(model.trainable_parameters())).keys()
        model.load_weights(list(params.items()),strict=False)
    def batches(split):
        rows=[json.loads(line)['messages'] for line in (d/(split+'.jsonl')).read_text().splitlines()]
        ids=[encode(tok,q['content']) for q,a in rows]
        width=max(map(len,ids))
        assert width<=192
        print(split,len(rows),width)
        result=[]
        for start in range(0,len(ids),8):
            batch=ids[start:start+8]
            x=model.model.embed_tokens(mx.array([s+[0]*(width-len(s)) for s in batch]))
            mask=create_attention_mask(x)
            for layer in model.layers[:-8]:
                x=layer(x,mask)
            mx.eval(x)
            result.append((x,mx.array([len(s)-1 for s in batch]),mx.array([labels.index(a['content']) for q,a in rows[start:start+8]])))
            if start%320==0:print('cached',start)
        return result
    def logits(model,x,pos):
        mask=create_attention_mask(x)
        for layer in model.layers[-8:]:
            x=layer(x,mask)
        return (model.model.norm(x[mx.arange(len(x)),pos])@head.T).astype(mx.float32)
    def loss(model,x,pos,y):
        return nn.losses.cross_entropy(logits(model,x,pos),y,reduction='mean')
    train,valid=batches('train'),batches('valid')
    opt=optim.AdamW(learning_rate=0.00004 if initial else 0.00008)
    grad=nn.value_and_grad(model,loss)
    out=d/'verdict'
    out.mkdir(exist_ok=True)
    (out/'adapter_config.json').write_text(json.dumps(cfg))
    best=-1
    for epoch in range(1 if initial else 3):
        rng.shuffle(train)
        for step,batch in enumerate(train,1):
            value,g=grad(model,*batch)
            opt.update(model,g)
            mx.eval(model.trainable_parameters(),opt.state,value)
            if step%26==0:
                print(epoch,step,round(value.item(),3))
            if step%104==0 or step==len(train):
                hits=sum(int(mx.sum(mx.argmax(logits(model,x,p),axis=-1)==y).item()) for x,p,y in valid)
                print('valid',hits)
                if hits>best:
                    best=hits
                    mx.save_safetensors(str(out/'adapters.safetensors'),dict(tree_flatten(model.trainable_parameters())))
if __name__=='__main__':fit(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv)>2 else None)
