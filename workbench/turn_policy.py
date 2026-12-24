"""Local suggestions only. No permission state, tool dispatch or persistent user data."""
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import json

@lru_cache(maxsize=1)
def weights():
    import numpy as np
    doc=json.loads(Path(__file__).with_name('turn-policy.json').read_text())
    w=np.asarray(doc['weights'],dtype=np.float32)
    if doc['schema']!=1 or doc['labels']!='ITR' or w.shape!=(3,257) or not np.isfinite(w).all():
        raise ValueError('Incompatible intent policy')
    return w

def score(text):
    try:
        from vectors import encoder
        model=encoder()
        if not model:return None
        w=weights()
        values=w[:,:256]@model.encode([text[:600]])[0]+w[:,256]
        return tuple(float(n) for n in values)
    except (ImportError,OSError,KeyError,TypeError,ValueError):
        return None

def select(values,explicit,consult):
    """Fuse strong embedding signals with explicit roles. Ask the LoRA only on ambiguity."""
    if explicit=='ITR' or values is None:
        return explicit or consult()
    if max(values)<.4:
        return ''
    strong=''.join(k for k,x in zip('ITR',values) if x>=.75)
    if strong:
        # Respect a specific role request when there is no second task signal.
        if len(explicit)==1 and explicit in strong and len(strong)>1 and max(values)-min(x for x in values if x>=.75)>.4:
            return explicit
        extra=''.join(k for k,x in zip('ITR',values) if .5<=x<.75)
        if not extra:return strong
        support=explicit if set(extra)<=set(explicit) else consult()
        return ''.join(k for k in 'ITR' if k in strong or (k in extra and k in support))
    suggested=consult()
    return ''.join(k for k,x in zip('ITR',values) if (x>=.5 or (x>=.4 and k in explicit)) and k in suggested)

@dataclass(frozen=True)
class Budget:
    lean:bool
    defer:bool
    context:int
    memories:int

@lru_cache(maxsize=1)
def compact_host():
    """Keep room for the desktop and browser on 8 GiB Macs in Automatic mode."""
    import ctypes, sys
    if sys.platform != 'darwin':
        return False
    size = ctypes.c_uint64()
    length = ctypes.c_size_t(ctypes.sizeof(size))
    status = ctypes.CDLL(None).sysctlbyname(b'hw.memsize', ctypes.byref(size),
                                            ctypes.byref(length), None, 0)
    return status == 0 and 0 < size.value <= 8 * 1024**3


def budget(request, *, resident_bytes=0):
    from recording_policy import budget as capacity, foreground_chat
    interactive=foreground_chat(request)
    preferred=request.get('mode')=='4B local' or request.get('_prefer_quality')
    heavy=bool(interactive and preferred and not request.get('_auto_upgrade'))
    resources=capacity(True,True,resident_bytes=resident_bytes,heavy=heavy,foreground=interactive)
    # Keep the compact-host default for background work. An interactive
    # turn is governed by the actual pressure sample, including on 8 GiB.
    lean=bool(request.get('conserve_energy')) or resources.model!='4B' or (
        not interactive and request.get('mode')=='Automatic' and compact_host())
    return Budget(lean,resources.model=='defer',2 if lean else 4,1 if lean else 3)


def foreground_budget(request, resident_bytes, slot, report, *, prefer_large):
    """Another worker's resident weights must not decide this turn's tier."""
    eligible=(request.get('_interactive') and not request.get('scheduled_delivery')
              and not request.get('conserve_energy')
              and request.get('operation',request.get('_chat_operation')) in ('chat','side')
              and request.get('mode') in ('Automatic','4B local'))
    admission=dict(request,_prefer_quality=True) if eligible and prefer_large else request
    initial=budget(admission,resident_bytes=resident_bytes)
    if not (eligible and slot is not None and slot.active is None):return initial
    if request.get('mode')!='4B local' and not (initial.lean and slot.occupied()):return initial
    # Even a positive reading can become stale while queued behind coding.
    contended=False
    def waiting():
        nonlocal contended
        contended=True
        report('Sharing compute · waiting for a safe handoff')
    slot.acquire(waiting,foreground=True)
    if contended:report('Rechecking memory for this reply')
    current=budget(admission,resident_bytes=resident_bytes)
    if current.defer or (current.lean and request.get('mode')=='4B local' and not request.get('_auto_upgrade')):
        slot.release()
    return current


def small_generation(request):
    if request.get('mode') != 'Automatic':
        return request.get('mode') in ('0.6B local','0.6B adapter')
    decision = budget(request)
    if decision.defer:
        raise ValueError('Memory pressure is too high to start generation safely.')
    return decision.lean


def quantitative_question(prompt, recent=None):
    """Require both a calculation request and operands, including recent state."""
    import re
    if not re.search(r'(?i)\b(?:how (?:many|much)|calculate|compute|sum of|what (?:is|are|was) (?:the |my )?(?:new |remaining )?(?:total|balance|count|difference|ratio|average))\b',prompt):
        return False
    values = re.compile(r'(?i)\b(?:\d+(?:\.\d+)?|one|two|three|four|five|six|seven|eight|nine|ten|half|double|twice)\b')
    count = len(values.findall(prompt))
    if count >= 2:
        return True
    prior = (recent or {}).get('assistant','')
    return bool(count and isinstance(prior,str) and values.search(prior))


def concise_answer(request, answer, *, engineering=False, numeric=False):
    """Honor narrow output contracts only when the final result is unambiguous."""
    import re
    if re.search(r'(?i)\b(?:just (?:the |a )?(?:number|result|answer)|number only|only the number)\b',request):
        value=re.fullmatch(r'\s*[-+*/() .\d×÷−]+\s*=\s*(-?\d+(?:\.\d+)?)\s*',answer)
        if value:
            return value[1]
    if engineering and re.search(r'(?i)\b(?:one|single|1)[ -]line\b',request):
        if re.search(r'(?i)\b(?:explain|why|explanation|compare|alternatives|risks?)\b',request):
            return answer
        blocks=re.findall(r'(?m)^```[\w+.-]*\n([^\n]+)\n```[ \t]*$',answer)
        if len(blocks)>1 and len(set(blocks))==1 and answer.rstrip().endswith('```') and answer.count('```')==2*len(blocks):
            return answer[answer.rfind('\n```',0,answer.rstrip().rfind('```'))+1:].strip()
    return answer


def conflicted(answer):
    """Exclude code and quoted material before checking explicit self-retractions."""
    import re
    prose=re.sub(r'```.*?```|`[^`]*`|^>.*$', '', answer, flags=re.M|re.S)
    return bool(re.search(r"(?im)(?:^|[.!?]\s+)(?:correction:|actually,? (?:that|this|i) (?:is|was) (?:wrong|incorrect)|wait,? (?:that|this)(?:'s| is) (?:wrong|incorrect))",prose))


def quality_chat(request):
    """Foreground Auto prose prefers patience over a smaller generator."""
    return bool(request.get('mode')=='Automatic' and request.get('_interactive')
                and request.get('operation',request.get('_chat_operation')) in ('chat','side')
                and not any(request.get(k) for k in ('scheduled_delivery','conserve_energy',
                                                      '_media_context','_suggestion','_starter_fallback')))
