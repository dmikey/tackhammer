"""Synthetic no-op recovery curriculum, with disjoint tasks reserved for evaluation."""
import argparse
import json
from pathlib import Path
import random

def examples(split):
    groups = {
        'train': ('result total latest first found amount selected score count value subtotal final output index rows level remainder net'.split(), 3),
        'valid': (['deliverable','current_value'], 170),
        'test': (['daily_reading','shipment','wait_time'], 274)
    }
    names, offset = groups[split]
    for i,name in enumerate(names):
        arg = ('items','values','numbers','prices','samples','records')[i%6]
        for j,(old,new,goal) in enumerate([
            ('min(A)','max(A)','Return the largest element.'),
            ('max(A)','min(A)','Select the lowest value.'),
            ('len(A)','sum(A)','Compute the sum, not the number of items.'),
            ('sum(A)','len(A)','Report the number of elements.'),
            ('A[0]','A[-1]','Use the last item instead of the first.'),
            ('A[-1]','A[0]','Take the first entry.'),
            ('sorted(A)','list(A)','Return a list in the original input order.'),
            ('list(A)','sorted(A)','Return an ascending list.'),
            ('A or 0','A if A is not None else 0','Use zero only when the argument is None.'),
            ('A.strip()','A.rstrip()','Preserve leading spaces when stripping whitespace.'),
            ('A.split()','A.splitlines()','Split the input at line boundaries.'),
            ('A.copy()','A','Return the same object without copying.'),
        ]):
            old,new=old.replace('A',arg),new.replace('A',arg)
            pos=offset+i*7+j
            src=f'{pos}|    {name} = {old}\n{pos+1}|    return {name}'
            if (i+j)%2:
                src=f'{pos-1}|    other = {old}\n'+src
            prompt=('The returned line was copied unchanged. Repair the upstream assignment. '
                    'Return NUMBER|code or SKIP for no change.\n'+goal+'\n'+src)
            yield prompt,f'{pos}|{name} = {new}'
            if (i+j)%3==0:
                yield prompt.replace(goal,'Keep this behavior. Only improve documentation.'),'SKIP'

def build(model,output,steps):
    import yaml
    output.mkdir(parents=True,exist_ok=False)
    seen=set()
    for split in ('train','valid','test'):
        rows=list(examples(split))
        random.Random(819).shuffle(rows)
        with (output/(split+'.jsonl')).open('w') as f:
            for question,answer in rows:
                assert question not in seen
                seen.add(question)
                print(json.dumps(dict(messages=[dict(role='user',content=question),
                                                dict(role='assistant',content=answer)])),file=f)
        print(split,len(rows))
    config=dict(model=str(model.resolve()),data=str(output.resolve()),adapter_path=str(output.resolve()/'adapter'),
                train=True, fine_tune_type='lora', num_layers=4, seed=819,
                lora_parameters=dict(rank=8,scale=12.0,dropout=0.0,keys=['self_attn.q_proj','self_attn.v_proj','mlp.up_proj']),
                batch_size=1,learning_rate=.00015,max_seq_length=192,mask_prompt=True,grad_checkpoint=True,
                steps_per_report=4,val_batches=3,iters=steps,save_every=steps,steps_per_eval=steps)
    (output/'train.yaml').write_text(yaml.safe_dump(config))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('model',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--steps',type=int,default=32)
    args=parser.parse_args()
    build(args.model,args.output,args.steps)
