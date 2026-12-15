"""Run the frozen first-generation routed baseline on the same issues."""
import time
start=time.perf_counter()
import json,resource,tempfile,hashlib
from pathlib import Path
from cohort import cohort
from harness import extract,HERE
import repair
from run import mx
tree=json.loads((HERE/'router.json').read_text())
tasks=cohort()
name='pilot'
with open(name+'-freeze.json','x') as f:
    json.dump(dict(cases=list(tasks),hashes={k:hashlib.sha256((HERE/k).read_bytes()).hexdigest() for k in ('repair.py','router.json','locate.py','cohort.py','harness.py','../engine.py')}),f)
with open(name+'-predictions.jsonl','x') as out,open(name+'-trace.jsonl','x') as log:
    for key,r in tasks.items():
        t=time.perf_counter()
        with tempfile.TemporaryDirectory() as d:
            try:
                root=Path(d)
                extract(r,root)
                patch,meta=repair.propose(root,r['problem_statement'],tree)
            except Exception as ex:patch,meta='',dict(error=repr(ex)[:120])
        print(json.dumps(dict(instance_id=key,model_name_or_path='Tackhammer-pilot',model_patch=patch)),file=out,flush=True)
        print(json.dumps(dict(id=key,proposal_s=time.perf_counter()-t,wall_s=time.perf_counter()-start,
            mlx_GB=mx.get_peak_memory()/1e9,rss_GB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1e9,
            locations=[meta.get('location')],error=meta.get('error'))),file=log,flush=True)
