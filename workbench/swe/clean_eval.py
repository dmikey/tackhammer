"""Compare full and compact inputs with identical suite membership."""
import sys,json
from pathlib import Path
import engine
import repair_teacher, repair_lessons, trace_teacher, type_teacher, absence_teacher, repair_calibration, clean_teacher
from feedback_repair import classify
from clean_context import compact

def suites_for_eval():
    suites=[absence_teacher.examples,type_teacher.examples,trace_teacher.examples,repair_lessons.examples,
            repair_teacher.examples,repair_teacher.concise_examples,repair_calibration.examples,clean_teacher.examples]
    return suites

def evaluation_rows():
    return [r for f in suites_for_eval() for r in f('test')]

def evaluate(adapter, clean):
    suites=suites_for_eval()
    train={compact(q) for f in suites for split in ('train','dev') for _,q in f(split)}
    for f in suites:
        cases=f('test')
        assert not {compact(q) for _,q in cases}&train
        predictions=[(label,classify(compact(q) if clean else q,adapter)) for label,q in cases]
        print(json.dumps(dict(suite=f.__module__+'.'+f.__name__,correct=sum(a==b for a,b in predictions),
                              total=len(cases),predictions=predictions)),flush=True)

if __name__=='__main__':
    engine.HOME=Path(sys.argv[1])
    evaluate(Path(sys.argv[2]),sys.argv[3]=='compact')
