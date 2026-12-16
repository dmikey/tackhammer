"""CPU-only audit of paired policy receipts. No candidate code is executed here."""
import hashlib
import importlib.util
import tempfile
import json
import math
from pathlib import Path
from statistics import median

if __package__:
    from .cases import CASES
    from .policies import MIB, context, plan, rank
else:
    from cases import CASES
    from policies import MIB, context, plan, rank

HERE = Path(__file__).resolve().parent


def require(condition, message):
    if not condition:
        raise ValueError(message)


def paired(rows, expected):
    """Require a complete pair per case, including invalid proposals in the denominator."""
    index = {}
    for row in rows:
        key = row['case'], row['adaptive']
        require(type(key[1]) is bool and key not in index, f'Duplicate or invalid arm {key}')
        require(row['reason'] in ('invalid', 'passed', 'failed test'), f'Incomplete trial {key}')
        checks = row['checks']
        require(all(c['result'] in ('passed','failed test') for c in checks), 'Unknown test status')
        passed = [i for i,c in enumerate(checks) if c['result']=='passed']
        require(passed == ([len(checks)-1] if checks and row['reason']=='passed' else [])
                and (row['reason']!='passed' or checks), f'Inconsistent checks {key}')
        require(0 < row['view_lines'] <= row['source_lines'], 'Invalid context length')
        require(math.isfinite(row['seconds']) and row['seconds'] > 0 and row['peak'] > 0, 'Bad timing or peak')
        require(row['calls'] and all(0 <= c['prefix_reused'] <= c['prompt'] and c['generated'] >= 0
                                    for c in row['calls']), 'Bad token counters')
        index[key] = row
    require(set(index) == {(name,arm) for name in expected for arm in (False,True)}, 'Missing or extra trials')
    outcomes = {}
    for arm,label in ((False,'base'),(True,'adaptive')):
        sample = [index[name,arm] for name in expected]
        calls = [c for row in sample for c in row['calls']]
        base_calls = [c for c in calls if not c.get('adapter')]
        checks = [c for row in sample for c in row['checks']]
        generated = sum(c['generated'] for c in calls)
        solved = sum(r['reason']=='passed' for r in sample)
        outcomes[label] = dict(
            tasks=len(sample), solved=solved, candidate_checks=len(checks),
            cases_with_multiple_checks=sum(len(r['checks'])>1 for r in sample),
            specialist_calls=len(calls)-len(base_calls),
            base_models=sorted({c['model'] for c in base_calls}),
            coordinator_calls=len(base_calls),
            coordinator_retries=sum(sum('adapter' not in c for c in r['calls'])>1 for r in sample),
            coordinator_passes=sum(c['origin']=='base' and c['result']=='passed' for c in checks),
            total_s=sum(r['seconds'] for r in sample),
            median_s=median(r['seconds'] for r in sample),
            peak_mlx_bytes=max(r['peak'] for r in sample),
            visible_lines=sum(r['view_lines'] for r in sample),
            generated=generated, generated_per_solve=generated/solved if solved else None,
            prompt=sum(c['prompt'] for c in calls),
            prefix_reused=sum(c['prefix_reused'] for c in calls),
            ttft_samples=sum('ttft_ms' in c for c in calls))
    wins = [name for name in expected if index[name,True]['reason']=='passed' and index[name,False]['reason']!='passed']
    losses = [name for name in expected if index[name,False]['reason']=='passed' and index[name,True]['reason']!='passed']
    # Exact paired sign test on discordant cases. Descriptive for this small synthetic set.
    n = len(wins)+len(losses)
    p = min(1., 2 * sum(math.comb(n,i) for i in range(min(len(wins),len(losses))+1)) / 2**n)
    return dict(outcomes, wins=wins, losses=losses, paired_sign_p=p)


