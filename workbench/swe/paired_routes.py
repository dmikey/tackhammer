"""Replay a preselected strategy using cached, matched Qwen calls."""
import json
from pathlib import Path
from clean_context import select_adapter
import repair_teacher,repair_lessons,trace_teacher,type_teacher,absence_teacher,repair_calibration,clean_teacher

def replay(folder):
    suites=[absence_teacher.examples,type_teacher.examples,trace_teacher.examples,repair_lessons.examples,
            repair_teacher.examples,repair_teacher.concise_examples,repair_calibration.examples,clean_teacher.examples]
    def load(key):
        return [json.loads(line) for line in (folder/(key+'.log')).read_text().splitlines()]
    baseline,specialist=load('reference'),load('causes')
    assert len(baseline)==len(specialist)==len(suites)
    for f,a,b in zip(suites,baseline,specialist):
        cases=f('test')
        assert a['suite']==b['suite']==f.__module__+'.'+f.__name__
        assert len(cases)==len(a['predictions'])==len(b['predictions'])
        stats=dict(total=len(cases),suite=a['suite'],reference=0,routed=0,dispatch=0,gains=0,losses=0)
        for i,(expected,q) in enumerate(cases):
            chosen=select_adapter(q[:500],a,b)
            assert a['predictions'][i][0]==b['predictions'][i][0]==expected
            ok=a['predictions'][i][1]==expected
            new=chosen['predictions'][i][1]==expected
            stats['dispatch']+=chosen is b
            stats['reference']+=ok
            stats['routed']+=new
            stats['gains']+=new and not ok
            stats['losses']+=ok and not new
        yield stats

if __name__=='__main__':
    import sys
    print(json.dumps(list(replay(Path(sys.argv[1]))),indent=2))
