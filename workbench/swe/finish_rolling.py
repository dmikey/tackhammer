"""Finish a separate diagnostic report from a frozen run and its own live receipts."""
import hashlib
from pathlib import Path
import os
import sys
import time
from collections import Counter


def finish(api,run,out):
    dataset = run/'data'
    api.harness.DATA=api.unseen.DATA=api.cohort.DATA=dataset
    manifest=api.read(run/'manifest.json')
    digest=api.sha(run/'manifest.json')
    db=api.unseen.rows()
    ids=api.ordered(db)
    sealed=api.read(run/'sealed.json')
    if (manifest['ids']!=ids or set(ids)!=set(sealed)
            or manifest['dataset']!=hashlib.sha256(api.encode(db)).hexdigest()
            or api.read(run/'live/run.json')['run']!=digest):
        raise ValueError('Different cohort')
    for name in ('harness.py','lite300.py','guest_profiles.py','linux-packages.json',
                 '../guest_check.py','regrade.py','unseen.py',str(dataset/'runtime2.tar')):
        if api.sha(Path(name))!=manifest['files'][name]:
            raise ValueError(name)
    out.mkdir(exist_ok=True)
    for component in ('manifest.json','sealed.json','predictions','data'):
        target=out/component
        if not target.exists():
            target.symlink_to(run/component)
        if target.resolve()!=(run/component).resolve():
            raise ValueError('Unexpected report input')
    counts, provenance = Counter(), {}
    def pending(key):
        return not (run/'live'/(key+'.json')).exists()
    def empty(key):
        return not api.read(run/'predictions'/(key+'.json'))['value']['patch']
    for key in sorted(ids,key=lambda k:(pending(k),empty(k))):
        name=key+'.json'
        path=run/'predictions'/name
        pred=api.load_prediction(path,key,digest)
        if api.sha(path)!=sealed[key] or api.sha(dataset/(key+'.tgz'))!=manifest['archives'][key]:
            raise ValueError(key)
        target=out/'grades'/name
        record=None
        for origin in ('live','grades'):
            file=run/origin/name
            if not file.exists():
                continue
            record=api.read(file)
            if 'grade' in record:
                if (record['run']!=digest or hashlib.sha256(api.encode([digest,record['grade']])).hexdigest()!=record['digest']):
                    raise ValueError('Changed live record')
                record=record['grade']
            provenance[key]=origin
            break
        if record is None:
            provenance[key]='remaining'
            if target.exists():
                record=api.read(target)
            else:
                start=time.monotonic()
                base=api.check(db[key],'')
                result=api.check(db[key],pred['patch']) if (base.get('baseline') or base.get('supplemental')) and pred['patch'] else {}
                record=dict(id=key,prediction=sealed[key],base=base,receipt=result,seconds=time.monotonic()-start)
        if record['id']!=key or record['prediction']!=sealed[key] or api.sha(path)!=sealed[key]:
            raise ValueError('Mismatched grade')
        api.freeze(target,record)
        status=api.outcome(record['base'],pred,record['receipt'])
        counts[status]+=1
        if provenance[key]=='remaining' or len(provenance)%50==0:
            print(len(provenance),key,status,dict(counts),flush=True)
    api.freeze(out/'sources.json',dict(run=digest,receipts=provenance))
    print('Finished',dict(counts),dict(Counter(provenance.values())),flush=True)


if __name__=='__main__':
    run,out=map(lambda p:Path(p).resolve(),sys.argv[1:])
    if out==run or run in out.parents or out in run.parents:
        raise ValueError('Use separate diagnostic directory')
    work=run/'frozen/runtime/workbench/swe'
    os.chdir(work)
    sys.path[0]=str(work)
    import lite300
    if Path(lite300.__file__).resolve().parent!=work:
        raise ValueError('Unexpected runtime')
    finish(lite300,run,out)
