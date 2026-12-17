"""Guard sequence access. Synthetic source only, separate validation vocabulary."""
from pathlib import Path
import os,json,random
dest=Path(os.environ['roles'])/'sequence'
dest.mkdir(exist_ok=True,parents=True)
rng=random.Random(548)
def examples(names):
    out=[]
    for name in names:
        for expr in ('{} == sentinel','{} != target','{} is None','{} is not None','{} in accepted','isinstance({}, int)','{} > threshold','{}.startswith(prefix)','{}.endswith(suffix)','{}','{} == -1','{} == expected','{} == marker','{} in delimiters','{} == key','{} != 0','{}.valid','{} < minimum','isinstance({}, str)','{} in values'):
            cond=expr.format(name+'[0]')
            q='Python repair: empty. Return only one corrected line, no indentation.\nif '+cond+':'
            a='if '+name+' and '+cond+':'
            out.append(json.dumps(dict(messages=[dict(role='user',content=q),dict(role='assistant',content=a)])))
    rng.shuffle(out)
    return '\n'.join(out)+'\n'
names='records objects sequence names pool jobs inputs numbers buffer output keys fields streams index values pending tasks history flags headers queue nodes events frames rows blocks symbols results names_list points sections options documents cards pairs tags pieces messages groups reports words chars suffixes bits chunks samples columns items metadata children prefixes entries ids attributes shapes parts args labels parts_list tokens lines paths'.split()
(dest/'train.jsonl').write_text(examples(names))
(dest/'valid.jsonl').write_text(examples(['workload','addresses','teams','fragments']))
cfg={'train': True, 'fine_tune_type': 'lora', 'num_layers': 8, 'lora_parameters': {'rank': 8, 'scale': 12.0, 'dropout': 0.0, 'keys': ['self_attn.q_proj', 'self_attn.v_proj', 'mlp.up_proj']}, 'batch_size': 4, 'iters': 120, 'learning_rate': 0.00012, 'max_seq_length': 72, 'mask_prompt': True, 'grad_checkpoint': True, 'steps_per_report': 8, 'steps_per_eval': 120, 'val_batches': 4, 'save_every': 120, 'seed': 904}
cfg['model']=str(Path(os.environ['rt'])/'model-fast')
cfg.update(data=str(dest),adapter_path=str(dest/'adapter'),iters=120,save_every=120,steps_per_eval=120)
(dest/'run.yaml').write_text(json.dumps(cfg))
