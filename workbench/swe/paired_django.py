"""Extra local A/B verification. Never modifies strict Lite grades or test expectations."""
import argparse,json,re,tempfile,hashlib
from pathlib import Path
import harness,unseen
from lite300 import freeze,sha,read,encode

def signature(error):
    # A runner startup exception must arise inside the changed production file.
    frames=re.findall(r'File "/repo/([^"]+)", line (\d+)',error)
    lines=re.findall(r'^([\w.]+(?:Error|Exception): .+)$',error,re.M)
    if frames and lines and 'IMPULSE_GUEST_OK' in error:
        return [*frames[-1],lines[-1]]

def classify(runs,paths):
    clean,baseline,fixed,replay=runs
    # Non-target skips must match the original run by exact identity.
    def healthy(r):
        return r.get('status')==0 and 'passed' in r['cases'].values() and set(r['cases'].values())<={'passed','skipped'}
    def skipped(r):
        return {k for k,v in r['cases'].items() if v=='skipped'}
    if not healthy(clean) or not healthy(fixed) or not fixed.get('resolved') or skipped(clean)!=skipped(fixed):
        return 'inconclusive'
    expected=set(clean['cases'])
    if not expected.issubset(fixed['cases']):return 'lost coverage'
    if baseline.get('signature'):
        sig=baseline['signature']
        if sig==replay.get('signature') and sig[0] in paths and set(fixed['cases'])-expected:
            return 'startup repaired'
        return 'inconclusive'
    if not baseline.get('status') or not replay.get('status'):return 'inconclusive'
    if skipped(baseline)!=skipped(clean):return 'unstable'
    if baseline['cases']!=replay.get('cases') or set(fixed['cases'])!=set(baseline['cases']):
        return 'unstable'
    if not baseline.get('regression')==replay.get('regression')==0:return 'inconclusive'
    if not baseline.get('fail') or baseline['fail']!=replay.get('fail'):return 'inconclusive'
    if set(baseline['fail'])<= {'failed','passed'} and 'failed' in baseline['fail']:
        return 'behavior repaired'
    return 'inconclusive'

def execute(row,patch,original):
    with tempfile.TemporaryDirectory() as folder:
        root=Path(folder)
        harness.extract(row,root)
        details={}
        try:
            r=harness.evaluate(row,root,patch,original=original,details=details)
        except RuntimeError as exc:
            return dict(signature=signature(str(exc)),error=str(exc)[-800:])
        cases={k:v for k,v in details.items() if not k.startswith('description:')}
        return dict(r,cases=cases,all_green=bool(cases) and r['status']==0 and set(cases.values())=={'passed'})

def main(args):
    harness.DATA=unseen.DATA=args.run/'data'
    m=read(args.run/'manifest.json')
    db=unseen.rows()
    if m['dataset']!=hashlib.sha256(encode(db)).hexdigest():raise ValueError('Dataset changed')
    for f in sorted(args.batches.glob('v2-*/*__*.json')):
        g=read(f)
        if g['status']!='blocked' or db[g['id']]['repo']!='django/django':continue
        path=f.parent/'batch.json'
        if sha(path)!=g['batch'] or g['batch']!=read(f.parent/'seal.json')['batch']:raise ValueError(f)
        batch=read(path)
        key=g['id']
        if batch['source']!=sha(args.run/'manifest.json') or sha(harness.DATA/(key+'.tgz'))!=m['archives'][key]:raise ValueError(key)
        patch=next(item['patch'] for item in batch['rows'] if item['id']==key)
        paths=re.findall(r'^\+\+\+ b/(.+)$',patch,re.M)
        if not paths or any(p.startswith('tests/') for p in paths):raise ValueError(paths)
        runs=[]
        for name,diff in [('clean',''),('baseline',''),('patched',patch),('replay','')]:
            r=execute(db[key],diff,name=='clean')
            runs.append(r)
            print(key,name,r.get('n'),r.get('status'),r.get('signature'),flush=True)
        result=classify(runs,paths)
        freeze(args.output/f.name,dict(id=key,seal=g['batch'],verdict=result,runs=runs,strict=g['status'],
            harness=sha(Path(harness.__file__)),paired=sha(Path(__file__))))
        print(result,flush=True)
if __name__=='__main__':
    cli=argparse.ArgumentParser()
    for k in ('run','batches','output'):cli.add_argument(k,type=Path)
    main(cli.parse_args())
