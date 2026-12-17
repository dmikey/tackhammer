"""Short paired development sweeps, isolated from the 300-case score."""
import argparse
import hashlib
from pathlib import Path
import tempfile
from lite300 import read,sha,freeze,load_prediction,encode,outcome
import harness,unseen,cohort

def select(prior,current,limit):
    run=sha(current/'manifest.json')
    base=sha(prior/'manifest.json')
    a,b=[read(r/'manifest.json') for r in (prior,current)]
    if any(a[k]!=b[k] for k in ('ids','archives','dataset')):raise ValueError('Different cohorts')
    groups={'joint':[], 'stall':[], 'recovered':[]}
    for key in b['ids']:
        f=key+'.json'
        if not (current/'predictions'/f).exists():continue
        x=load_prediction(prior/'predictions'/f,key,base)
        y=load_prediction(current/'predictions'/f,key,run)
        t=y.get('trace',{})
        if x['patch']:continue
        if t.get('files'):kind='joint'
        elif t.get('recovery'):kind='recovered' if y['patch'] else 'stall'
        else:continue
        groups[kind].append((key,kind,y))
    from itertools import zip_longest
    return [r for batch in zip_longest(*groups.values()) for r in batch if r][:limit]

def retry(root,issue,previous):
    """Replay just the failed region, without access to verifier results."""
    import difflib
    from issue_feedback import checked_patch
    from recovery import recover,block_retry
    path,start,end=previous['location']
    file=root/path
    if file.resolve()!=file or not file.is_relative_to(root) or '..' in Path(path).parts:
        raise ValueError('Invalid target')
    source=file.read_text()
    events=[]
    def patch(text):
        return ''.join(difflib.unified_diff(source.splitlines(True),text.splitlines(True),
                                           'a/'+path,'b/'+path))
    check=checked_patch(root,path,issue,patch,events)
    meta=dict(actions=[],inference=[],seconds=0,attempts=0,failure=previous['failure'],
              status='Stalled',example_checks=events,location=[path,start,end])
    diff=recover(path,source,issue,start,end,check,meta)
    if not diff:diff=block_retry(path,source,issue,check,meta)
    return diff or '',meta


def main(args):
    import agent_replay
    harness.DATA=unseen.DATA=cohort.DATA=args.current/'data'
    db=unseen.rows()
    m=read(args.current/'manifest.json')
    if hashlib.sha256(encode(db)).hexdigest()!=m['dataset']:raise ValueError('Dataset changed')
    saved=args.folder/'batch.json'
    if args.stage=='predict':
        rows=[]
        skip=args.offset
        dry=0
        for key,kind,y in select(args.prior,args.current,300):
            if args.audit and kind!='recovered':continue
            if args.stalls and kind!='stall':continue
            if skip:
                skip-=1
                continue
            if len(rows)>=args.limit:break
            if args.audit:
                rows.append(dict(id=key,kind=kind,original='',patch=y['patch']))
                continue
            clean={k:db[key][k] for k in ('instance_id','base_commit','repo','problem_statement')}
            if sha(harness.DATA/(key+'.tgz'))!=m['archives'][key]:raise ValueError('Archive changed')
            with tempfile.TemporaryDirectory() as tmp:
                harness.extract(clean,Path(tmp))
                if args.stalls:
                    patch,trace=retry(Path(tmp).resolve(),clean['problem_statement'],y['trace'])
                else:
                    patch,trace=agent_replay.propose(Path(tmp),clean['problem_statement'],'mini-SWE-agent',None,medium=True)
            rows.append(dict(id=key,kind=kind,original=y['patch'],patch=patch,trace=trace))
            print(kind,bool(y['patch']),bool(patch),patch!=y['patch'],trace.get('recovery'),flush=True)
            dry=0 if patch and patch!=y['patch'] else dry+1
            if dry>=args.patience:break
        freeze(saved,dict(rows=rows,source=sha(args.current/'manifest.json'),
                          adapter=sha(Path('../lora-role-implementation/adapter/adapters.safetensors')),
                          recovery=sha(Path(agent_replay.__file__).with_name('recovery.py'))))
        freeze(args.folder/'seal.json',dict(batch=sha(saved)))
    else:
        from regrade import check
        if read(args.folder/'seal.json')['batch']!=sha(saved):raise ValueError('Seal mismatch')
        for item in read(saved)['rows']:
            key=item['id']
            row=db[key]
            if not (item['original'] or item['patch']):continue
            base=check(row,'')
            results={}
            for p in dict.fromkeys((item['original'],item['patch'])):
                receipt=check(row,p) if base.get('baseline') and p else {}
                results[p]=outcome(base,dict(patch=p),receipt)
            pair=[results[item[k]] for k in ('original','patch')]
            freeze(args.folder/(key+'.json'),dict(batch=sha(saved),pair=pair))
            print(item['kind'],pair,flush=True)

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('stage',choices=('predict','check'))
    for arg in ('prior','current','folder'):cli.add_argument(arg,type=Path)
    mode=cli.add_mutually_exclusive_group()
    mode.add_argument('--stalls',action='store_true')
    mode.add_argument('--audit',action='store_true',help='Verify existing new candidates only')
    cli.add_argument('--offset',type=int,default=0)
    cli.add_argument('--limit',type=int,default=8)
    cli.add_argument('--patience',type=int,default=4)
    main(cli.parse_args())
