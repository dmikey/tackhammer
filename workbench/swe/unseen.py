"""One-shot SWE-bench Lite cross-repository evaluation, independent of prior SymPy cohorts."""
import hashlib, json, sys, concurrent.futures
from harness import DATA, HERE, TEST, DEV
from cohort import cohort, download
from next_suite import tasks

LOCK = HERE/'evidence'/'unseen-12.json'

def rows():
    return {e['row']['instance_id']:e['row'] for p in sorted(DATA.glob('test*.json'))
            for e in json.loads(p.read_text())['rows'] if not e['truncated_cells']}

def select():
    excluded = set(TEST+DEV)|set(tasks())|set(cohort())|{p.stem for p in DATA.glob('*.tgz')}
    db = rows()
    eligible = sorted(set(db)-excluded,key=lambda k:hashlib.sha256(('tackhammer-v1:'+k).encode()).digest())
    chosen = {}
    for k in eligible:
        chosen.setdefault(db[k]['repo'],k)
    if len(chosen)!=12:
        raise ValueError('Expected twelve repositories')
    with LOCK.open('x') as out:
        json.dump({k:{field:db[k][field] for field in ('repo','base_commit')} for k in chosen.values()},out,indent=2)
        out.write('\n')

def cases(*,evaluation=False):
    db = rows()
    locked = json.loads(LOCK.read_text())
    assert len(locked)==len({v['repo'] for v in locked.values()})==12
    result = {}
    for k,metadata in locked.items():
        row = db[k]
        assert all(row[key]==value for key,value in metadata.items())
        result[k] = row if evaluation else {key:row[key] for key in ('instance_id','repo','base_commit','problem_statement')}
    return result

def baseline(name, db, manifest):
    import tempfile
    from pathlib import Path
    from harness import extract, evaluate
    frozen = json.loads(Path(name+'-freeze.json').read_text())
    predictions = [json.loads(line)['instance_id'] for line in Path(name+'-predictions.jsonl').read_text().splitlines()]
    if frozen != dict(hashes=manifest,cases=list(db)) or predictions != list(db):
        raise ValueError('Mismatch with prediction freeze')
    path = name+'-base.jsonl'
    with open(path,'x') as out:
        for key,row in db.items():
            with tempfile.TemporaryDirectory() as d:
                try:
                    extract(row,Path(d))
                    receipt = evaluate(row,Path(d))
                except Exception as exc:
                    receipt = dict(error=str(exc)[:180])
                print(json.dumps(dict(id=key,**receipt)),file=out,flush=True)
                print(key,receipt.get('baseline',False),flush=True)
    return path

if __name__=='__main__':
    if sys.argv[1]=='select':
        select()
    elif sys.argv[1]=='fetch':
        with concurrent.futures.ThreadPoolExecutor(3) as pool:
            for key in pool.map(download,cases().items()):
                print(key,flush=True)
