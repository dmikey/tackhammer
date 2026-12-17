"""Measure strategy selection on unseen teacher scenarios."""
from collections import Counter
from pathlib import Path
import argparse,json
from repair_teacher import examples
from feedback_repair import classify

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('runtime',type=Path)
    p.add_argument('adapter',type=Path)
    p.add_argument('--prior',type=Path)
    p.add_argument('--lessons',action='store_true')
    p.add_argument('--original-reports',action='store_true')
    p.add_argument('--calibrate',action='store_true')
    p.add_argument('--trace',action='store_true')
    p.add_argument('--types',action='store_true')
    p.add_argument('--absence',action='store_true')
    args=p.parse_args()
    if args.absence:
        from absence_teacher import examples
    elif args.types:
        from type_teacher import examples
    elif args.trace:
        from trace_teacher import examples
    elif args.calibrate:
        from repair_calibration import examples
    elif args.lessons:
        from repair_lessons import examples
    elif args.prior and not args.original_reports:
        from repair_teacher import concise_examples as examples
    import engine
    engine.HOME=args.runtime
    cases=examples('test')
    assert not {q for _,q in cases}&{q for s in ['train','dev'] for _,q in examples(s)}
    for name,adapter in [('prior',args.prior or args.runtime/'workbench/lora-role-implementation/adapter'),('trained',args.adapter)]:
        matrix=Counter((label,classify(q,adapter)) for label,q in cases)
        print(json.dumps(dict(name=name,total=len(cases),correct=sum(n for (a,b),n in matrix.items() if a==b),
            confusion={a+' -> '+b:v for (a,b),v in matrix.items()})),flush=True)
