"""Grade completed predictions without sending evaluator evidence to the solver."""
import argparse
from collections import Counter
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sys
import time

def validate_prediction(api,path,key,run):
    digest=api.sha(path)
    pred=api.load_prediction(path,key,run)
    if api.sha(path)!=digest:
        raise ValueError('Changed prediction: '+key)
    return digest,pred

def commit(api,folder,key,prediction,digest,result):
    if api.sha(prediction)!=digest:
        raise ValueError('Prediction changed during verification')
    grade = dict(result, id=key, prediction=digest)
    run = api.read(folder/'run.json')['run']
    api.freeze(folder/(key+'.json'), dict(
        grade=grade, run=run, digest=hashlib.sha256(api.encode([run, grade])).hexdigest()))


def staged(folder, key, run, prediction):
    path = folder/(key+'.json')
    if not path.exists():
        return None
    record = json.loads(path.read_bytes())
    grade = record['grade']
    from lite300 import encode
    if (record['run'] != run or grade['id'] != key or grade['prediction'] != prediction
            or hashlib.sha256(encode([run, grade])).hexdigest() != record['digest']):
        raise ValueError('Invalid staged grade: '+key)
    # Give infrastructure errors another chance in the final pass.
    if 'error' in grade['base'] or 'error' in grade['receipt']:
        return None
    return grade

def evaluate(api,out,watch,limit,parent=None):
    def stopping():
        return ((out/'sealed.json').exists() or (out/'pause').exists()
                or (parent is not None and os.getppid() != parent))

    manifest=api.read(out/'manifest.json')
    run=api.sha(out/'manifest.json')
    data=out/'data'
    api.harness.DATA=api.unseen.DATA=api.cohort.DATA=data
    db=api.unseen.rows()
    ids=api.ordered(db)
    if ids!=manifest['ids'] or hashlib.sha256(api.encode(db)).hexdigest()!=manifest['dataset']:
        raise ValueError('Changed dataset or membership')
    folder=out/'live'
    folder.mkdir(exist_ok=True)
    with (folder/'grading.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        _grade(api, out, watch, limit, stopping, manifest, run, data, db, ids, folder)


def _grade(api, out, watch, limit, stopping, manifest, run, data, db, ids, folder):
    for file in ('rolling_grades.py','harness.py','lite300.py','guest_profiles.py','linux-packages.json','../guest_check.py','regrade.py','unseen.py',str(data/'runtime2.tar')):
        if api.sha(Path(file))!=manifest['files'][file]:
            raise ValueError('Verifier mismatch: '+file)
    api.freeze(folder/'run.json',dict(run=run))
    completed={}
    n=0
    errors=0
    while not stopping():
        candidates=[]
        for key in ids:
            if key in completed:continue
            file=key+'.json'
            path=out/'predictions'/file
            if not path.exists():continue
            digest,pred=validate_prediction(api,path,key,run)
            if (folder/file).exists():
                record = staged(folder,key,run,digest)
                if record is None:
                    completed[key]='check_error'
                    continue
                completed[key]=api.outcome(record['base'],pred,record['receipt'])
                continue
            candidates.append((key,path,digest,pred))
        # Prioritize executable patches, interleaving no-patch cases so neither starves.
        patches=[x for x in candidates if x[3]['patch']]
        empty=[x for x in candidates if not x[3]['patch']]
        if not candidates:
            if not watch or len(completed)==len(ids) or (out/'sealed.json').exists():break
            time.sleep(5)
            continue
        for _ in range(min(8,len(candidates))):
            if stopping() or (limit and n>=limit):return
            key,path,digest,pred=(patches if patches and (not empty or n%4!=3) else empty).pop(0)
            if api.sha(data/(key+'.tgz'))!=manifest['archives'][key]:raise ValueError(key)
            start=time.monotonic()
            base=api.check(db[key],'')
            receipt=api.check(db[key],pred['patch']) if (base.get('baseline') or base.get('supplemental')) and pred['patch'] else {}
            errors = errors+1 if 'error' in base else 0
            if errors >= 3:
                raise RuntimeError('Repeated VM errors: '+str(base['error'])[:480])
            result=dict(base=base,receipt=receipt,seconds=time.monotonic()-start)
            commit(api,folder,key,path,digest,result)
            completed[key]=api.outcome(base,pred,receipt)
            n+=1
            print(key,completed[key],round(result['seconds'],1),dict(Counter(completed.values())),flush=True)
    print('Rolling totals',dict(Counter(completed.values())),flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('out',type=Path)
    parser.add_argument('--watch',action='store_true')
    parser.add_argument('--limit',type=int,default=0)
    parser.add_argument('--parent',type=int)
    args=parser.parse_args()
    os.nice(10)
    out=args.out.resolve()
    work=out/'frozen/runtime/workbench/swe'
    os.chdir(work)
    sys.path[0]=str(work)
    import lite300
    if Path(lite300.__file__).resolve().parent!=work:raise RuntimeError('Wrong grader')
    evaluate(lite300,out,args.watch,args.limit,args.parent)
