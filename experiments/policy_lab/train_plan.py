"""Run with the project MLX interpreter. All serving prompts use the same formatter."""
import sys, random, json, hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'workbench'),str(ROOT)]
import plan_teacher
from plan_critic import question,LABELS

def prepare(dest, expanded=False):
    dest.mkdir(parents=True,exist_ok=False)
    seen=set()
    for name,fn in [('train',plan_teacher.examples),('valid',plan_teacher.validation),('test',plan_teacher.test)]:
        data={}
        samples=list(fn())
        if expanded and name!='test':
            import plan_multistep
            if name=='train':
                samples=random.Random(173).sample(samples,512)+list(plan_multistep.examples())
            else:
                samples.extend(plan_multistep.validation())
        for goal,proposal,label in samples:
            prompt=question(goal,proposal)
            assert label in LABELS and prompt not in seen and data.get(prompt,label)==label
            data[prompt]=label
        seen.update(data)
        rows=list(data.items())
        random.Random(173).shuffle(rows)
        path=dest/(name+'.jsonl')
        with path.open('w') as out:
            for q,a in rows:
                print(json.dumps(dict(messages=[dict(role='user',content=q),dict(role='assistant',content=a)])),file=out)
        print(name,len(rows),hashlib.sha256(path.read_bytes()).hexdigest())
    cfg=dict(model=str(ROOT/'model-fast'),data=str(dest),adapter_path=str(dest/'adapter'),train=True,
        fine_tune_type='lora',num_layers=8,lora_parameters=dict(rank=8,scale=12.,dropout=0.,keys=['self_attn.q_proj','self_attn.v_proj','mlp.up_proj']),
        batch_size=4,iters=200,learning_rate=.00012,max_seq_length=192,mask_prompt=True,grad_checkpoint=True,
        steps_per_report=10,steps_per_eval=50,val_batches=4,save_every=50,seed=173)
    (dest/'run.yaml').write_text(json.dumps(cfg))

if __name__=='__main__':prepare(Path(sys.argv[1]).resolve(), '--expanded' in sys.argv)
