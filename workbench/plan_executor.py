"""Bounded expression plans for short, offline exact-answer requests."""
import ast
import re
from literal_check import calculate

def bounded(value):
    if type(value) is int and value.bit_length()<=128:return value
    if type(value) is str and len(value)<=240:return value
    if type(value) in (list,tuple) and len(value)<=64 and all(type(x) in (int,str) for x in value) and len(str(value))<=240:
        for item in value:bounded(item)
        return value
    raise ValueError('Unsupported result or size')

def execute(expr,previous=None,*,source=None,trace=None):
    if not isinstance(expr,str) or len(expr)>240:raise ValueError('Plan length')
    tree=ast.parse(expr.strip(),mode='eval')
    if sum(1 for _ in ast.walk(tree))>80:raise ValueError('Plan complexity')
    def visit(n):
        value=compute(n)
        if trace is not None and isinstance(n,(ast.BinOp,ast.Call,ast.Subscript)):
            trace.append((ast.unparse(n),value))
        return value
    def compute(n):
        if isinstance(n,ast.Name) and n.id=='src':return bounded(source)
        if isinstance(n,ast.Constant):return bounded(n.value)
        if isinstance(n,ast.Name) and n.id=='prev':return bounded(previous)
        if isinstance(n,(ast.List,ast.Tuple)):
            return bounded([visit(x) for x in n.elts] if isinstance(n,ast.List) else tuple(visit(x) for x in n.elts))
        if isinstance(n,ast.UnaryOp) and isinstance(n.op,ast.USub):return bounded(-visit(n.operand))
        if isinstance(n,ast.BinOp):
            a,b=visit(n.left),visit(n.right)
            if isinstance(n.op,ast.Add) and type(a)==type(b):return bounded(a+b)
            if type(a) is not int or type(b) is not int:raise ValueError('Numeric operands required')
            op={ast.Sub:'-',ast.Mult:'*',ast.Mod:'%',ast.FloorDiv:'//'}[type(n.op)]
            return bounded(calculate('a'+op+'b',{'a':a,'b':b}))
        if isinstance(n,ast.Subscript):
            seq=visit(n.value)
            s=n.slice
            index=slice(*(visit(i) if i else None for i in (s.lower,s.upper,s.step))) if isinstance(s,ast.Slice) else visit(s)
            return bounded(seq[index])
        if isinstance(n,ast.Call) and not n.keywords:
            args=[visit(a) for a in n.args]
            if isinstance(n.func,ast.Name) and len(args)==1:
                return bounded(dict(sum=sum,min=min,max=max,sorted=sorted,len=len,abs=abs)[n.func.id](args[0]))
            if isinstance(n.func,ast.Attribute):
                obj=visit(n.func.value)
                ops={str:dict(lower=str.lower,upper=str.upper,title=str.title,strip=str.strip,
                              replace=str.replace,split=str.split,join=str.join,count=str.count,index=str.index),
                     list:dict(count=list.count,index=list.index),tuple:dict(count=tuple.count,index=tuple.index)}
                if n.func.attr=='replace' and len(args)!=2:raise ValueError('Replace needs two arguments')
                return bounded(ops[type(obj)][n.func.attr](obj,*args))
        raise ValueError('Unsupported operation')
    if not isinstance(tree.body,(ast.BinOp,ast.Subscript,ast.Call)):raise ValueError('Missing operation')
    return visit(tree.body)

def messages(prompt,prior=None):
    instruction='Write one Python expression to compute the requested result. Use input literals, not the answer. No explanation.'
    if prior:
        instruction+=' prev holds the previous result. Rebuild from original inputs for corrections.'
        prompt='Original: '+prior[0]+'\nPrevious result: '+str(prior[1])+'\nRequest: '+prompt
    return [dict(role='system',content=instruction),dict(role='user',content=prompt)]

def read_previous(text):
    text=text.strip()
    if len(text)>240:raise ValueError('Long history')
    if re.fullmatch(r'-?\d{1,30}',text):return int(text)
    if text.startswith(('[','(')):
        return bounded(ast.literal_eval(text))
    return bounded(text)

def context(history,prompt):
    from conversation_state import RESET
    if RESET.search(prompt):return
    for row in reversed((history or [])[-8:]):
        user=row.get('user')
        answer=row.get('assistant')
        if not isinstance(user,str) or not isinstance(answer,str) or not answer.strip() or row.get('timer_setup') or row.get('outcome')=='needs-work':return
        if re.fullmatch(r'(?i)(thanks|ok|got it|great)[.! ]*',user.strip()):continue
        if len(user)<=600 and len(answer)<=240:return user,answer
        return