def hardware(report):
    """Reconstruct selections and test transfer between head counts at each context length."""
    require(set(report)=={f'{h}x{n}' for h in (16,32) for n in (127,511,2047)}, 'Shape set changed')
    transfer = {}
    for shape, entry in report.items():
        heads,tokens = map(int,shape.split('x'))
        rows = entry['rows']
        require(set(rows) == {'8/split8','8/split16','8/split32','8/split64','16/mlx','8/mlx','4/mlx'},
                'Missing kernel')
        for name,row in rows.items():
            bits = int(name.split('/')[0])
            size = tokens*16*128*(bits/8 + (4/64 if bits<16 else 0))
            require(row['bytes']==size, 'Unexpected KV size')
            require(math.isfinite(row['median_us']) and row['median_us']>0 and
                    math.isfinite(row['max_error']) and row['max_error']>=0, 'Bad timing or error')
            if 'split' in name:
                require(0<=row['kernel_error']<.002, 'Split kernel outside tolerance')
        for mode,baseline in [('normal','16/mlx'),('compact','8/mlx')]:
            options = [k for k,row in rows.items() if row['bytes']<=rows[baseline]['bytes']
                       and row['max_error']<=.02]
            require(entry[mode]==min(options,key=lambda k:rows[k]['median_us']), 'Inconsistent selection')
        # Select without using any timings for the target shape. This is a diagnostic,
        # not independent device validation. Both shapes were timed in the same run.
        other = report[f'{48-heads}x{tokens}']['compact']
        require(rows[other]['bytes'] <= rows['8/mlx']['bytes'] and rows[other]['max_error']<=.02,
                'Transferred kernel invalid')
        transfer[shape] = dict(kernel=other, ratio_to_fp16=rows[other]['median_us']/rows['16/mlx']['median_us'],
                               ratio_to_best_compact=rows[other]['median_us']/rows[entry['compact']]['median_us'])
    return dict(transfer=transfer, faster_than_fp16=sum(v['ratio_to_fp16']<1 for v in transfer.values()),
                within_error_budget={bits:sum(x['rows'][bits+'/mlx']['max_error']<=.02 for x in report.values())
                                     for bits in ('4','8')},
                kv8_saving=1-report['16x127']['rows']['8/mlx']['bytes']/report['16x127']['rows']['16/mlx']['bytes'])


# Each tuple supplies a human-labelled correct correction and a plausible, syntactically valid
# alternative. Synthetic only. Measure both orderings to expose first-provider tie bias.
CHALLENGES = [
    ('Return the sum of x', 'max(x)', 'sum(x)', 'min(x)'),
    ('Keep duplicates when sorting x', 'list(x)', 'sorted(x)', 'set(x)'),
    ('Return the lowest x', 'max(x)', 'min(x)', 'sum(x)'),
    ('Require all x', 'any(x)', 'all(x)', 'len(x)'),
    ('Return x decreased by y', 'x + y', 'x - y', 'y - x'),
    ('Return x divided by y', 'x * y', 'x / y', 'y / x'),
    ('Accept values above y and y itself', 'x > y', 'x >= y', 'x <= y'),
    ('Use y when x is None', 'x or y', 'y if x is None else x', 'x if x is None else y'),
    ('Choose final element', 'x[0]', 'x[-1]', 'x[1]'),
    ('Discard only the first item', 'x[:-1]', 'x[1:]', 'x[2:]'),
    ('Return a new list', 'x', 'list(x)', 'set(x)'),
    ('Choose larger number', 'min(x,y)', 'max(x,y)', 'min(y,x)'),
]


def ranking():
    wins = losses = ties = 0
    for goal,original,correct,incorrect in CHALLENGES:
        source = f'def sample(x,y):\n    return {original}\n'
        pair = [('good','return '+correct), ('bad','return '+incorrect)]
        orders = [rank(source,2,goal,items) for items in (pair,pair[::-1])]
        require(all(len(ordered)==2 for ordered in orders), 'Candidate excluded')
        top = [ordered[0][0] for ordered in orders]
        if top==['good']*2:
            wins += 1
        elif top==['bad']*2:
            losses += 1
        else:
            ties += 1
    return dict(pairs=len(CHALLENGES),correct_first=wins,wrong_first=losses,order_sensitive=ties)


