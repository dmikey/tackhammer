"""Development-only controller for the mini-SWE policy. No grader is imported here."""
import ctypes
import re
import sys
import time

import chat_router
import engine
from run import mx
from swe_agent import LocalPolicy, MediumPolicy
from policies import plan, retry


def resources():
    pressure = ctypes.c_int()
    length = ctypes.c_size_t(ctypes.sizeof(pressure))
    if sys.platform != 'darwin' or ctypes.CDLL(None).sysctlbyname(
            b'kern.memorystatus_vm_pressure_level', ctypes.byref(pressure),
            ctypes.byref(length), None, 0):
        return 0, 0
    headroom = mx.device_info()['max_recommended_working_set_size'] - mx.get_active_memory() - mx.get_cache_memory()
    return headroom, pressure.value


def compress(content, goal, budget, required):
    """Keep line coordinates intact, with the signature, target and nearby evidence."""
    rows = content.splitlines()
    numbered = [(i,int(m[1])) for i,row in enumerate(rows) if (m:=re.match(r'^(\d+)\|',row))]
    if len(numbered)<=budget:
        return content
    terms = set(re.findall(r'\w{3,}',goal.lower()))
    def key(pair):
        i,n = pair
        text = rows[i].split('|',1)[1].strip()
        return (n in required, any(abs(n-k)<=1 for k in required),
                len(terms.intersection(re.findall(r'\w{3,}',text.lower()))),
                text.startswith(('def ','class ')), -i)
    selected = set(sorted(numbered,key=key,reverse=True)[:budget])
    omit = {i for i,n in numbered if (i,n) not in selected}
    return '\n'.join(row for i,row in enumerate(rows) if i not in omit)


class Adaptive(MediumPolicy):
    def __init__(self, log, **kwargs):
        super().__init__(**kwargs)
        self.log = log
        self.allow_retry_advisor = False
        self.started = time.monotonic()
        self.turns = 0
        self.last_action = None

    def __call__(self,messages):
        error = messages[-1]['content'] if len(messages)>2 else ''
        reason = 'failed test' if 'Issue example still fails' in error else 'retry'
        elapsed = time.monotonic()-self.started
        large = chat_router.use_large(chat_router.features(self.goal,True,[{'path':'target'}]))
        decision = plan((large and not self.localized) or self.turns>0,*resources(),self.turns<2)
        if decision.model=='defer' or not retry(self.turns,elapsed,reason,3-self.turns):
            self.log.append(dict(stop='pressure' if decision.model=='defer' else 'budget'))
            return 'STOP'
        self.turns += 1
        required = {x[0] for x in (self.predicate,self.masked,self.focused_line,self.retry_line) if x}
        prompt = compress(messages[1]['content'],self.goal,decision.lines,required)
        view = [messages[0],dict(messages[1],content=prompt),*messages[2:]]
        self.small = decision.model=='0.8B' or bool(self.focused_line or self.masked or self.predicate) and self.turns==1
        if not decision.delegate:
            self.focused_line = self.retry_line = None
        cache = engine.prompt_prefix.prefix
        before = cache.retain_bytes
        if before>decision.retain:
            cache.clear()
        cache.retain_bytes=decision.retain
        try:
            result = LocalPolicy.__call__(self,view)
        finally:
            cache.retain_bytes=before
        self.log.append(dict(requested=decision.model,selected=self.label,retained_budget=decision.retain,
                             compressed=len(messages[1]['content'])-len(prompt),delegate_allowed=decision.delegate))
        if result==self.last_action:
            return 'STOP'
        self.last_action=result
        return result
