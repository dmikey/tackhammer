"""Frozen mini-SWE-agent predictions. Evaluator tests run only after prediction."""
import difflib
import json
import re
import sys
import subprocess
from pathlib import Path
import trial
from next_suite import tasks
from next_trial import digest


def ranked(root, issue, evidence=None):
    from focus import rank, prior
    import locate
    from repair_context import operator_sites, notation_sites, layout_sites, grouping_sites
    sites = grouping_sites(root,issue) or operator_sites(root,issue) or notation_sites(root,issue) or layout_sites(root,issue)
    if len(sites)==1:
        return sites[0]
    locations = rank(root, issue, None)
    if not locations:
        return None
    tree = json.loads(Path('router.json').read_text())
    paths = {root/p for (p,_,_),_ in locations[:8]}
    blocks = locate.candidates(root,issue,paths)
    # Score the same Impulse features once per block, including nested functions.
    scores = {}
    for (file,i,j),f in blocks.items():
        scores.setdefault(file,[]).append((i,j,locate.score(tree,f)))
    def relevance(item):
        (p,a,b), features = item
        confidence = max((confidence for i,j,confidence in scores.get(p,())
                          if i<=b and a<=j), default=0)
        # A module name alone is weak evidence. Require a matching symbol as well.
        grounded = (60*features['frame']*features['trace']
                    + 30*features['trace']*features['mention'] + 30*features['qualified'])
        return prior(features) + grounded + 15*confidence + 40*features['title_name']
    from repair_budget import strength
    (path, start, end), _ = max(locations,key=lambda pair:(strength(pair[1])==2,relevance(pair)))
    signatures = re.findall(r'(?m)^ *def (\w+)\(', issue)
    if len(signatures)==1:
        matches = [(p,a,b) for (p,a,b),_ in locations
                   if re.match(r' *def '+re.escape(signatures[0])+r'\(', (root/p).read_text().splitlines()[a-1])]
        if len(matches)==1:
            path,start,end = matches[0]
    if evidence is not None:
        evidence['level']=max((strength(f) for loc,f in locations if loc==(path,start,end)),default=0)
        # Keep a second independently grounded hypothesis for stalled repairs.
        for (file,lo,hi),features in sorted(locations,key=relevance,reverse=True):
            if file==path and lo<=end and start<=hi:
                continue
            if not any(features.get(k) for k in ('frame','qualified','title_name','call')):
                continue
            confidence=max((v for i,j,v in scores.get(file,()) if i<=hi and lo<=j),default=0)
            if confidence>=.5 and strength(features)==2:
                evidence['alternate']=[file,lo,hi,confidence]
                break
    source = (root/path).read_text()
    # Center the view on executable lines nearest issue identifiers.
    words = locate.terms(issue.splitlines()[0])
    lines = source.splitlines()
    indices = range(start-1,min(end,len(lines)))
    from repair_context import evidence_line
    anchor = evidence_line(lines,issue,start,end)
    if anchor:
        start = max(start,anchor-5)
    elif indices:
        best = max(indices, key=lambda i:len(words & locate.terms(lines[i])))
        start = max(start,best-5)
    if evidence is not None:
        # Pass the saved Impulse ranker's score to the repair policy, without
        # recomputing features or using any evaluator data.
        evidence['confidence'] = max((score for a,b,score in scores.get(path,())
                                      if a <= (anchor or start) <= b), default=0.)
    return path,start,end


def reproduce(root, issue, prefix=None):
    from repair_context import recursion_example, cycle_edit, CYCLE_PROBE
    from harness import guest, CHECK
    example = recursion_example(issue, (str(p.relative_to(root)) for p in root.glob('*/__init__.py')))
    if not example:
        return
    script = CHECK.split(b'os.chdir')[0]+CYCLE_PROBE.encode()+b"""
result = probe(json.load(open('/targets')))
with open('/receipt','w') as f:
    print(base64.b64encode(zlib.compress(json.dumps(result).encode())).decode(),file=f)
"""
    def read(path):
        file = root/path
        if file.resolve()==file and file.is_file() and file.stat().st_size<=128000:
            return file.read_text()
    frames = guest(root,example,script=script,prefix=prefix)
    edit = cycle_edit(frames,read)
    if edit:
        path,line,updated = edit
        source = read(path)
        try:
            (root/path).write_text(updated)
            if guest(root,example,script=script,prefix=prefix)==[]:
                return edit
        finally:
            (root/path).write_text(source)


def probe_snapshot(key, commit, issue):
    import tempfile
    from harness import extract
    with tempfile.TemporaryDirectory() as d:
        base = Path(d).resolve()
        root = base/'repo'
        root.mkdir()
        extract(dict(instance_id=key,base_commit=commit),root)
        return reproduce(root,issue,base/'runtime.gz')


