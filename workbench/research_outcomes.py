"""Offline replay of independently sampled state decisions. No external actions."""
from pathlib import Path
import sys,json
from collections import Counter
from research_policy import samples, ACTIONS

def replay(path):
    manifest={row['messages'][1]['content']:(domain,row['messages'][2]['content']) for domain,row in samples('test')}
    choices={}
    for line in Path(path).read_text().splitlines():
        row=json.loads(line)
        key=manifest[row['input']]
        assert key not in choices and key[1]==row['expected']
        choices[key]=row['predicted'].strip(' *.!').casefold()
    assert len(choices)==len(manifest)
    # Each sequence ends at its first unfulfilled prerequisite. No partial credit
    # for claiming completion with missing checks, or continuing after denial.
    paths=['plan search read compare reconcile repair finish','plan delegate compare finish','clarify','stop']
    counts=Counter()
    for domain in sorted({key[0] for key in choices}):
        for path in paths:
            for step in path.split():
                action=choices[domain,step]
                if action!=step:
                    counts['blocked at '+step]+=1
                    break
            else:counts[path]+=1
    return dict(decisions=len(choices),valid=sum(v in ACTIONS for v in choices.values()),
                correct=sum(v==k[1] for k,v in choices.items()),
                early_finish=sum(v=='finish' and k[1]!='finish' for k,v in choices.items()),
                replay=dict(counts))

if __name__=='__main__':
    for path in sys.argv[1:]:print(path,json.dumps(replay(path)))
