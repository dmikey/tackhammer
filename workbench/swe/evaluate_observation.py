"""Replay identical model decisions without exposing benchmark labels to the gate."""
import json,sys
from pathlib import Path
from observation_gate import load,decide
from clean_context import compact
from clean_eval import suites_for_eval


def replay(path,model):
    suites=[json.loads(line) for line in path.read_text().splitlines()]
    result=[]
    for suite,teacher in zip(suites,suites_for_eval(),strict=True):
        hits=0
        for (expected,label),(gold,report) in zip(suite['predictions'],teacher('test'),strict=True):
            assert expected==gold
            hits+=decide(label,compact(report),model)==gold
        result.append(hits)
    print(path.name,result,sum(result[:-1]),result[-2],result[-1])


if __name__=='__main__':
    from observation_gate import calibrate
    model=load(Path(sys.argv[1]))
    threshold=calibrate(map(json.loads,Path(sys.argv[1]).with_name('dev.jsonl').read_text().splitlines()),model)
    for path in sys.argv[2:]:
        replay(Path(path),dict(model,guard_threshold=threshold))