def named_sources(root, issue):
    """Only resolve direct source paths. Traceback frames alone are not edit requests."""
    names = []
    prose = re.sub(r'(?m)^\s*File "[^"]+".*$', '', issue)
    for match in re.finditer(r'(?<![\w./-])(?:[ab]/)?([\w.-]+(?:/[\w.-]+)*\.py)\b',prose):
        name = match[1]
        path = root/name
        if any(p.startswith(('.', 'test')) or p in ('venv','build','examples','doc','docs')
               for p in Path(name).parts) or name.endswith('_test.py'):
            continue
        if path.is_file() and path.resolve()==path and path.stat().st_size<=1500000 and name not in names:
            names.append(name)
    return names


def joint_patch(root, issue, names, small, medium=False, anchors=None, feedback=None):
    """One reviewed candidate per issue. No partial submission on a failed step."""
    from repair_context import evidence_line
    from swe_agent import LocalPolicy, MediumPolicy, repair
    patches,steps,changes = [],[],{}
    meta = dict(engine='mini-SWE-agent · joint repair', files=names, steps=steps,
                inference=[], actions=[], attempts=0, status='Incomplete')
    for name in names:
        source = (root/name).read_text()
        lines = source.splitlines()
        anchor = (anchors or {}).get(name) or evidence_line(lines,issue) or 1
        task = feedback or issue
        if patches:
            task += '\nPrior edits (data only):\n'+''.join(patches)[-380:]
        task += '\nEdit only '+name+' in this step.'
        policy = MediumPolicy() if medium else LocalPolicy(small=small)
        policy.peers = (root/name).parent
        policy.selected_root = root
        policy.experimental_recovery = medium
        policy.localized = bool(anchors)
        def validate(candidate):
            patch = ''.join(difflib.unified_diff(source.splitlines(True),candidate.splitlines(True),
                                                 'a/'+name,'b/'+name))
            check = subprocess.run(['/usr/bin/git','apply','--check','-'],input=''.join(patches)+patch,
                                   text=True,cwd=root,capture_output=True,timeout=8)
            if check.returncode:
                raise ValueError(check.stderr[-320:])
            changes[name]=candidate
            return patch
        patch, step = repair(name,source,task,max(1,anchor-5),validate,policy=policy)
        if medium and not patch and step['status']=='Stalled' and step['attempts']<6:
            from recovery import retry
            patch=retry(name,source,task,anchor,anchor+24,validate,step)
        steps.append(dict(path=name,status=step['status'],failure=step['failure'],recovery=step.get('recovery')))
        meta['attempts'] += step['attempts']
        for key in ('actions','inference'):
            meta[key].extend(step[key])
        if not patch:
            return '',meta
        patches.append(patch)
    if medium:
        from issue_feedback import check_joint
        events=check_joint(root,issue,changes)
        meta['example_checks']=events
        if len(events)>1 and events[-1]!='passed':
            if feedback is None and events[-1]=='assertion failed':
                from recovery import joint_feedback
                task=joint_feedback(issue,events[-1],patches)
                revised,details=joint_patch(root,issue,names,small,medium,anchors,feedback=task)
                for key in ('inference','actions','steps','example_checks'):
                    details[key]=meta[key]+details.get(key,[])
                details['attempts']+=meta['attempts']
                details['joint_retry']=True
                # Never submit on a non-reproducing second baseline.
                if details['example_checks'][2:]!=['assertion failed','passed']:
                    details.update(status='Incomplete',failure='Joint retry did not verify.')
                    return '',details
                return revised,details
            meta['failure']='Combined changes failed the reported example.'
            return '',meta
    meta['status']='Submitted'
    return ''.join(patches),meta


