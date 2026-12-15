"""Re-evaluate sealed local submissions after changing the offline guest, without model access."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import time

from harness import extract, evaluate
from unseen import cases, LOCK

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def read_sealed(folder, name):
    path = folder/(name+'-predictions.jsonl')
    sha = digest(path)
    if sha != (folder/(name+'-predictions.sha256')).read_text().strip():
        raise ValueError('Prediction digest mismatch')
    frozen = json.loads((folder/(name+'-freeze.json')).read_text())
    rows = list(map(json.loads,path.read_text().splitlines()))
    ids = [r['instance_id'] for r in rows]
    if ids != frozen['cases'] or ids != list(json.loads(LOCK.read_text())) or frozen['hashes']['evidence/unseen-12.json'] != digest(LOCK):
        raise ValueError('Frozen membership changed')
    return sha, {r['instance_id']:r['model_patch'] for r in rows}

def check(row, patch):
    with tempfile.TemporaryDirectory() as folder:
        try:
            extract(row,Path(folder))
            return evaluate(row,Path(folder),patch)
        except Exception as exc:
            return {'error':str(exc)[-480:]}

def regrade(folder, names, target):
    submissions = {name:read_sealed(folder,name) for name in names}
    db = cases(evaluation=True)
    here = Path(__file__).resolve().parent
    manifest = {f:digest(here/f) for f in ('harness.py','guest_profiles.py','linux-packages.json','regrade.py','unseen.py','../guest_check.py')}
    with target.open('x') as out:
        print(json.dumps(dict(verifier=manifest,predictions={k:v[0] for k,v in submissions.items()})),file=out,flush=True)
        for key,row in db.items():
            start = time.monotonic()
            base = check(row,'')
            results = {}
            for name,(_,patches) in submissions.items():
                patch = patches[key]
                receipt = check(row,patch) if patch else {}
                passed = bool(base.get('baseline') and receipt.get('resolved') and receipt.get('status')==0)
                results[name]=dict(patch=bool(patch),receipt=receipt,passed=passed)
            print(json.dumps(dict(id=key,base=base,checks=results,seconds=time.monotonic()-start)),file=out,flush=True)
            print(key,base.get('baseline',False),[v['passed'] for v in results.values()],flush=True)

if __name__=='__main__':
    regrade(Path(sys.argv[1]),sys.argv[3:],Path(sys.argv[2]))
