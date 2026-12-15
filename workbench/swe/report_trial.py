"""Post-run audit. Reference patch locations are only loaded after scoring."""
import json,sys,statistics
from supervision import hits
from cohort import cohort

def read(name):
    with open(name+'.jsonl') as f:return {row['id']:row for row in map(json.loads,f)}
def summary(name):
    traces=read(name+'-trace')
    checks=read(name+'-checks')
    tasks=cohort()
    assert traces.keys()==checks.keys()==tasks.keys()
    n=sum(c['passed'] for c in checks.values())
    peak=max(c['mlx_GB'] for c in traces.values())
    solving=max(c['wall_s'] for c in traces.values())
    checking=max(c['wall_s'] for c in checks.values())
    total=solving+checking
    rows=[]
    for key,ev in checks.items():
        tr=traces[key]
        loc=tr['locations'][0] if tr['locations'] else None
        labels=set(hits(tasks[key]['patch']))
        matched=bool(loc and any(p==loc[0] for p,i in labels))
        span=bool(loc and any(p==loc[0] and loc[1]<=i<=loc[2] for p,i in labels))
        receipt=ev['receipt']
        outcome=('baseline mismatch' if not ev['strict'] else 'passed' if ev['passed'] else
            'no patch' if not ev['patch'] else 'evaluation error' if 'error' in receipt else
            'regression' if receipt['regression'] else 'tests still fail')
        rows.append(dict(task=key,route=tr.get('engine','pilot'),action=tr.get('action'),file=matched,span=span,
                         outcome=outcome,tests=receipt.get('n'),regressions=receipt.get('regression'),
                         solve=round(tr['proposal_s']+tr.get('selection_s',0),3),check=round(ev['check_s'],3)))
    return dict(total=len(rows),reproduced=sum(c['strict'] for c in checks.values()),solved=n,
        files=sum(row['file'] for row in rows),spans=sum(row['span'] for row in rows),
        patches=sum(c['patch'] for c in checks.values()),inference_pipeline_s=round(solving,2),
        verification_s=round(checking,2),total_s=round(total,2),peak_MLX_GB=round(peak,4),
        solver_peak_rss_GB=round(max(c['rss_GB'] for c in traces.values()),4),
        repairs_per_second=round(n/total,6),repairs_per_peak_MLX_GB=round(n/peak,4),
        repairs_per_second_per_peak_MLX_GB=round(n/total/peak,6),cases=rows)
if __name__=='__main__':print(json.dumps({name:summary(name) for name in sys.argv[1:]},indent=2))
