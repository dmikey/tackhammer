"""Compare sealed local Lite runs without giving the solver grade data."""
from collections import Counter
import json
from pathlib import Path
from statistics import median

from lite300 import load_prediction, outcome, read, recheck_directory, sha


def summarize(root, verifier, partial=False):
    run = sha(root/'manifest.json')
    manifest = read(root/'manifest.json')
    sealed = read(root/'sealed.json')
    grades = root/'grades' if verifier=='grades' else recheck_directory(root, verifier)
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
        # Check the baseline even for abstentions. An absent grade is never a result.
        if not pred.get('patch'):
            failures[trace.get('status','unknown')] += 1
        if (grades/path.name).is_file():
            grade = read(grades/path.name)
            if grade['prediction'] != sealed[key] or grade['id'] != key:
                raise ValueError(f'Unmatched grade for {key}')
            statuses[key] = outcome(grade['base'], pred, grade['receipt'])
        elif partial:
            statuses[key] = 'pending'
        else:
            raise FileNotFoundError(grades/path.name)
    stats = dict(outcomes=Counter(statuses.values()), abstentions=failures,
                 model_calls=models, inference=totals, median_case_s=median(latency),
                 p95_case_s=sorted(latency)[284])
    return stats, statuses


def compare(a, b, partial=False):
    before, after = [read(root/'manifest.json') for root, _ in (a,b)]
    for field in ('ids','known','dataset','archives'):
        if before[field] != after[field]:
            raise ValueError(f'Changed {field}')
    old, first = summarize(*a)
    new, second = summarize(*b, partial=partial)
    transitions = Counter(first[k]+' -> '+second[k] for k in first)
    return dict(before=old, after=new, transitions=transitions)


if __name__ == '__main__':
    import argparse
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ('before','after'):
        cli.add_argument(name, type=Path)
        cli.add_argument(name+'_verifier')
    cli.add_argument('--partial', action='store_true', help='Report pending grades in the second run separately')
    args = cli.parse_args()
    print(json.dumps(compare((args.before,args.before_verifier),(args.after,args.after_verifier), partial=args.partial), indent=2))
