"""Grade sealed candidate batches separately from generation. No reference diffs in plans."""
import argparse, hashlib, json, tempfile
from pathlib import Path
import harness,unseen,cohort
from lite300 import sha,read,load_prediction,freeze,encode,outcome

def recovered(old,current):
    before,after=[read(d/'manifest.json') for d in (old,current)]
    if any(before[k]!=after[k] for k in ('ids','dataset','archives')):raise ValueError('Cohort mismatch')
    runs=[sha(d/'manifest.json') for d in (old,current)]
    for key in after['ids']:
        f=key+'.json'
        if not (current/'predictions'/f).exists():continue
        x,y=[load_prediction(d/'predictions'/f,key,r) for d,r in zip((old,current),runs)]
        if y['patch'] and not x['patch']:yield y

def main(args):
    old,current=args.old,args.current
    harness.DATA=unseen.DATA=cohort.DATA=current/'data'
    db=unseen.rows()
    m=read(current/'manifest.json')
    if hashlib.sha256(encode(db)).hexdigest()!=m['dataset']:raise ValueError('Dataset changed')
    selected=list(recovered(old,current))[args.offset:args.offset+args.size]
    root=args.out
    if args.stage!='grade':
        specialist=getattr(args,'dispatch_adapter',None)
        if specialist and args.stage!='repair':
            raise ValueError('Dispatch requires a repair run')
        entries=[]
        prior={}
        if args.compare:
            if read(args.compare/'seal.json')['batch']!=sha(args.compare/'batch.json'):raise ValueError('Unsealed comparison')
            prior={r['id']:r['patch'] for r in read(args.compare/'batch.json')['rows']}
        for y in selected:
            key=y['id']
            clean={k:db[key][k] for k in ('instance_id','repo','base_commit','problem_statement')}
            if sha(harness.DATA/(key+'.tgz'))!=m['archives'][key]:raise ValueError(key)
            patch=y['patch']
            meta={}
            if args.stage=='repair':
                from feedback_repair import propose
                with tempfile.TemporaryDirectory() as tmp:
                    harness.extract(clean,Path(tmp))
                    bank=(args.adapter,specialist) if specialist else args.adapter
                    patch,meta=propose(Path(tmp).resolve(),clean['problem_statement'],patch,bank)
                    if not patch and not meta and getattr(args,'source_retry',False):
                        from source_retry import propose as retry_source
                        patch,meta=retry_source(Path(tmp).resolve(),clean['problem_statement'],bank)
                        meta['retry_source']=sha(Path(__file__).with_name('source_retry.py'))
            if patch and patch==prior.get(key) and not args.diagnostic:
                meta['reused']=True
                patch=''
            entries.append(dict(id=key,patch=patch,meta=meta))
            print(key,meta,bool(patch),flush=True)
        heads={}
        if args.stage=='repair':
            for key,folder in [('repair_head',args.adapter),('dispatch_head',specialist)]:
                if folder and (folder/'repair_head.npz').is_file():
                    heads[key]=sha(folder/'repair_head.npz')
                if folder and (folder/'classifier.json').exists():
                    heads[key+'_classifier']=sha(folder/'classifier.json')
                    heads[key+'_settings']=sha(folder/'observation.json')
        freeze(root/'batch.json',dict(rows=entries,**heads,source=sha(current/'manifest.json'),
              adapter=sha(args.adapter/'adapters.safetensors') if args.stage=='repair' else None,
              **({'dispatch_adapter':sha(specialist/'adapters.safetensors'),
                  'router':sha(Path(__file__).with_name('clean_context.py'))} if specialist else {})))
        freeze(root/'seal.json',dict(batch=sha(root/'batch.json')))
        return
    from regrade import check
    digest=sha(root/'batch.json')
    if digest!=read(root/'seal.json')['batch']:raise ValueError('Invalid batch')
    batch=read(root/'batch.json')
    if batch['source']!=sha(current/'manifest.json'):raise ValueError('Wrong run')
    for item in batch['rows']:
        k=item['id']
        target=root/(k+'.json')
        if target.exists():
            if read(target)['batch']!=digest:raise ValueError(k)
            continue
        if not item['patch']:continue
        if sha(harness.DATA/(k+'.tgz'))!=m['archives'][k]:raise ValueError(k)
        base=check(db[k],'')
        result=check(db[k],item['patch']) if base.get('baseline') or (args.diagnostic and 'failed' in base.get('fail',[]) and not base.get('regression') and not base.get('missing')) else {}
        status=outcome(base,item,result)
        freeze(target,dict(id=k,batch=digest,status=status,base=base,receipt=result))
        print(k,status,flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('stage',choices=['audit','repair','grade'])
    for k in ['old','current','out']:p.add_argument(k,type=Path)
    p.add_argument('--offset',type=int,default=0)
    p.add_argument('--size',type=int,default=4)
    p.add_argument('--compare',type=Path)
    p.add_argument('--diagnostic',action='store_true')
    p.add_argument('--source-retry',action='store_true',help='Search again with local Qwen when no structural candidate exists')
    p.add_argument('--adapter',type=Path)
    p.add_argument('--dispatch-adapter',type=Path,help='Experimental alternate LoRA for operator dispatch')
    main(p.parse_args())
