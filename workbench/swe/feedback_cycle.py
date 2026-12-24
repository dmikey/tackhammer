"""Small, failure-stratified development trials. Never writes benchmark results."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

import lite300 as api


def choose(cases, limit):
    """Start with an actionable miss and a pass control, then vary failure and repo."""
    remaining = list(cases)
    chosen = []
    while remaining and len(chosen) < limit:
        seen = {c['kind'] for c in chosen}
        repos = {c['repo'] for c in chosen}
        def priority(c):
            control = c['kind'] == 'verified'
            prefer = control if len(chosen)==1 else not control
            return (not prefer, c['kind'] in seen, c['repo'] in repos,
                    c['cost'], c['id'])
        pick = min(remaining,key=priority)
        chosen.append(pick)
        remaining.remove(pick)
    return chosen


def candidates(run, manifest, digest, recheck=None):
    live = run/'live'
    for key in manifest['ids']:
        name = key+'.json'
        record = (recheck or run/'grades')/name
        if not record.exists():
            if recheck: continue
            record = live/name
            if not record.exists():
                continue
            if api.read(live/'run.json')['run'] != digest:
                raise ValueError('Wrong live verifier')
        path = run/'predictions'/name
        sha = api.sha(path)
        pred = api.load_prediction(path,key,digest)
        r = api.read(record)
        if 'grade' in r:
            from rolling_grades import staged
            r = staged(live,key,digest,sha)
            if r is None:
                continue
        if r['id'] != key or r['prediction'] != sha:
            raise ValueError('Unmatched receipt')
        status = api.outcome(r['base'],pred,r['receipt'])
        if status not in ('verified','failed','no_patch'):
            continue
        kind = status
        if status == 'failed' and r['receipt'].get('regression'):
            kind = 'regression'
        if status == 'no_patch':
            kind += '/' + (pred.get('trace',{}).get('anchor_rejection') or 'other')
        yield dict(id=key,repo=key.split('__')[0],kind=kind,cost=round(pred['seconds']+r['seconds'],2),
                   prediction=sha,receipt=str(record.relative_to(run)),receipt_sha=api.sha(record))


def inputs(run):
    api.harness.DATA = api.unseen.DATA = api.cohort.DATA = run/'data'
    db = api.unseen.rows()
    manifest = api.read(run/'manifest.json')
    if api.ordered(db)!=manifest['ids'] or hashlib.sha256(api.encode(db)).hexdigest()!=manifest['dataset']:
        raise ValueError('Dataset changed')
    return db,manifest,api.sha(run/'manifest.json')


def retry_argument(root, row, checkpoint, anchor=False):
    """Diagnostic replay of the changed operation alone. No grading inputs."""
    import agent_replay
    from functools import partial
    from contrast_retry import coordinated_argument, local_ask
    from symbol_anchor import argument_requirement
    import difflib
    issue = row['problem_statement']
    location = agent_replay.source_location(root,issue,{})
    trace = dict(actions=[],inference=[],diagnostic=True)
    if not location:
        return '',trace
    path = location[0]
    source = (root/path).read_text()
    if not anchor and not argument_requirement(source,issue):
        return '',trace
    def admission():
        checkpoint.acquire(on_wait=lambda:print('Waiting for background model slot',flush=True))
        checkpoint()
    admission.pending=checkpoint.pending
    ask = partial(local_ask(trace['inference'],checkpoint=admission),pair='numbered')
    def submit(candidate):
        return ''.join(difflib.unified_diff(source.splitlines(True),candidate.splitlines(True),
                                             'a/'+path,'b/'+path))
    if anchor:
        from anchored_retry import anchored_retry
        from contrast_retry import retry_region
        low,high,context=retry_region(source,issue,*location[1:])
        trace['location']=[path,low,high]
        try:
            patch=anchored_retry(source,issue,path,low,high,submit,
                                 partial(local_ask(trace['inference'],checkpoint=admission),pair='single'),
                                 '',trace,independent=True,evidence=context,numbered=True)
        except (SyntaxError,ValueError) as exc:
            trace['anchor_rejection']=str(exc)[:180]
            patch=''
    else:
        patch = coordinated_argument(source,issue,path,submit,ask,trace)
    return patch or '',trace


def predict(row, argument_only=False, anchor_only=False):
    begin = time.monotonic()
    import engine, agent_replay
    from model_slot import ModelSlot
    slot = ModelSlot()
    checkpoint = api.CooperativeTurn(slot,engine.release_model,quantum=45)
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder).resolve()
        api.harness.extract(row, root)
        start = time.monotonic()
        preparation = start-begin
        if not (argument_only or anchor_only):
            checkpoint.acquire(on_wait=lambda:print('Waiting for background model slot',flush=True))
            print('Model slot acquired in',round(time.monotonic()-start,2),'seconds',flush=True)
        try:
            with api.harness.prediction_owner(checkpoint,engine.release_model):
                if argument_only or anchor_only:
                    patch,trace = retry_argument(root,row,checkpoint,anchor_only)
                else:
                    patch,trace = agent_replay.propose(root,row['problem_statement'],'mini-SWE-agent',None,
                                                      medium=True,checkpoint=checkpoint)
        finally:
            try:
                engine.release_model()
            finally:
                slot.release()
    trace.update(checkpoint.metrics())
    trace['preparation_seconds'] = round(preparation,3)
    generated = sum(r.get('seconds',0) for r in trace.get('inference',[]))
    trace['generation_seconds'] = round(generated,3)
    trace['other_seconds'] = round(time.monotonic()-begin-preparation-generated-
                                   checkpoint.wait_seconds-checkpoint.vm_seconds,3)
    print('Timing', {k:v for k,v in trace.items() if k.endswith('_seconds')},flush=True)
    return patch,trace


def matched_cases(previous, digest):
    plan = api.read(previous/'cases.json')
    if plan['run'] != digest:
        raise ValueError('Only compare trials on the same frozen run')
    return plan['cases']


def probe(run, previous):
    """CPU-only development diagnostic. No generation, VM, or test-patch access."""
    import agent_replay
    from checkout_feedback import targets
    start = time.monotonic()
    db,manifest,digest = inputs(run)
    for case in matched_cases(previous,digest):
        key = case['id']
        if key not in manifest['ids'] or api.sha(run/'data'/(key+'.tgz')) != manifest['archives'][key]:
            raise ValueError('Invalid checkout')
        issue = db[key]['problem_statement']
        prior = api.load_prediction(run/'predictions'/(key+'.json'),key,digest)['trace']
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            api.harness.extract(dict(instance_id=key,base_commit=db[key]['base_commit']),root)
            loc = agent_replay.source_location(root,issue,{})
            tests = []
            if loc:
                path,anchor,_ = loc
                src = (root/path).read_text(errors='replace')
                tests = targets(root,path,src,src,issue,anchor=anchor)
            print(key, 'prior',prior.get('location'), 'static',loc,'selected',tests,
                  'elapsed',round(time.monotonic()-start,2),flush=True)


def rejected_cases(run, previous, cases, db, manifest):
    """Retry only prior edits vetoed by current static checks. No evaluator data."""
    from replay_guard import prepare
    from contrast_retry import validate
    from symbol_anchor import argument_requirement
    with tempfile.TemporaryDirectory() as tmp:
        for case in cases:
            key=case['id']
            if key not in manifest['ids']:
                raise ValueError('Unknown case')
            file=previous/'predictions'/(key+'.json')
            prediction=api.read(file)
            if not prediction['patch']:
                continue
            sha=api.sha(file)
            if api.read(previous/'checks'/file.name)['prediction']!=sha:
                raise ValueError('Unmatched trial prediction')
            pair=prepare(run,Path(tmp),manifest,dict(case,prediction=sha),prediction)
            if not pair:
                continue
            try:
                validate(pair['before'],pair['after'],pair['path'])
                required=argument_requirement(pair['before'],db[key]['problem_statement'])
                if required:
                    required(pair['after'])
            except (ValueError,SyntaxError,RecursionError) as error:
                print('Retrying',key,str(error)[:140],flush=True)
                yield case


def cycle(run, output, limit, previous=None, rejected=False, argument_only=False, anchor_only=False):
    db,manifest,digest = inputs(run)
    if output == run or run in output.parents:
        raise ValueError('Use a separate development directory')
    plan = output/'cases.json'
    if plan.exists():
        cases = matched_cases(output,digest)
    elif previous:
        cases = matched_cases(previous,digest)
        if rejected:
            cases = list(rejected_cases(run,previous,cases,db,manifest))
            if not cases:
                print('No rejected edits in prior trial')
                return
    else:
        pool = candidates(run,manifest,digest)
        if anchor_only:
            pool = (c for c in pool if c['kind'].startswith('no_patch/'))
        cases = choose(pool,limit)
    if not cases:
        raise ValueError('No checked cases with valid baselines yet')
    api.freeze(plan,dict(run=digest,cases=cases,argument_only=argument_only,anchor_only=anchor_only,code={str(f):api.sha(f) for root in
        (Path('.'),Path('..')) for f in root.glob('*.py') if not f.name.startswith('test')}))
    print('Development sample',[(c['id'],c['kind']) for c in cases],flush=True)
    for case in cases:
        key = case['id']
        if key not in manifest['ids']:
            raise ValueError('Invalid case')
        if (output/'pause').exists() or (run/'pause').exists():
            return
        filename = key+'.json'
        predfile = run/'predictions'/filename
        if case['receipt'] not in ('live/'+filename, 'grades/'+filename):
            raise ValueError('Invalid receipt path')
        receipt = run/case['receipt']
        if (api.sha(predfile)!=case['prediction'] or api.sha(receipt)!=case['receipt_sha']
                or api.sha(run/'data'/(key+'.tgz'))!=manifest['archives'][key]):
            raise ValueError('Changed case inputs')
        row = {k:db[key][k] for k in ('instance_id','base_commit','repo','problem_statement')}
        target = output/'predictions'/filename
        final = output/'checks'/filename
        print('Checking',key,flush=True)
        if not target.exists():
            start = time.monotonic()
            patch,trace = predict(row,argument_only,anchor_only)
            api.freeze(target,dict(patch=patch,trace=trace,seconds=time.monotonic()-start))
        result = api.read(target)
        frozen = api.sha(target)
        if not final.exists():
            checking = time.monotonic()
            old = api.load_prediction(predfile,key,digest)
            prior = api.read(receipt)
            prior = prior.get('grade',prior)
            patch = result['patch']
            if not patch:
                check,method = {},'no patch'
            elif patch == old['patch']:
                check,method = prior['receipt'],'identical patch, prior receipt'
            else:
                # Run only changed patches against the original verifier in a separate process.
                work = run/'frozen/runtime/workbench/swe'
                subprocess.run([str(work/'../../.venv/bin/python'),'-Bu','-c',VERIFY,
                                str(run),key,str(target),str(output/'vm'/filename)],
                               cwd=work,check=True)
                vm = api.read(output/'vm'/filename)
                if vm['prediction']!=frozen or vm['run']!=digest:
                    raise ValueError('Stale VM result')
                check,method = vm['receipt'],'fresh VM'
            if api.sha(target)!=frozen:
                raise ValueError('Changed prediction')
            api.freeze(final,dict(outcome=api.outcome(prior['base'],result,check),
                                  prediction=frozen,method=method,check_seconds=time.monotonic()-checking))
        verdict = api.read(final)
        if verdict['prediction']!=frozen:
            raise ValueError('Changed trial')
        print(key,case['kind'],'->',verdict['outcome'],verdict['method'],round(result['seconds'],1),
              'queue',result['trace'].get('queue_seconds','unknown'),flush=True)


VERIFY = """
from pathlib import Path
import sys, lite300 as a
run,key,pred,dest = sys.argv[1:]
a.harness.DATA = a.unseen.DATA = a.cohort.DATA = Path(run)/'data'
manifest = a.read(Path(run)/'manifest.json')
for file in ('harness.py','lite300.py','guest_profiles.py','linux-packages.json','../guest_check.py','regrade.py','unseen.py',str(a.harness.DATA/'runtime2.tar')):
    if a.sha(Path(file))!=manifest['files'][file]:
        raise ValueError('Verifier mismatch')
