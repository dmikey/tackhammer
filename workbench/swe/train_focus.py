"""Train a development-only Qwen focus specialist with the exact inference prefix."""
import argparse
import json
import random
from pathlib import Path
from types import SimpleNamespace

def main():
    from astra_teacher import examples
    import numpy as np
    from mlx_lm import lora
    from inference.collect import encode
    cli = argparse.ArgumentParser()
    cli.add_argument('runtime',type=Path)
    cli.add_argument('output',type=Path)
    cli.add_argument('--refine',type=Path,help='Warm-start on difficult cases with balanced rehearsal')
    cli.add_argument('--repair',action='store_true',help='Train evidence-to-repair strategy selection')
    cli.add_argument('--lessons',action='store_true')
    cli.add_argument('--calibrate',action='store_true')
    cli.add_argument('--trace',action='store_true')
    cli.add_argument('--rehearse',action='store_true')
    cli.add_argument('--types',action='store_true')
    cli.add_argument('--dispatch',action='store_true')
    cli.add_argument('--absence',action='store_true')
    cli.add_argument('--contrast',action='store_true')
    focus=cli.add_mutually_exclusive_group()
    for name in ('clean','blend','causes','retain','balanced','guard','pairs','threshold'):
        focus.add_argument('--'+name,action='store_true')
    cli.add_argument('--observations',action='store_true',help='Rehearse matched observation pairs with the threshold curriculum')
    cli.add_argument('--counterfactuals',action='store_true',help='Rehearse distinct diagnoses for identical attempts')
    cli.add_argument('--polyglot',action='store_true',help='Warm-start from the verified advisor on multilingual reports')
    args=cli.parse_args()
    if args.polyglot:args.counterfactuals=True
    if args.counterfactuals:args.observations=True
    if args.observations:args.threshold=True
    args.clean=any((args.clean,args.blend,args.causes,args.retain,args.balanced,args.guard,args.pairs,args.threshold))
    if args.clean:
        if args.contrast or args.dispatch:cli.error('Select one training focus')
        args.absence=True
    if args.contrast and not args.absence:cli.error('Contrast requires --absence')
    if args.absence:
        if args.dispatch:cli.error('Select one focus')
        args.types=True
    if args.dispatch and not args.types:cli.error('Dispatch requires --types')
    if args.types:args.trace=True
    if args.rehearse and not args.trace:cli.error('Rehearsal requires trace mode')
    if args.trace:
        if args.calibrate:cli.error('Choose one refinement')
        args.lessons=True
    if args.calibrate:args.lessons=True
    if args.lessons and not (args.repair and args.refine):
        cli.error('Lessons require a trained repair adapter')
    if args.repair:
        from repair_teacher import examples
    old=args.runtime/'workbench/lora-role-implementation/adapter'
    cfg=json.loads((old/'adapter_config.json').read_text())
    model=args.runtime/'model-fast'
    output=args.output
    output.mkdir(parents=True,exist_ok=False)
    train=list(examples('train'))
    if args.refine:
        if args.repair:
            if args.lessons:
                from repair_lessons import examples as hard_examples
                if args.calibrate:
                    from repair_calibration import examples as hard_examples
                if args.trace:
                    from trace_teacher import examples as hard_examples
                    from repair_lessons import examples as earlier
                    train.extend(earlier('train'))
                    if args.types:
                        from type_teacher import examples as typed
                        from repair_calibration import examples as boundary
                        train.extend([x for x in boundary('train') if x not in train])
                        train.extend(hard_examples('train'))
                        hard_examples=typed
                        if args.absence:
                            train.extend(typed('train'))
                            from absence_teacher import examples as hard_examples
                        if args.dispatch:
                            from type_teacher import dispatch_examples as hard_examples
                            train.extend(typed('train'))
                from repair_teacher import concise_examples
                train.extend(concise_examples('train'))
            else:
                if args.calibrate:
                    from repair_calibration import examples as hard_examples
                from repair_teacher import concise_examples as hard_examples
        else:
            from astra_teacher import hard_examples
        old=args.refine
        assert json.loads((old/'adapter_config.json').read_text())==cfg
        hard=hard_examples('train')
        if args.contrast:
            from trace_teacher import examples as traces
            from type_teacher import dispatch_examples
            # Remove the noisy attempted edit and keep the causal evidence.
            hard = [(l,q.split('\nAttempt:')[0]+'\nEvidence:'+q.split('\nEvidence:')[1])
                    for l,q in hard] + traces('train') + dispatch_examples('train')
        rng=random.Random(43)
        labels_in_train=set(l for l,_ in train)
        train=list(hard)+[pair for label in sorted({l for l,_ in train}) for pair in
                    rng.sample([r for r in train if r[0]==label],min(sum(l==label for l,_ in train),(3 if args.rehearse else 1)*len(hard)//len(labels_in_train)))]
    dev=list(hard_examples('dev') if args.lessons else examples('dev'))
    if args.clean:
        from clean_context import compact
        from clean_teacher import examples as fresh
        from type_teacher import dispatch_examples
        original=train
        train=list(dict.fromkeys([(l,compact(q)) for l,q in train+dispatch_examples('train')] + fresh('train')))
        if args.blend:
            # Keep human descriptions of prior work in rehearsal. Live rejected
            # diffs are stripped. Apply a smaller update to protect calibration.
            train=list(dict.fromkeys(original+dispatch_examples('train')+fresh('train')+
                                     [(l,compact(q)) for l,q in boundary('train')[:20]]))
        if args.causes:
            from cause_teacher import contrast
            train=contrast()+dispatch_examples('train')+boundary('train')[:10]+fresh('train')[:10]
        if args.retain:
            # Preserve the task format while rehearsing uncertainty and type dispatch.
            train=dispatch_examples('train')[:20]+boundary('train')[:10]+fresh('train')[:10]
        if args.balanced:
            from trace_teacher import examples as traces
            from cause_teacher import contrast
            # Same number of reports per repair strategy from each domain.
            train=[]
            for pool in (traces('train'),fresh('train'),typed('train'),contrast()):
                for label in sorted(labels_in_train):
                    train.extend(rng.sample([r for r in pool if r[0]==label],4))
        dev=fresh('dev')
        if args.threshold:
            from threshold_teacher import examples as targeted
            from trace_teacher import examples as traces
            train=list(targeted('train'))+dispatch_examples('train')[:16]+boundary('train')[:10]
            train+=rng.sample(traces('train'),16)
            dev=list(targeted('dev'))
            if args.observations:
                from observation_pairs import examples as paired
                from clean_eval import evaluation_rows
                train=list(dict.fromkeys(train+paired('train')))
                dev+=paired('dev')
                held={compact(q) for _,q in evaluation_rows()+paired('probe')}
                if args.counterfactuals:
                    from contrast_teacher import examples as reports
                    train.extend(reports('train'))
                    held.update(compact(q) for _,q in reports('probe'))
                if held.intersection(compact(q) for _,q in train+dev):
                    raise ValueError('Evaluation overlap')
        if args.guard or args.pairs:
            from guard_teacher import examples as matched
            from trace_teacher import examples as traces
            # Offset errors where concrete local checks were displaced by sibling edits.
            train=matched('train')+boundary('train')[:10]
            train.extend([x for x in traces('train') if x[0]=='guard'][:6])
            train.extend(dispatch_examples('train')[:16])
            if args.pairs:
                # Trace-informed rehearsal keeps helpers and inherited methods distinct.
                train=matched('train')+dispatch_examples('train')+boundary('train')[:10]
                train+=rng.sample([r for r in traces('train') if r[0] in ('protocol','callee')],14)
                train+=[r for r in typed('train') if r[0] in ('guard','callee','protocol')][:16]
            dev=matched('dev')
            from clean_eval import evaluation_rows
            assert not {compact(q) for _,q in train+dev} & {compact(q) for _,q in evaluation_rows()}
    if args.polyglot:
        from polyglot_teacher import examples as multilingual
        from observation_gate import load,probability
        pairs=multilingual('train')
        model_gate=load(old/'classifier.json')
        def uncertainty(pair):
            label,q=pair
            score=probability(q,model_gate)
            return abs(float(label=='abstain')-score) if score is not None else 0
        # Rehearse the examples on which the portable ImpulseAI gate is most uncertain or wrong.
        hard=sorted(pairs,key=uncertainty,reverse=True)[:len(pairs)//5]
        train=random.Random(3741).sample(train,80)+pairs+hard
        held.update(compact(q) for _,q in multilingual('probe'))
        if held.intersection(compact(q) for _,q in train+dev):raise ValueError('Evaluation overlap')
        cfg=json.loads((old/'adapter_config.json').read_text())
    prefix='Next repair: ' if args.repair else 'Evidence focus: '
    labels={'siblings','protocol','callee','guard','abstain'} if args.repair else {'caller','definition','state','failure'}
    if {q[:500] for _,q in train} & {q[:500] for _,q in dev}:raise ValueError('Overlapping reports')
    random.Random(3741).shuffle(train)
    np.random.seed(3741)
    net,tok=lora.load(str(model))
    class Rows:
        def __init__(self,pairs):
            self.rows=[]
            for label,q in pairs:
                assert label in labels
                ids=list(encode(tok,prefix+q[:500]))
                tokens=ids+tok.encode(label,add_special_tokens=False)+[tok.eos_token_id]
                assert len(tokens)<=256
                self.rows.append((tokens,len(ids)))
        def __len__(self):return len(self.rows)
        def __getitem__(self,i):return self.rows[i]
        def process(self,row):return row
    params=vars(lora.build_parser().parse_args([]))
    for k,v in lora.CONFIG_DEFAULTS.items():
        if params.get(k) is None:params[k]=v
    params.update(cfg)
    params.update(model=str(model),train=True,adapter_path=str(output),
        resume_adapter_file=str(old/'adapters.safetensors'),seed=3741,
        grad_checkpoint=True,batch_size=4,iters=len(train)//4 if args.trace else max(100 if args.repair else 80,len(train)//4),
        learning_rate=0.000001 if args.polyglot else 0.00000012 if args.counterfactuals else 0.00000035 if args.observations else 0.0000006 if args.threshold else 0.00000075 if args.pairs else 0.000001 if args.guard else 0.00000075 if args.balanced else 0.0000005 if args.retain else 0.000001 if args.blend else 0.000002 if args.types else 0.000004 if args.rehearse else 0.00001 if args.trace else 0.000025 if args.refine else 0.00005,steps_per_report=20,steps_per_eval=80,
        val_batches=4,save_every=10000,max_seq_length=256,mask_prompt=True)
    print('Rows',len(train),len(dev),flush=True)
    lora.train_model(SimpleNamespace(**params),net,Rows(train),Rows(dev),None)
    (output/'adapter_config.json').write_text(json.dumps(cfg))
    (output/'training.json').write_text(json.dumps({k:params[k] for k in
        ('seed','iters','learning_rate','batch_size','max_seq_length')}))

if __name__=='__main__':main()
