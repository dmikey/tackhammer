"""Offline reconstruction for short exact results. No access to Python globals or tools."""
import ast
import re
from functools import lru_cache
from plan_executor import bounded,execute

def source(text):
    lists=re.findall(r'\[[^\[\]\n]{1,236}\]',text)
    if lists:
        if len(lists)!=1:return None
        try:return bounded(ast.literal_eval(lists[0]))
        except (ValueError,SyntaxError):return None
    strings=re.findall(r"""(?<!\w)(["'`])([^\n]{1,220}?)\1(?!\w)""",text.translate(str.maketrans('“”‘’','""\'\'')))
    return strings[0][1] if strings else None

def compute(expr,prompt,original=None,previous=None):
    text=(original or '')+' '+prompt
    src=source(original or prompt)
    if not 0<len(expr)<=240:raise ValueError('plan length')
    tree=ast.parse(expr,mode='eval')
    numbers=set(re.findall(r'\d+',text))
    numbers.update(str(i) for i,w in enumerate('zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty'.split()) if re.search(r'\b'+w+r'\b',text.lower()))
    refs={n.id for n in ast.walk(tree) if isinstance(n,ast.Name)}
    if src is not None and not refs.intersection(('src','prev')):raise ValueError('unused source')
    for n in ast.walk(tree):
        if not isinstance(n,ast.Constant):continue
        if type(n.value)==int and n.value>2 and str(n.value) not in numbers:raise ValueError('invented quantity')
        if type(n.value)==str and len(n.value)>1 and n.value.lower() not in text.lower():raise ValueError('invented text')
    trace=[]
    result=execute(expr,previous,source=src,trace=trace)
    if not str(result).strip():raise ValueError('empty result')
    return result,trace

def messages(prompt,prior=None,plan=None):
    instruction='Write one Python expression. src is the original input. prev is the previous result. Rebuild from original inputs for corrections. No explanation.'
    rows=[]
    if prior:
        rows.append('Original: '+prior[0])
        if plan:
            expr,trace=plan
            rows.append('Plan: '+expr)
            rows.append('Steps: '+repr([v for _,v in trace[:-1]][-4:])[:240])
        rows.append('prev = '+repr(prior[1]))
    src=source(prior[0] if prior else prompt)
    if src is not None:rows.append('src = '+repr(src))
    rows.append('Request: '+prompt)
    return [dict(role='system',content=instruction),dict(role='user',content='\n'.join(rows))]

def exact_request(text):
    from plan_executor import eligible
    # Formatting intent alone never grants access to actions or side effects.
    if not 5<len(text)<=600 or text.lstrip().startswith('/'):return False
    if eligible(text):return True
    if re.search(r"(?i)\b(?:explain|why|describe|step.by.step|show (?:your|the) work|write code)\b",text):return False
    # Structured operands and a computational request can imply an exact answer.
    if re.search(r'(?i)\b(?:how (?:many|much)|calculate|compute)\b',text) and len(re.findall(r'\d+',text))>=2:return True
    if source(text) is not None and re.search(r'(?i)\b(?:reverse|sort|split|sum|join|slice|strip|uppercase|lowercase|count|rotate|swap|replace)\b',text):return True
    return (5<len(text)<=600 and not text.lstrip().startswith('/')
        and bool(re.search(r'(?i)\b(?:single (?:integer|number|value|line|string|word)|(?:no|without) (?:quotes|commentary|units|prose|working|extra text)|(?:the|a) (?:exact|final|resulting|updated) (?:list|string|integer|count|value|number)|by itself|on (?:its|a line of its) own|nothing but|no other text)\b',text)))

@lru_cache(maxsize=1)
def link_weights():
    from pathlib import Path
    import numpy as np
    with np.load(Path(__file__).with_name('reconstruction-link.npz'),allow_pickle=False) as w:
        return w['center'],w['weights'],float(w['threshold'])

def dependence(original,prompt):
    """Score the message against a candidate prior without retaining user data."""
    try:
        from vectors import encoder
        from pair_features import features
        model=encoder()
        if model is not None:
            center,weights,threshold=link_weights()
            history,query=model.encode([original,prompt])
            pair=features(original,prompt,history,query)
            return float((pair-center)@weights)-threshold
    except (ImportError,ValueError,KeyError,OSError):
        pass
    return None

