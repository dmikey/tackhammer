"""Compose up to three compatible MLX LoRAs onto a shared Qwen3 base, without mutating the base weights."""
import json,math
from pathlib import Path
import mlx.core as mx
from mlx.utils import tree_unflatten
from mlx_lm.tuner.lora import LoRALinear

def adapter_release():
    runtime=Path(__file__).resolve().parents[1]
    if not (runtime/'specialist-release.json').is_file():
        return runtime,None
    from workbench.specialist_releases import selected_root,folder
    chosen=selected_root(runtime)
    if chosen==runtime:return runtime,None
    return runtime,{folder(runtime,k):folder(chosen,k)
                    for k in json.loads((chosen/'adapter-inventory.json').read_bytes())}


class AdapterBank:
    def __init__(self,model):
        self.model=model
        _,self.release=adapter_release()
        self.original={}
        self.active=None

    def select(self,path=None):
        if path is None:
            if self.original:
                self.model.update_modules(tree_unflatten(list(self.original.items())))
            self.original={}
            self.active=None
            return 0
        return self.compose([(path,1.0)])

    def compose(self,parts):
        """Concatenate low-rank factors, never materialize a full weight update."""
        if not 1<=len(parts)<=3: raise ValueError('Choose one to three specialists')
        roots=[]
        factors={}
        rank=0
        signature=None
        for path,weight in parts:
            root=Path(path).expanduser()
            if self.release:
                root=self.release.get(root.resolve(),root)
            cfg=json.loads((root/'adapter_config.json').read_text())
            if cfg.get('fine_tune_type','lora')!='lora':
                raise ValueError('Only linear LoRA adapters are supported')
            params=cfg['lora_parameters']
            r=int(params['rank'])
            scale=float(params['scale'])
            if not 0<r<=32 or not math.isfinite(scale) or not 0<weight<=1:
                raise ValueError('Invalid LoRA parameters')
            rank+=r
            tensors=mx.load(str(root/'adapters.safetensors'))
            names={key.rsplit('.',1)[0] for key in tensors}
            if not names or set(tensors)!={n+'.'+p for n in names for p in ('lora_a','lora_b')}:
                raise ValueError('Expected complete LoRA matrix pairs')
            if signature is not None and names!=signature: raise ValueError('LoRA targets differ')
            signature=names
            for key,value in tensors.items():
                a=key.endswith('.lora_a')
                if value.ndim!=2 or value.shape[int(a)]!=r or not mx.issubdtype(value.dtype,mx.floating):
                    raise ValueError('Invalid factor '+key)
                if not a and len(parts)>1: value=value*(weight*scale)
                factors.setdefault(key,[]).append(value)
            roots.append((root,weight))
        weights={key:values[0] if len(values)==1 else mx.concatenate(values,axis=int(key.endswith('.lora_a')))
                 for key,values in factors.items()}
        scale=scale*weight if len(parts)==1 else 1.0
        modules=dict(self.model.named_modules())
        modules.update(self.original)
        # Fully validate replacements before touching any live layer.
        replacement=dict(self.original)
        saved={}
        for name in sorted(names):
            prefix = 'language_model.model.layers.' if getattr(self.model,'model_type',None)=='qwen3_5' else 'model.layers.'
            if not name.startswith(prefix) or name not in modules:
                raise ValueError('Incompatible target '+name)
            base=modules[name]
            if not hasattr(base,'bits'): raise ValueError('Expected a quantized projection')
            layer=LoRALinear.from_base(base,r=rank,scale=scale)
            for attr in ('lora_a','lora_b'):
                w=weights[name+'.'+attr]
                if w.shape!=getattr(layer,attr).shape or not mx.issubdtype(w.dtype,mx.floating):
                    raise ValueError('Wrong adapter shape or dtype for '+name)
                setattr(layer,attr,w.astype(base.scales.dtype))
            layer.eval()
            saved[name]=base
            replacement[name]=layer
        arrays=[v for name in names for v in (replacement[name].lora_a,replacement[name].lora_b)]
        mx.eval(arrays)
        self.model.update_modules(tree_unflatten(list(replacement.items())))
        self.original=saved
        self.active=root if len(parts)==1 else tuple(roots)
        return sum(x.nbytes for x in arrays)
