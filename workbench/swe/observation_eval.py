"""Estimate a route-dependent abstention threshold on separate development cases."""
import sys,json
from pathlib import Path
from observation_gate import load, probability
from clean_context import compact
from clean_eval import suites_for_eval
import threshold_teacher,observation_pairs
from feedback_repair import classify


def dev(runtime,adapter,out):
    import engine
    engine.HOME=runtime
    pairs=list(dict.fromkeys((l,compact(q)) for f in suites_for_eval()+[threshold_teacher.examples,observation_pairs.examples] for l,q in f('dev')))
    assert not {q for _,q in pairs}&{compact(q) for f in suites_for_eval() for _,q in f('test')}
    with out.open('x') as stream:
        for label,text in pairs:
            print(json.dumps([label,text,classify(text,adapter)]),file=stream,flush=True)


if __name__=='__main__':
    dev(*map(Path,sys.argv[1:]))