def retrieve(history,prompt,encode=None):
    """One relevant pair from this thread. Never search across a reset or an action."""
    from conversation_state import RESET
    from plan_executor import read_previous
    if RESET.search(prompt):return
    rows=[]
    for turn in reversed((history or [])[-12:]):
        q=turn.get('user')
        a=turn.get('assistant')
        if (not isinstance(q,str) or not isinstance(a,str) or not a.strip() or RESET.search(q)
                or q.startswith('/') or turn.get('outcome')=='needs-work'
                or any(turn.get(k) for k in ('timer_setup','observation','source_paths','artifactID','pending_tool'))):
            break
        if re.fullmatch(r'(?i)(thanks|ok|thank you|got it|great)[.! ]*',q.strip()):continue
        if not exact_request(q) or len(a)>240:break
        try:v=read_previous(a)
        except (SyntaxError,ValueError,RecursionError):break
        rows.append((q,v))
    if not rows or prompt.strip()==rows[0][0].strip():return
    # A complete new list can stand alone unless the text connects it to prior work.
    if isinstance(source(prompt),list) and not re.search(
            r'(?i)\b(?:earlier|original|previous|instead|changed|corrected|same|again|last answer|those|that list|your result)\b',prompt):return
    if len(rows)==1 or not re.search(r'(?i)\b(?:earlier|original|first|previously)\b',prompt):
        margin=dependence(rows[0][0],prompt)
        if margin is not None:
            return rows[0] if margin>0 else None
        # Without a working encoder, restrict carryover to explicit references.
        if re.search(r'(?i)\b(?:previous|earlier|original|that result|last answer)\b',prompt):return rows[0]
        return
    if encode is None:
        from vectors import encoder
        model=encoder()
        if model is None:return
        encode=model.encode
    vec=encode([prompt]+[q for q,_ in rows])
    scores=vec[1:]@vec[0]
    order=scores.argsort()
    best=order[-1]
    if scores[best]>=.42 and scores[best]-scores[order[-2]]>=.09:return rows[best]

def checked_folder(folder,base):
    import json,hashlib
    spec=json.loads((folder/'manifest.json').read_text())
    if spec['base']!=base:raise ValueError('wrong checkpoint')
    for name in ('adapter_config.json','adapters.safetensors'):
        if hashlib.sha256((folder/name).read_bytes()).hexdigest()!=spec[name]:raise ValueError('wrong adapter')
    return folder

def infer(request,prompt,model,tok,bank,base,generate,emit,activity):
    import json,os
    from pathlib import Path
    # This expert revises computations. Keep standalone requests with the initial planner.
    if not request.get('history'):return
    prior=retrieve(request['history'],prompt)
    if prior is None:return
    if os.environ.get('TACKHAMMER_QUANTITIES')=='1':
        from quantity_slots import infer as resolve_quantities
        revised=resolve_quantities(request,prompt,model,tok,bank,base,generate,emit,activity,prior=prior)
        if revised:return revised
    from plan_executor import messages as initial_messages, missing_inputs
    root=Path(__file__).parent
    folder=checked_folder(root/'plans-v5',base)
    weights=json.loads((folder/'mix.json').read_text())
    tokens=0
    def activate(phase):
        ratio=weights[phase]
        if ratio==0:bank.select(folder)
        elif 0<ratio<=.5:
            old=checked_folder(root/'plans-v3',base)
            bank.compose([(folder,1-ratio),(old,ratio)])
        else:raise ValueError('invalid ratio')
    def predict(query):
        nonlocal tokens
        row=generate(model,tok,query,'stream',96,emit=emit)
        tokens+=len(row['ids'])
        if len(row['ids'])>=96:raise ValueError('truncated')
        return tok.decode(row['ids']).strip().strip('`'),row
    plan=None
    try:
        # Reconstruct with the same adapter and instructions as the initial turn.
        bank.select(checked_folder(root/'plans-v3',base))
        activity(request,'Rechecking the original calculation')
        try:
            old,_=predict(initial_messages(prior[0]))
            value,steps=compute(old,prior[0])
            if type(value)==type(prior[1]) and value==prior[1] and not missing_inputs(old,prior[0]):
                plan=(old,steps)
        except (ValueError,KeyError,TypeError,SyntaxError,ArithmeticError,IndexError,RecursionError):pass
        demo=None
        if os.environ.get('TACKHAMMER_WORKED_EXAMPLES')=='1':
            try:demo=worked_example(folder,prior[0],prompt)
            except (ValueError,TypeError,KeyError,IndexError,OSError,ImportError):pass
        activate('first' if demo else 'next')
        activity(request,'Applying the updated inputs')
        query=messages(prompt,prior,plan)
        if demo:query[1:1]=demo
        expr,row=predict(query)
        result,trace=compute(expr,prompt,*(prior or ()))
        if prior and plan and ast.dump(ast.parse(expr,mode="eval"))==ast.dump(ast.parse(plan[0],mode="eval")):return
        activity(request,'Ran '+str(len(trace))+' bounded calculation steps')
        return dict(answer=str(result),route='Qwen3.5 0.8B + reconstruction LoRA'+(' · replayed' if plan else ''),tokens=tokens,tps=row['tps'],peak=row['peak'])
    finally:
        bank.select(None)

@lru_cache(maxsize=1)
def examples(folder):
    import numpy as np
    with np.load(folder/'demos.npz',allow_pickle=False) as archive:
        return archive['first'].astype('f'),archive['second'].astype('f'),archive['examples']

def worked_example(folder,original,prompt):
    import json
    from vectors import encoder
    model=encoder()
    if model is None:return
    first,second,items=examples(folder)
    query=model.encode([prompt,original])
    scores=.8*(second@query[0])+.2*(first@query[1])
    best=int(scores.argmax())
    if not .45<=scores[best]<=1.001:return
    question,expression=json.loads(bytes(items[best]))
    if len(question)>1100 or len(expression)>240:return
    return [dict(role='user',content=question),dict(role='assistant',content=expression)]
