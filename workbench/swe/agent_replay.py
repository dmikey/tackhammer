"""Frozen mini-SWE-agent predictions. Evaluator tests run only after prediction."""
import difflib
import json
import re
import sys
from pathlib import Path
import trial
from next_suite import tasks
from next_trial import digest


def ranked(root, issue):
    from focus import rank, prior
    import locate
    from repair_context import operator_sites, notation_sites
    sites = operator_sites(root,issue) or notation_sites(root,issue)
    if len(sites)==1:
        return sites[0]
    locations = rank(root, issue, None)
    if not locations:
        return None
    tree = json.loads(Path('router.json').read_text())
    paths = {root/p for (p,_,_),_ in locations[:8]}
    blocks = locate.candidates(root,issue,paths)
    # Score the same Impulse features once per block, including nested functions.
    scores = [(file,i,locate.score(tree,f)) for (file,i,_),f in blocks.items()]
    def relevance(item):
        (p,a,b), features = item
        confidence = max((confidence for file,i,confidence in scores
                          if p==file and a<=i<=b), default=0)
        return prior(features) + 15*confidence + 40*features['title_name']
    (path, start, end), _ = max(locations,key=relevance)
    signatures = re.findall(r'(?m)^ *def (\w+)\(', issue)
    if len(signatures)==1:
        matches = [(p,a,b) for (p,a,b),_ in locations
                   if re.match(r' *def '+re.escape(signatures[0])+r'\(', (root/p).read_text().splitlines()[a-1])]
        if len(matches)==1:
            path,start,end = matches[0]
    source = (root/path).read_text()
    # Center the view on executable lines nearest issue identifiers.
    words = locate.terms(issue.splitlines()[0])
    lines = source.splitlines()
    indices = range(start-1,min(end,len(lines)))
    if indices:
        best = max(indices, key=lambda i:len(words & locate.terms(lines[i])))
        start = max(start,best-5)
    return path,start,end


def propose(root, issue, action, tree, *, small=False):
    from repair_context import explicit_location, related_method, inherited_layout, repeated_site
    root = root.resolve()
    from swe_agent import repair, LocalPolicy
    location = explicit_location(root,issue) or ranked(root,issue)
    if not location:
        return '',dict(status='No target')
    path,start,end = location
    source = (root/path).read_text()
    tool = 'issue'
    suggestion = related_method(root,path,source,issue)
    if suggestion:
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
    def patch(candidate):
        return ''.join(difflib.unified_diff(source.splitlines(True), candidate.splitlines(True),
                                            'a/'+path, 'b/'+path))
    policy = LocalPolicy(small=small)
    policy.peers = (root/path).parent
    result, meta = repair(path, source, issue, start, patch,policy=policy,suggestion=suggestion,parallel=parallel)
    label = policy.label if meta['inference'] else meta.get('strategy') or tool
    return result or '', dict(engine='mini-SWE-agent '+label,location=[path,start,end],**meta)


def main(stage, name, *, small=False, workers=1):
    from functools import partial
    files = ['agent_replay.py','trial.py','focus.py','locate.py','router.json','next_suite.py','cohort.py',
             'harness.py','evidence_edits.py','../guest_check.py','../swe_agent.py','../repair_context.py','../engine.py','../mini_bridge.py',
             '../../run.py','../../inference/metal_next_prefix.py','../../inference/planner.py']
    manifest = {p:digest(p) for p in files}
    config = '../../'+('model-fast' if small else 'model')+'/config.json'
    manifest[config] = digest(config)
    predictions = name+'-predictions.jsonl'
    stamp = Path(name+'-predictions.sha256')
    if stage == 'predict':
        trial.predict(name, db=tasks(), manifest=manifest, agent=partial(propose,small=small))
        stamp.write_text(digest(predictions))
    elif stage == 'check':
        if stamp.read_text() != digest(predictions):
            raise ValueError('Predictions changed')
        trial.check(name,db=tasks(),manifest=manifest,baseline='next-base.jsonl',workers=workers)
    else:
        raise ValueError(stage)


if __name__ == '__main__':
    main(*sys.argv[1:3], small='--small' in sys.argv[3:], workers=2 if '--parallel' in sys.argv[3:] else 1)
