"""Freeze predictions before opening evaluation receipts. One candidate per task."""
import time
start=time.perf_counter()
import json,sys,hashlib,resource,tempfile
from pathlib import Path
from harness import extract,evaluate,HERE
from cohort import cohort

def fingerprint():
    files=['trial.py','solve.py','train_repairs.py','mutations.py','focus.py','locate.py','focus-tree.json','cohort.py','harness.py','../guest_check.py','../engine.py','../lora-repair/adapter/adapters.safetensors']
    return {p:hashlib.sha256((HERE/p).read_bytes()).hexdigest() for p in files}

def predict(name, *, db=None, manifest=None, agent=None):
    if agent:
        import engine
        from run import mx
        propose,tree=agent,None
        def operate(issue): return 'mini-SWE-agent'
    else:
        from solve import operate,propose,mx
        tree=json.loads((HERE/'focus-tree.json').read_text())
    db=db or cohort()
    info=dict(hashes=manifest or fingerprint(),cases=list(db))
    with open(name+'-freeze.json','x') as out:json.dump(info,out,indent=2)
    tasks=[]
    with open(name+'-predictions.jsonl','x') as out,open(name+'-trace.jsonl','x') as log:
        # Batch small decisions before loading a larger checkpoint to avoid ping-pong.
        for key,r in db.items():
            t=time.perf_counter()
            action=operate(r['problem_statement'])
            tasks.append((key,action,time.perf_counter()-t))
        for key,action,selection in sorted(tasks,key=lambda x:x[1] in ('fallback','empty')):
            t=time.perf_counter()
            r=db[key]
            with tempfile.TemporaryDirectory() as d:
                root=Path(d)
                try:
                    extract(r,root)
                    patch,meta=propose(root,r['problem_statement'],action,tree)
                except Exception as exc:
                    patch,meta='',dict(action=action,error=repr(exc)[:180])
            if meta.get('engine')=='4B' and meta.get('invalid')=='ValueError' and manifest:
                meta['engine']='abstain'
                del meta['invalid']
            print(json.dumps(dict(instance_id=key,model_name_or_path='Tackhammer-mini-SWE-agent' if agent else 'Tackhammer-operator',model_patch=patch)),file=out,flush=True)
            print(json.dumps(dict(id=key,selection_s=selection,proposal_s=time.perf_counter()-t,
                wall_s=time.perf_counter()-start,mlx_GB=mx.get_peak_memory()/1e9,
                rss_GB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1e9,**meta)),file=log,flush=True)

def check(name, *, db=None, manifest=None, baseline='frozen-base.jsonl'):
    freeze=json.load(open(name+'-freeze.json'))
    if name=='pilot':
        assert all(hashlib.sha256((HERE/p).read_bytes()).hexdigest()==h for p,h in freeze['hashes'].items())
    else:assert (manifest or fingerprint())==freeze['hashes']
    db=db or cohort()
    preds={p['instance_id']:p['model_patch'] for p in map(json.loads,open(name+'-predictions.jsonl'))}
    assert set(preds)==set(freeze["cases"]) and freeze['cases']==list(db)
    base={r['id']:r for r in map(json.loads,open(baseline))}
    assert base.keys()==db.keys()
    with open(name+'-checks.jsonl','x') as out:
        for key,r in db.items():
            t=time.perf_counter()
            receipt={}
            phases={}
            if preds[key]:
                with tempfile.TemporaryDirectory() as d:
                    try:
                        extract(r,Path(d))
                        phases['extract_s']=time.perf_counter()-t
                        receipt=evaluate(r,Path(d),preds[key],timings=phases)
                    except Exception as e:receipt=dict(error=str(e)[:180])
            strict=base[key].get('baseline',False)
            ok=bool(strict and receipt.get('resolved') and receipt.get('status')==0)
            print(json.dumps(dict(id=key,strict=strict,passed=ok,patch=bool(preds[key]),
                  check_s=time.perf_counter()-t,wall_s=time.perf_counter()-start,receipt=receipt,phases=phases,verifier_rss_GB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1e9)),file=out,flush=True)
if __name__=='__main__':
    {'predict':predict,'check':check}[sys.argv[1]](sys.argv[2])