if not Path(dest).exists():
    matched = a.sha(Path(pred))
    check = a.check(a.unseen.rows()[key],a.read(Path(pred))['patch'])
    if a.sha(Path(pred)) != matched:
        raise ValueError('Modified during verification')
    a.freeze(Path(dest),dict(prediction=matched,run=a.sha(Path(run)/'manifest.json'),receipt=check))
"""


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('run',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--limit',type=int,default=4)
    parser.add_argument('--match',type=Path,help='Reuse the exact development cohort of another trial')
    parser.add_argument('--probe',action='store_true',help='Replay source ranking and local test selection only')
    parser.add_argument('--rejected-only', action='store_true')
    parser.add_argument('--argument-only',action='store_true')
    parser.add_argument('--anchor-only',action='store_true',help='Run only the source substitution step on prior abstentions')
    args = parser.parse_args()
    if args.anchor_only and (args.argument_only or args.probe or args.rejected_only):
        parser.error('Choose a single diagnostic mode')
    if args.rejected_only and (not args.match or args.probe):
        parser.error('Use --rejected-only with --match and without --probe')
    if args.probe:
        probe(args.run.resolve(),args.output.resolve())
        sys.exit(0)
    cycle(args.run.resolve(),args.output.resolve(),args.limit,args.match,args.rejected_only,args.argument_only,args.anchor_only)
