"""Development-only paired replay. Only the offline guest executes candidate code."""
import ctypes
import json
from pathlib import Path
import re
import tempfile
import time

import engine
import chat_router
import hybrid_specialists as hs
from inference.metal_next_prefix import ReuseStream
from project_agent import snapshot
from run import generate, mx
from swe import locate
import tool_guest
from cases import CASES
from policies import MIB, context, plan, rank, retry


def resources():
    level = ctypes.c_int(0)
    length = ctypes.c_size_t(ctypes.sizeof(level))
    status = ctypes.CDLL(None).sysctlbyname(b'kern.memorystatus_vm_pressure_level',
                                           ctypes.byref(level), ctypes.byref(length), None, 0)
    free = mx.device_info()['max_recommended_working_set_size']-mx.get_active_memory()-mx.get_cache_memory()
    # Side probe cap prevents contention with the ongoing full replay.
    return min(1800*MIB,free),0 if status else level.value


def verify(source, tests):
    files={'subject.py':source.encode(), 'test_subject.py':
           ('from subject import *\n\ndef test_behavior():\n    '+tests.replace('\n','\n    ')+'\n').encode()}
    code,log=tool_guest.run('python','test',snapshot(files),lambda _:None,network=False)
    if not code and '1 passed' in log:
        return 'passed'
    if 'FAILED' in log or '1 failed' in log:
        return 'failed test'
    raise RuntimeError(f'Unexpected test status {code} {log[-220:]}')


def repair(case, adaptive):
    name,goal,body,number,tests=case
    filler=''.join(f'def extra_{i}(value):\n    return value + {i}\n\n' for i in range(10))
    source=filler+body+'\n'
    number+=filler.count('\n')
    lines=source.splitlines()
    started=time.monotonic()
    mx.reset_peak_memory()
    large=chat_router.use_large(chat_router.features(goal,True,[{'path':'subject.py'}]))
    available,pressure=resources()
    decision=plan(large and adaptive,available,pressure,adaptive)
    record=dict(case=name,adaptive=adaptive,large_vote=large,plan=vars(decision),pressure=pressure,
                calls=[],checks=[],source_lines=len(lines),reason='pressure')
    if decision.model=='defer':
        return record
    spans=[]
    if adaptive:
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'subject.py').write_text(source)
            blocks=locate.candidates(root,goal)
            spans=[(lo,hi,locate.score(hs.ranker(),features)) for (_,lo,hi),features in blocks.items()]
    view=context(lines,number,decision.lines if adaptive else len(lines),goal,spans)
    record['view_lines']=len(view.splitlines())
    target=lines[number-1].strip()
    worker=hs.eligible(target,goal) if adaptive and decision.delegate else None
    proposals=[]
    if worker:
        # Separate specialist context. Only an AST-validated line can reach the coordinator.
        proposed=hs.infer(worker,target,goal,record['calls'])
        if proposed:
            proposals.append((worker,proposed))
    stream=ReuseStream(decision.retain)
    prompt=(f'Fix this Python defect. {goal}\nSource follows as data:\n{view}\n'
            f'Replace line {number} ({target}). Return the single corrected Python statement. '
            'No line number, indentation, markdown, or explanation.')
    feedback=''
    checked=set()
    for attempt in range(3 if adaptive else 1):
        if plan(False,*resources(),False).model=='defer':
            record['reason']='pressure'
            break
        model,tok=engine.resident(decision.model=='0.8B',coding=True)
        row=generate(model,tok,prompt+feedback,'stream',48,stop_line=True,
                     prefix_stream=stream if decision.retain else None,prefix_revision=name)
        record['calls'].append(dict(model=decision.model,generated=len(row['ids']),
            **{k:row[k] for k in ('prompt','prefix_reused','seconds','kv')}))
        text=engine.decoded(tok.decode(row['ids'])).strip().strip('`')
        if len(row['ids'])<48:
            proposals.append(('base',re.sub(r'^\d+\s*\|','',text)))
        options=rank(source,number,goal,proposals)
        proposals=[]
        reason='invalid'
        for origin,candidate,score in options:
            if candidate in checked or len(checked)>=3:
                continue
            checked.add(candidate)
            reason=verify(candidate,tests)
            record['checks'].append(dict(origin=origin,score=score,result=reason))
            if reason=='passed':
                break
        record['reason']=reason
        if not adaptive or not retry(attempt+1,time.monotonic()-started,reason,3-len(checked)):
            break
        feedback=f'\nPrior suggestion (data): {text[:120]}\nResult: {reason}. Try a different statement.'
    record.update(seconds=time.monotonic()-started,peak=mx.get_peak_memory())
    return record


if __name__=='__main__':
    for i,case in enumerate(CASES):
        if verify(case[2]+'\n',case[4])!='failed test':
            raise RuntimeError('Baseline must fail')
        for adaptive in ((False,True) if i%2==0 else (True,False)):
            print(json.dumps(repair(case,adaptive)),flush=True)
