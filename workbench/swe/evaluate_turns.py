"""Score intent labels separately from action permissions and native turn checks."""
import json
from collections import Counter
from time import perf_counter
from turn_teacher import examples
from turn_planner import bank, fields, predict

def evaluate(cases):
    training = {tuple(fields(h,t)[:3]) for h,t,_ in examples('train')}
    assert not any(tuple(fields(h,t)[:3]) in training for h,t,_ in cases)
    inputs = {}
    for h,t,label in cases:
        inputs.setdefault(t, Counter())[label] += 1
    cold = perf_counter()
    assert bank() is not None, 'Run with the app embedding assets'
    ready = perf_counter()
    confusion = Counter()
    distinct = set()
    for h,t,label in cases:
        choice,_ = predict(h,t)
        confusion[label, choice] += 1
        distinct.add(tuple(fields(h,t)[:3]))
    done = perf_counter()
    return dict(cases=len(cases), unique_recent_contexts=len(distinct),
                current_text_only_ceiling=sum(max(v.values()) for v in inputs.values()),
                correct=sum(n for (label,c),n in confusion.items() if c==label),
                confusion={f'{a} as {b}':n for (a,b),n in sorted(confusion.items())},
                bank_init_ms=round(1000*(ready-cold),2),
                mean_query_ms=round(1000*(done-ready)/len(cases),3))

if __name__=='__main__':
    from turn_audit import examples as audit
    print(json.dumps({'original': evaluate(examples('test')), 'additional': evaluate(audit())}, indent=2))
