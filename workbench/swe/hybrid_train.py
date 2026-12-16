"""Native MLX Qwen3.5 training, synthetic only. No repository or benchmark inputs."""
from pathlib import Path
import json
import random
import sys
import yaml
import hashlib
import shutil
from focus_adapter import examples, negatives

def build(model, out):
    for domain in ('collections','bounds'):
        folder=out/domain
        folder.mkdir(parents=True,exist_ok=False)
        rng=random.Random(410)
        for split in ('train','valid'):
            rows=[]
            for tag,q,a in examples(split):
                if tag not in ('avoid','context') and (tag in ('inclusive','strict','empty')) != (domain=='bounds'):
                    continue
                rows.append((q,a))
            if split=='train':
                rows.extend((q,'SKIP') for i,q in enumerate(negatives()) if i%3==0)
            rng.shuffle(rows)
            with (folder/(split+'.jsonl')).open('w') as f:
                for q,a in rows:
                    print(json.dumps(dict(messages=[dict(role='user',content=q),dict(role='assistant',content=a)])),file=f)
        cfg=dict(model=str(model), data=str(folder), adapter_path=str(folder/'adapter'),
                 train=True, fine_tune_type='lora', num_layers=8,
                 lora_parameters=dict(rank=8,scale=12.0,dropout=0.0,
                    keys=['self_attn.q_proj','self_attn.v_proj','mlp.up_proj']),
                 batch_size=2, learning_rate=0.00015,max_seq_length=128,
                 mask_prompt=True,grad_checkpoint=True,steps_per_report=10,
                 val_batches=4,iters=160,save_every=80,steps_per_eval=80,seed=410)
        (folder/'train.yaml').write_text(yaml.safe_dump(cfg))

def export(folder, model, root, domain, step):
    """Package only the two portable adapter files. Remove local MLX paths."""
    if domain not in ('collections', 'bounds'):
        raise ValueError(domain)
    source=folder/domain/'adapter'
    config=json.loads((source/'adapter_config.json').read_text())
    weights=source/('%07d_adapters.safetensors' % step)
    dest=root/'workbench'/('lora-q35-'+domain)/'adapter'
    dest.mkdir(exist_ok=True,parents=True)
    with (model/'model.safetensors').open('rb') as f:
        digest=hashlib.file_digest(f,'sha256').hexdigest()
    manifest=json.loads((root/'coding-model.json').read_text())
    if digest!=manifest['0.8B']['sha256']['model.safetensors'] or Path(config['model']).resolve()!=model.resolve():
        raise ValueError('Training checkpoint differs from runtime')
    meta={k:config[k] for k in ('fine_tune_type','num_layers','lora_parameters')}
    meta.update(domain=domain,iterations=step,base_sha256=digest,
                weights_sha256=hashlib.sha256(weights.read_bytes()).hexdigest())
    shutil.copyfile(weights,dest/'adapters.safetensors')
    (dest/'adapter_config.json').write_text(json.dumps(meta,indent=2)+'\n')


if __name__=='__main__':
    if sys.argv[1]=='export':
        export(Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]), sys.argv[5], int(sys.argv[6]))
    else:
        build(Path(sys.argv[1]), Path(sys.argv[2]))
