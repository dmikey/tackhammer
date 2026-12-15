"""First post-pilot cohort. No test or reference patch filters."""
from harness import DATA,TEST,DEV,extract,evaluate,json,Path,re,tempfile,subprocess

def cohort():
    tasks={}
    for f in DATA.glob('test*.json'):
        for e in json.loads(f.read_text())['rows']:
            r=e['row']
            key=r['instance_id']
            if key in TEST+DEV or r['repo']!='sympy/sympy':continue
            if re.search(r'\w+\(\)',r['problem_statement'].splitlines()[0]):
                assert not e['truncated_cells']
                tasks[key]=r
    assert len(tasks)==11
    return dict(sorted(tasks.items()))

def download(pair):
    key,r=pair
    dest=DATA/(key+'.tgz')
    if not dest.exists():
        tmp=dest.with_suffix('.part')
        subprocess.run(['curl','--retry','2','--max-time','75','-fsSL',f"https://codeload.github.com/{r['repo']}/tar.gz/{r['base_commit']}",'-o',tmp],check=True)
        tmp.replace(dest)
    return key

if __name__=='__main__':
    import sys,concurrent.futures
    db=cohort()
    if 'fetch' in sys.argv:
        with concurrent.futures.ThreadPoolExecutor(3) as pool:
            for k in pool.map(download,db.items()): print(k,flush=True)
    else:
        for key,r in db.items():
            with tempfile.TemporaryDirectory() as d:
                try:
                    extract(r,Path(d))
                    result=evaluate(r,Path(d))
                except Exception as e: result=dict(error=str(e))
                print(json.dumps(dict(id=key,**result)),flush=True)
