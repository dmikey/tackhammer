"""Evaluate a separate source-only intervention on earlier empty predictions."""
from pathlib import Path
import sys
import time
import hashlib
import json
import tempfile


def main(run, output, limit=None, previous=None, follow=False):
    # Some frozen dependencies prepend their own workbench to sys.path.
    # Bind the trial components before importing the baseline runner.
    import model_slot, focus, symbol_anchor, swe_agent, anchored_retry, contrast_retry, agent_replay
    for module in (model_slot,focus,symbol_anchor,swe_agent,anchored_retry,contrast_retry,agent_replay):
        if Path(module.__file__).resolve().parent != Path(__file__).resolve().parent:
            raise ImportError(f'Wrong experiment module: {module.__file__}')
    from model_slot import ModelSlot
    import lite300 as suite
    import engine
    import run as decoder
    assert Path(decoder.__file__).resolve()==Path('../../run.py').resolve()
    suite.harness.DATA = suite.unseen.DATA = suite.cohort.DATA = run/'data'
    manifest = suite.read(run/'manifest.json')
    digest = suite.sha(run/'manifest.json')
    db = suite.unseen.rows()
    if hashlib.sha256(suite.encode(db)).hexdigest() != manifest['dataset']:
        raise ValueError('changed dataset')
    keys = manifest['ids'][:limit]
    sources = {key:suite.sha(run/'predictions'/(key+'.json')) for key in keys}
    code = {p.name:suite.sha(p) for p in Path(__file__).parent.glob('*.py')}
    metadata=dict(previous=digest,inputs=sources,changes=code)
    if previous:
        if suite.read(previous/'retry.json')['inputs']!=sources:
            raise ValueError('retry inputs changed')
        metadata['previous_trial']=suite.sha(previous/'retry.json')
    suite.freeze(output/'retry.json',metadata)
    trial = suite.sha(output/'retry.json')
    for key in keys:
        original = run/'predictions'/(key+'.json')
        prior = suite.load_prediction(original,key,digest)
        target = output/'predictions'/(key+'.json')
        if prior['patch'] or target.exists():
            continue
        if previous:
            old=previous/'predictions'/target.name
            if follow:
                deadline = time.monotonic()+3600*24
                while not old.exists():
                    if (run/'pause').exists() or time.monotonic()>=deadline:
                        print('Stopped waiting at',key,flush=True)
                        return
                    time.sleep(20)
            if not old.exists():continue
            prior=suite.load_prediction(old,key,metadata['previous_trial'])
            if prior['patch']:continue
        if suite.sha(run/'data'/(key+'.tgz'))!=manifest['archives'][key]:
            raise ValueError('changed archive')
        clean = {k:db[key][k] for k in ('instance_id','base_commit','repo','problem_statement')}
        with tempfile.TemporaryDirectory() as tmp:
            suite.harness.extract(clean,Path(tmp))
            if previous:
                evidence=prior['trace'].get('retrieval',{})
                if evidence.get('level',2)>=2 or evidence.get('confidence',0)>=.5:continue
                loc=symbol_anchor.declarations(tmp,clean['problem_statement'])
                if not loc or list(loc[:2])==prior['trace']['location'][:2]:continue
                print('Relocated',key,loc,flush=True)
            slot = ModelSlot()
            def handoff():
                if slot.foreground_waiting():
                    engine.release_model()
                    slot.release()
                    slot.acquire()
            with slot:
                start = time.monotonic()
                try:
                    patch,trace=agent_replay.propose(Path(tmp),clean['problem_statement'],'mini-SWE-agent',None,medium=True,checkpoint=handoff)
                    result=dict(id=key,run=trial,patch=patch,trace=trace,seconds=time.monotonic()-start,
                                mlx_peak_bytes=decoder.mx.get_peak_memory())
                finally:
                    engine.release_model()
        suite.freeze(target,dict(value=result,digest=hashlib.sha256(suite.encode(result)).hexdigest()))
        print(key,trace.get('status'),trace.get('actions'),trace.get('anchor_rejection'),flush=True)
    print('Retry complete',flush=True)


if __name__=='__main__':
    main(Path(sys.argv[1]),Path(sys.argv[2]),int(sys.argv[3]),Path(sys.argv[4]) if len(sys.argv)>4 else None, follow='--follow' in sys.argv[5:])