def eligible(text):
    return (5<len(text)<=600 and not text.lstrip().startswith('/') and
        bool(re.search(r'(?i)\b(only|just|alone|nothing (?:else|more)|no explanation|without (?:any |the )?(?:explanation|showing|commentary)|all I need|on its own|bare (?:result|answer)|solely)\b',text)))

def checked(expr, prompt, prior):
    expr=expr.strip().strip('`').strip()
    tree=ast.parse(expr,mode='eval')
    refs=[n.id for n in ast.walk(tree) if isinstance(n,ast.Name)]
    if 'prev' in refs and not prior:raise ValueError('No previous result')
    previous=read_previous(prior[1]) if 'prev' in refs else None
    result=execute(expr,previous)
    # Reject invented operands. Small constants can encode slice positions.
    source=(prompt+' '+(prior[0] if prior else '')).lower()
    numerals=set(re.findall(r'\d+',source))
    words='zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty'.split()
    numerals.update(str(i) for i,w in enumerate(words) if re.search(r'\b'+w+r'\b',source))
    for n in ast.walk(tree):
        if not isinstance(n,ast.Constant):continue
        if type(n.value)==int and n.value>2 and str(n.value) not in numerals:raise ValueError('Unknown number')
        if type(n.value)==str and len(n.value)>1 and n.value.lower() not in source:raise ValueError('Unknown text')
    if not str(result).strip():raise ValueError('Empty answer')
    return str(result)

def missing_inputs(expr,prompt):
    """Flag incomplete integer arithmetic for review. Some numbers can be incidental."""
    if any(ch in prompt for ch in '[]`') or re.search(r'\d[.,]\d',prompt):return []
    inputs=set(re.findall(r'(?<![\w.])\d+\b',prompt))
    if len(inputs)<3:return []
    tree=ast.parse(expr.strip().strip('`').strip(),mode='eval')
    if not isinstance(tree.body,ast.BinOp):return []
    used={str(n.value) for n in ast.walk(tree) if isinstance(n,ast.Constant) and type(n.value)==int}
    return sorted(inputs-used) if used else []

def infer(request,prompt,model,tok,bank,base,generate,emit,activity,*,review_inputs=False):
    import json,hashlib,os
    from pathlib import Path
    folder=Path(__file__).with_name('plans-v3')
    manifest=json.loads((folder/'manifest.json').read_text())
    if manifest['base']!=base:raise ValueError('Wrong checkpoint')
    for file in ('adapters.safetensors','adapter_config.json'):
        if hashlib.sha256((folder/file).read_bytes()).hexdigest()!=manifest[file]:
            raise ValueError('Wrong adapter')
    prior=context(request.get('history'),prompt)
    query=messages(prompt,prior)
    use_slots=(review_inputs and not request.get('history')
               and os.environ.get('TACKHAMMER_QUANTITIES')=='1'
               and (folder.parent/'quantity-v1'/'manifest.json').is_file())
    total=0
    try:
        bank.select(folder)
        activity(request,'Planning from the previous turn' if prior else 'Planning the calculation')
        for attempt in range(2):
            row=generate(model,tok,query,'stream',96,emit=emit)
            total+=len(row['ids'])
            expr=tok.decode(row['ids']).strip()
            try:
                if len(row['ids'])>=96:raise ValueError('Incomplete plan')
                value=checked(expr,prompt,prior)
                if review_inputs and not prior and (not attempt or use_slots):
                    omitted=missing_inputs(expr,prompt)
                    if omitted:
                        if attempt:break
                        activity(request,'Reviewing unused quantities')
                        query[1]['content']+='\nDraft: '+expr[:240]+'\nUnused quantities: '+', '.join(omitted)[:120]+'. Check for missing factors and signs. Ignore unrelated numbers. Return one expression.'
                        continue
            except (SyntaxError,ValueError,TypeError,ArithmeticError,KeyError,IndexError,RecursionError) as error:
                if attempt:break
                activity(request,'Revising an invalid calculation')
                if review_inputs and isinstance(error,TypeError):
                    query[1]['content']+='\nInvalid operand types in '+expr[:240]+'. Use arithmetic directly for numbers. Return one corrected expression.'
                    continue
                query[1]['content']+='\nRejected expression: '+expr[:240]+'\n'+type(error).__name__+'. Use only original inputs and supported operations. Return one corrected expression.'
                continue
            activity(request,'Evaluated the expression locally')
            return dict(answer=value,route='Qwen3.5 0.8B + plan LoRA'+(' · revised' if attempt else ''),tokens=total,tps=row['tps'],peak=row['peak'])
        if use_slots:
            from quantity_slots import infer as resolve_quantities
            result=resolve_quantities(request,prompt,model,tok,bank,base,generate,emit,activity)
            if result:result['tokens']+=total
            return result
    finally:
        bank.select(None)
