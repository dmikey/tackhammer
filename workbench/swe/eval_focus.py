"""Paired offline inference. Export numeric dev observations only for composition selection."""
import argparse
import csv
import json
import re
from pathlib import Path
from time import monotonic

def features(q):
    return [len(q.split()),q.count('.'),len(re.findall(r'\b\w+Error\b',q)),q.count('_'),
            sum(ch.isdigit() for ch in q),q.count('/'),q.count('(')]

def main():
    from astra_teacher import examples
    import engine
    from run import generate
    cli=argparse.ArgumentParser()
    cli.add_argument('runtime',type=Path)
    cli.add_argument('output',type=Path)
    cli.add_argument('split',choices=('dev','test','hard'))
    cli.add_argument('--choice',type=int,choices=range(1,5))
    cli.add_argument('--prior',type=Path)
    args=cli.parse_args()
    engine.HOME=args.runtime
    def adapter(kind):return args.runtime/'workbench'/('lora-'+kind)/'adapter'
    orig=adapter('role-implementation')
    new=args.output/'adapter'
    choices=[[(orig,1.)],[(new,1.)],[(new,.75),(orig,.25)],
             [(new,1.),(adapter('role-review'),.15)],[(new,1.),(adapter('repair'),.15)]]
    if args.split=='hard':
        from astra_teacher import hard_examples
        if not args.prior:cli.error('Provide the previous adapter for paired testing')
        pairs=hard_examples('test')
        choices=[[(orig,1.)],[(args.prior,1.)],[(new,1.)]]
    else:
        pairs=list(examples(args.split))
    if args.split=='test' and args.choice is None:cli.error('Lock the selected composition before testing')
    model,tok=engine.resident(True)
    with (args.output/(args.split+'.csv')).open('x') as fp:
        writer=csv.writer(fp)
        writer.writerow('sample,words,dots,errors,underscores,digits,slashes,calls,arm,correct,ms'.split(','))
        for arm,parts in enumerate(choices):
            if args.split=='test' and arm not in {0,1,args.choice}:continue
            size=engine.active_bank.compose(parts)
            correct=0
            for i,(label,q) in enumerate(pairs):
                start=monotonic()
                ids=generate(model,tok,'Evidence focus: '+q[:500],'stream',7,stop_line=True)['ids']
                answer=engine.decoded(tok.decode(ids)).strip() if len(ids)<7 else ''
                ok=int(answer==label)
                correct+=ok
                writer.writerow([i,*features(q),arm,ok,round(1000*(monotonic()-start),2)])
            fp.flush()
            print(json.dumps(dict(arm=arm,correct=correct,total=len(pairs),bytes=size)),flush=True)

if __name__=='__main__':main()