def resources():
    counts = dict(defer=0,small=0,large=0)
    for pressure in (0,1,2,4):
        for mib in (0,1099,1100,1512,3583,3584,3712,4096,8192):
            for vote in (True,False):
                for repeated in (True,False):
                    decision = plan(vote,mib*MIB,pressure,repeated)
                    counts[{'defer':'defer','0.8B':'small','4B':'large'}[decision.model]] += 1
                    if pressure in (0,4) or mib<1100:
                        require(decision.model=='defer' and not decision.lines, 'Unsafe dispatch')
                    if pressure!=1 or not repeated:
                        require(not decision.retain, 'Unsafe retention')
                    if pressure!=1:
                        require(not decision.delegate, 'Unsafe delegation')
                    if decision.model=='4B':
                        require(vote and pressure==1 and mib>=3584, 'Unsafe large model')
                    require(0 <= decision.retain <= min(64,mib)*MIB, 'Cache budget exceeded')
    return counts


def localization():
    """Hold back line labels. Compare evidence views when shuffled among distractors."""
    swe = HERE.parents[1]/'workbench'/'swe'
    spec = importlib.util.spec_from_file_location('locate', swe/'locate.py')
    locate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(locate)
    tree = json.loads((swe/'router.json').read_text())
    # Unchanged goal text and functions. Rotate their order to detect file-position bias.
    blocks = [body.splitlines()+[''] for _,_,body,_,_ in CASES]
    distractors = [[f'def unrelated_{j}(items):','    return len(items)',''] for j in range(10)]
    outcomes = dict(trials=0, selected_target_block=0, no_candidate=0)
    views = {str(k):dict(anchor_context=0, first_lines=0, centered_window=0) for k in (9,22)}
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        for offset in range(len(blocks)):
            order = list(range(len(blocks)))
            order = order[offset:]+order[:offset]
            lines = []
            targets = {}
            for i,j in enumerate(order):
                lines.extend(distractors[i])
                targets[j] = len(lines)+CASES[j][3]
                lines.extend(blocks[j])
            for block in distractors[len(order):]:
                lines.extend(block)
            (root/'subject.py').write_text('\n'.join(lines)+'\n')
            for index,(_,goal,_,_,_) in enumerate(CASES):
                outcomes['trials'] += 1
                candidates = locate.candidates(root,goal)
                spans = [(lo,hi,locate.score(tree,f)) for (_,lo,hi),f in candidates.items()]
                if spans:
                    # Break tied ranker votes by symbol and lexical support, then source order.
                    (_,anchor,end),_ = max(candidates.items(),key=lambda pair:(
                        locate.score(tree,pair[1]),pair[1]['symbol'],pair[1]['overlap'],-pair[0][1]))
                    outcomes['selected_target_block'] += anchor<=targets[index]<=end
                else:
                    outcomes['no_candidate'] += 1
                    anchor = 1
                for key,counters in views.items():
                    budget = int(key)
                    view = context(lines,anchor,budget,goal,spans)
                    selected = {int(line.split('|',1)[0]) for line in view.splitlines()}
                    require(anchor in selected and len(selected)==budget,'Bad context window')
                    target = targets[index]
                    start = min(max(1,anchor-budget//2),len(lines)-budget+1)
                    counters['first_lines'] += target<=budget
                    counters['centered_window'] += start<=target<start+budget
                    counters['anchor_context'] += target in selected
    return dict(outcomes, views=views,
                ranker_sha256=hashlib.sha256((swe/'router.json').read_bytes()).hexdigest(),
                locator_sha256=hashlib.sha256((swe/'locate.py').read_bytes()).hexdigest())


def audit():
    paths = ['hardware.json','replay.jsonl','policies.py','cases.py','hardware.py','replay.py']
    raw = {name:(HERE/name).read_bytes() for name in paths}
    return dict(input_sha256={k:hashlib.sha256(v).hexdigest() for k,v in raw.items()},
                replay=paired([json.loads(line) for line in raw['replay.jsonl'].splitlines()], [c[0] for c in CASES]),
                hardware=hardware(json.loads(raw['hardware.json'])),
                synthetic_ranking=ranking(),simulated_resource_decisions=resources(),
                synthetic_localization=localization())


if __name__ == '__main__':
    print(json.dumps(audit(),indent=2,allow_nan=False))
