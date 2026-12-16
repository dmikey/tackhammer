"""Matched evaluation of a deterministic one-per-repository sample of SWE-bench Lite."""
import hashlib,json,os,sys,tempfile,time
from pathlib import Path
import harness,unseen,cohort,lite300
from regrade import check
if len(sys.argv)!=3 or sys.argv[1] not in ('freeze','predict','verify'):
    raise SystemExit('Usage: hybrid_replay.py freeze|predict|verify OUTPUT_DIRECTORY (set F to frozen Lite run)')
stage=sys.argv[1]
out=Path(sys.argv[2])
out.mkdir(exist_ok=True,parents=True)
f=Path(os.environ['F'])
harness.DATA=unseen.DATA=cohort.DATA=f/'data'
db=unseen.rows()
manifest=lite300.read(f/'manifest.json')
assert len(db)==300 and hashlib.sha256(lite300.encode(db)).hexdigest()==manifest['dataset']
ids={}
for k in sorted(db,key=lambda k:hashlib.sha256(('hybrid-m1-v1:'+k).encode()).digest()):
    ids.setdefault(db[k]['repo'],k)
assert len(ids)==12
lite300.freeze(out/'sample.json',ids)
if stage=='freeze':
    print(ids)
    sys.exit()
if stage=='predict':
    import engine,agent_replay,swe_agent,run
    from run import mx
    for module in (engine,run,swe_agent):
        assert Path(module.__file__).resolve().is_relative_to(Path('../..').resolve()),module
    print(run.__file__)
    inputs=[Path('../engine.py'), Path('../swe_agent.py'), Path('../../run.py'),
            Path('router.json'), Path('locate.py'), Path('agent_replay.py'),
            *Path('..').glob('hybrid_specialists.py'), *Path('../../inference').glob('*.py'),
            *Path('..').glob('lora-q35-*/adapter/*')]
    hashes={str(p):lite300.sha(p) for p in inputs}
    lite300.freeze(out/'source.json',hashes)
    for k in ids.values():
        dest=out/(k+'.json')
        if dest.exists(): continue
        assert lite300.sha(harness.DATA/(k+'.tgz'))==manifest['archives'][k]
        row={field:db[k][field] for field in ('instance_id','base_commit','repo','problem_statement')}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            harness.extract(row,root)
            mx.reset_peak_memory()
            t=time.monotonic()
            patch,trace=agent_replay.propose(root,row['problem_statement'],'mini-SWE-agent',None,medium=True)
            mx.synchronize()
            elapsed=time.monotonic()-t
            lite300.freeze(dest,dict(id=k,patch=patch,trace=trace,seconds=elapsed,peak=mx.get_peak_memory()))
            print(k,trace['status'],round(elapsed,2),flush=True)
    lite300.freeze(out/'seal.json',{k:lite300.sha(out/(k+'.json')) for k in ids.values()})
elif stage=='verify':
    seal=lite300.read(out/'seal.json')
    for k in ids.values():
        dest=out/(k+'.json')
        assert seal[k]==lite300.sha(dest)
        pred=lite300.read(dest)
        receipt=out/(k+'.verified')
        if receipt.exists(): continue
        if not pred['patch']:
            lite300.freeze(receipt,{'outcome':'no_patch'})
            continue
        base=check(db[k],'')
        test=check(db[k],pred['patch']) if base.get('baseline') else {}
        result=lite300.outcome(base,pred,test)
        lite300.freeze(receipt,dict(outcome=result,base=base,test=test))
        print(k,result,flush=True)
