"""Matched transfer, retention, and new family probes for continued LoRA training."""
import json
import sys
from pathlib import Path

import engine
from evaluate_blends import exercise, digest, generate, mx
from expand import EXTRA
from verify_python import run


def questions(d):
    yield from exercise(d)
    for _,goal,src,target in EXTRA[d]:
        for x in ['sparrow','blue_river']:
            args=dict(x=x,n=19,k=32)
            q=f'Repair one {d} line. Output only the corrected line.\nTask: {goal}\nSource: {src}'
            yield 'added',q.format(**args),target.format(**args)


def compare(old,new):
    base=digest(engine.HOME/'model-fast'/'model.safetensors')
    for root in (old,new):
        if (root/'base.sha256').read_text()!=base:
            raise ValueError('Unexpected base')
    model,tok=engine.resident(True)
    report=dict(base=base,domains={})
    with (new/'proposals.jsonl').open('x') as log:
        for d in EXTRA:
            domain=report['domains'][d]={}
            for name,root in [('prior',old),('expanded',new)]:
                folder=root/d/'adapter'
                engine.prompt_prefix.prefix.clear()
                engine.active_bank.select(None)
                mx.clear_cache()
                mx.reset_peak_memory()
                size=engine.active_bank.select(folder)
                hits=dict(variants=0,novel=0,added=0)
                for i,(split,q,target) in enumerate(questions(d)):
                    row=generate(model,tok,q,'stream',48)
                    answer=tok.decode(row['ids']).strip()
                    passed=answer==target and len(row['ids'])<48
                    hits[split]+=int(passed)
                    print(json.dumps(dict(domain=d,arm=name,index=i,split=split,answer=answer,
                        match=passed,generated=len(row['ids']))),file=log)
                log.flush()
                domain[name]=dict(hits=hits,active_bytes=size,peak=mx.get_peak_memory(),
                                 sha256=digest(folder/'adapters.safetensors'))
                print(d,name,hits,flush=True)
    engine.active_bank.select(None)
    report['digest']=digest(new/'proposals.jsonl')
    report['python']=run(new,arms=('prior','expanded'))
    print(json.dumps(report['python']))
    (new/'edits.json').write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':
    engine.HOME=Path(sys.argv[1])
    compare(Path(sys.argv[2]),Path(sys.argv[3]))
