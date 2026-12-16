"""Compare the same one-line contract on bare and specialized Qwen3.5.
Run from workbench/swe with the local workbench and runtime on PYTHONPATH.
"""
import json
import time
from focus_adapter import fresh, syntax
import engine
import hybrid_specialists as hs
from run import generate, mx


def replay(mode):
    for tag,prompt,target in fresh():
        goal,line=prompt[len(hs.HEADER):].split('\nSource: ')
        name=hs.domain(line)
        assert name
        mx.reset_peak_memory()
        started=time.monotonic()
        model,tok=engine.resident(True,coding=True,adapter=None if mode=='bare' else 'q35-'+name)
        assert model.model_type=='qwen3_5'
        stream=None
        if mode=='cache':
            stream=hs.stream_for(engine.active_bank,tok,name,hs.memory_budget(mx))
        row=generate(model,tok,prompt,'stream',32,stop_line=True,
                     prefix_stream=stream,prefix_revision=('q35',name))
        mx.synchronize()
        seconds=time.monotonic()-started
        answer=tok.decode(row['ids']).strip()
        try:
            exact=len(row['ids'])<32 and syntax(answer)==syntax(target)
        except (ValueError,SyntaxError):
            exact=False
        accepted=bool(hs.eligible(line,goal) and len(row['ids'])<32 and hs.valid(line,answer))
        print(json.dumps(dict(mode=mode,tag=tag,domain=name,goal=goal,line=line,target=target,
            answer=answer,exact=exact,accepted=accepted,seconds=seconds,tokens=row['ids'],
            peak=mx.get_peak_memory(),active=mx.get_active_memory(),
            ttft=row['ttft_ms'],reuse=row['prefix_reused'])),flush=True)


if __name__=='__main__':
    engine.resident(True,coding=True)
    for mode in ('bare','adapter','cache'):
        replay(mode)
    engine.release_model()
