"""A new Lite slice. No patch, outcome or test metadata filters."""
import concurrent.futures,json,sys
from cohort import cohort,download
from harness import DATA,TEST

def tasks(data=DATA):
    used=set(TEST)|set(cohort())
    unused={}
    for p in data.glob('test*.json'):
        for e in json.loads(p.read_text())['rows']:
            r=e['row']
            key=r['instance_id']
            if r['repo']=='sympy/sympy' and key not in used:
                assert not e['truncated_cells']
                unused[key]=r
    keys=sorted(unused,reverse=True)[:12]
    assert len(keys)==12
    return {k:unused[k] for k in keys}

if __name__=='__main__':
    if sys.argv[1]=='fetch':
        with concurrent.futures.ThreadPoolExecutor(3) as pool:
            for k in pool.map(download,tasks().items()):print(k,flush=True)
    elif sys.argv[1]=='baseline':
        from harness import Path,extract,evaluate,tempfile
        for k,r in tasks().items():
            with tempfile.TemporaryDirectory() as d:
                try:
                    extract(r,Path(d))
                    result=evaluate(r,Path(d))
                except Exception as exc:
                    result={'error':str(exc)}
                print(json.dumps(dict(id=k,**result)),flush=True)
