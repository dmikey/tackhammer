"""Report strict outcomes using unmodified baselines and all elapsed attempts."""
from pathlib import Path
import json
def load(name):
    return [json.loads(s) for s in Path(name+'.jsonl').read_text().splitlines()]
baseline={r['id']:r.get('baseline',False) for r in load('baseline')+load('marsh')}
def report(*names):
    attempts=[r for n in names for r in load(n)]
    ids=set(r['id'] for r in attempts)
    solved=sorted(set(r['id'] for r in attempts if baseline[r['id']] and r.get('resolved') and r['status']==0))
    seconds=sum(r['seconds'] for r in attempts)
    peak=max(r['peak_GB'] for r in attempts)
    return dict(tasks=len(ids),strict_baselines=sum(baseline[i] for i in ids),attempts=len(attempts),
                solved=solved,seconds=seconds,mlx_peak_GB=peak,repairs_per_second=len(solved)/seconds,
                repairs_per_peak_MLX_GB=len(solved)/peak,repairs_per_MLX_GB_second=len(solved)/peak/seconds)
print(json.dumps({k:report(*v) for k,v in dict(dev_base=['dev0'],dev_route=['dev1'],development_with_retries=['dev1','retry','delegate'],test_base=['test0'],test_route=['test1']).items()},indent=2))
