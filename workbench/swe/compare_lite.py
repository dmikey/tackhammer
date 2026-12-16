"""Compare two complete local Lite runs without giving the solver grade data."""
from collections import Counter
import json
from pathlib import Path
from statistics import median

from lite300 import load_prediction, outcome, read, recheck_directory, sha


def summarize(root, verifier):
    run = sha(root/'manifest.json')
    manifest = read(root/'manifest.json')
    sealed = read(root/'sealed.json')
    grades = recheck_directory(root, verifier)
    ids = manifest['ids']
    if len(set(ids)) != 300 or len(ids) != 300 or set(ids) != set(sealed):
        raise ValueError('Expected 300 distinct sealed predictions')
    totals, models, failures, statuses = Counter(), Counter(), Counter(), {}
    latency = []
    for key in ids:
        path = root/'predictions'/(key+'.json')
        pred = load_prediction(path, key, run)
        if sha(path) != sealed[key]:
            raise ValueError(f'Changed prediction for {key}')
        latency.append(pred['seconds'])
        trace = pred.get('trace', {})
        for call in trace.get('inference', []):
            models[call.get('adapter') or call['model']] += 1
            for field in ('seconds','prompt','generated'):
                totals[field] += call.get(field, 0)
        if pred['patch']:
            grade = read(grades/path.name)
            if grade['prediction'] != sealed[key] or grade['id'] != key:
                raise ValueError(f'Unmatched grade for {key}')
            statuses[key] = outcome(grade['base'], pred, grade['receipt'])
        else:
            statuses[key] = 'prediction_error' if 'error' in pred else 'no_patch'
            failures[trace.get('status','unknown')] += 1
    stats = dict(outcomes=Counter(statuses.values()), abstentions=failures,
                 model_calls=models, inference=totals, median_case_s=median(latency),
                 p95_case_s=sorted(latency)[284])
    return stats, statuses


def compare(a, b):
    before, after = [read(root/'manifest.json') for root, _ in (a,b)]
    for field in ('ids','known','dataset','archives'):
        if before[field] != after[field]:
            raise ValueError(f'Changed {field}')
    old, first = summarize(*a)
    new, second = summarize(*b)
    transitions = Counter(first[k]+' -> '+second[k] for k in first)
    return dict(before=old, after=new, transitions=transitions)


if __name__ == '__main__':
    import argparse
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ('before','after'):
        cli.add_argument(name, type=Path)
        cli.add_argument(name+'_verifier')
    args = cli.parse_args()
    print(json.dumps(compare((args.before,args.before_verifier),(args.after,args.after_verifier)), indent=2))