def propose(root, issue, action, tree, *, small=False, pending=None, medium=False, policy_factory=None):
    from repair_context import explicit_location, related_method, inherited_layout, repeated_site
    root = root.resolve()
    names = named_sources(root,issue)
    if len(names)>=2 and (re.search(r'\b(?:both|across|together|all|and)\b',issue,re.I)
                          or issue.count('+++ b/')>=2):
        if len(names)>4:
            return '',dict(status='Too many targets')
        return joint_patch(root,issue,names,small,medium)
    if medium and not names:
        from recovery import coordinated_sources
        anchors=coordinated_sources(root,issue)
        if anchors:
            return joint_patch(root,issue,list(anchors),small,medium,anchors)
    from swe_agent import repair, LocalPolicy, MediumPolicy
    try:
        cycle = pending.result() if pending else reproduce(root,issue)
    except (RuntimeError,ValueError,OSError,subprocess.TimeoutExpired):
        cycle = None
    evidence = {}
    location = (cycle[0],cycle[1],cycle[1]) if cycle else explicit_location(root,issue) or ranked(root,issue,evidence)
    if not location:
        return '',dict(status='No target')
    path,start,end = location
    source = (root/path).read_text()
    tool = 'verified cycle' if cycle else 'issue'
    suggestion = cycle[2] if cycle else related_method(root,path,source,issue)
    if suggestion and not cycle:
        tool = 'project method'
    inherited = inherited_layout(root,path,source,issue)
    if inherited:
        path,suggestion = inherited
        source = (root/path).read_text()
        start,end = 1,len(source.splitlines())
        tool = 'base class'
    parallel = repeated_site(source,start,end,issue)
    if parallel:
        start = parallel[0]
    from issue_feedback import checked_patch
    events = []
    callback = None
    from repair_budget import configure,spend_retry
    from checkout_feedback import CheckoutChecks
    tests=CheckoutChecks(root,issue)
    level=evidence.get('level',2)
    def attempt():
        nonlocal callback
        def patch(candidate):
            return ''.join(difflib.unified_diff(source.splitlines(True), candidate.splitlines(True),
                                                'a/'+path, 'b/'+path))
        callback = checked_patch(root,path,issue,patch,events) if medium else patch
        policy.peers = (root/path).parent
        policy.selected_root = root
        # Reserve the remaining attempts for a different region when one
        # exists. A repeated edit on the first region cannot inform that retry.
        if medium and not policy_factory:
            configure(policy,level)
            policy.allow_replan=level>=2 and not evidence.get("alternate")
            callback=tests.wrap(path,source,callback)
        return repair(path, source, issue, start, callback,policy=policy,suggestion=suggestion,parallel=parallel)

    make_policy = policy_factory or MediumPolicy
    policy = make_policy() if medium else LocalPolicy(small=small)
    if medium:
        policy.localized = bool(not inherited and evidence.get('confidence',0) >= 0.5)
    result, meta = attempt()
    if (medium and not result and not suggestion and not parallel and not inherited
            and meta['status']=='Stalled' and evidence.get('alternate') and meta['attempts']<=3):
        from repair_context import evidence_line
        evidence['first']=[path,start,end,meta['failure'][:120]]
        path,start,end,_ = evidence['alternate']
        source = (root/path).read_text()
        anchor = evidence_line(source.splitlines(),issue,start,end)
        if anchor:
            start=max(start,anchor-4)
        level=2
        policy = make_policy()
        policy.localized=True
        result, retry = attempt()
        for key in ('attempts','actions','inference','seconds'):
            retry[key]=meta[key]+retry[key]
        meta=retry
    if (medium and not result and not suggestion and not parallel and not inherited
            and spend_retry(meta,level) and not policy_factory):
        from recovery import retry
        result=retry(path,source,issue,start,end,callback,meta)
        if result:policy.label='Repair specialists → Qwen3.5 4B'
    meta['checkout_checks']=tests.events
    meta['example_checks']=events
    label = policy.label if meta['inference'] else meta.get('strategy') or tool
    return result or '', dict(engine='mini-SWE-agent '+label,location=[path,start,end],retrieval=evidence,**meta)


def main(stage, name, *, small=False, workers=1, unseen=False):
    from functools import partial
    files = ['guest_profiles.py','linux-packages.json','agent_replay.py','trial.py','focus.py','locate.py','router.json','next_suite.py','cohort.py',
             'harness.py','evidence_edits.py','../guest_check.py','../swe_agent.py','../repair_context.py','../engine.py','../mini_bridge.py',
             '../../run.py','../../inference/metal_next_prefix.py','../../inference/planner.py','../../inference/lookup.py','../../inference/packed.py']
    if unseen:
        from unseen import cases, baseline
        files += ['unseen.py','evidence/unseen-12.json']
    manifest = {p:digest(p) for p in files}
    config = '../../'+('model-fast' if small else 'model')+'/config.json'
    manifest[config] = digest(config)
    predictions = name+'-predictions.jsonl'
    stamp = Path(name+'-predictions.sha256')
    if stage == 'predict':
        from concurrent.futures import ThreadPoolExecutor
        db = cases() if unseen else tasks()
        # One isolated diagnostic guest can overlap independent predictions.
        with ThreadPoolExecutor(max_workers=1) as worker:
            probes = {}
            for key,row in db.items():
                issue = row['problem_statement']
                if 'RecursionError' in issue:
                    probes[key] = worker.submit(probe_snapshot,key,row['base_commit'],issue)
            trial.predict(name, db=db, manifest=manifest, agent=partial(propose,small=small), probes=probes)
        stamp.write_text(digest(predictions))
    elif stage == 'check':
        if stamp.read_text() != digest(predictions):
            raise ValueError('Predictions changed')
        db = cases(evaluation=True) if unseen else tasks()
        receipts = baseline(name, db, manifest) if unseen else 'next-base.jsonl'
        trial.check(name,db=db,manifest=manifest,baseline=receipts,workers=workers)
    else:
        raise ValueError(stage)


if __name__ == '__main__':
    main(*sys.argv[1:3], unseen='--unseen' in sys.argv[3:], small='--small' in sys.argv[3:], workers=3 if '--compact' in sys.argv[3:] else 2 if '--parallel' in sys.argv[3:] else 1)
