"""Experimental constrained transitions. No network, file or action tools."""
import ast
import re
from pathlib import Path
from functools import lru_cache
from plan_executor import bounded

LABELS='reverse sort unique sum count max min upper lower title split join replace head tail skip trim add subtract multiply divide append prepend revise abstain'.split()
QUOTE=re.compile(r"""(?<!\w)([`"'])(.*?)\1""")
LIST=re.compile(r'\[[^\[\]]{1,230}\]')
NUM=re.compile(r'(?<![\w.])-?\d+(?![\w.])')
def normalize(text):
    return text.translate(str.maketrans('“”‘’','""\'\'')).strip()

def transition(op,value,args):
    bounded(value)
    if isinstance(value,list) and op in ('append','prepend') and len(args)==1:
        return bounded(value+args if op=='append' else args+value)
    if op in ('add','subtract','multiply','divide'):
        if type(value)!=int or len(args)!=1 or type(args[0])!=int:raise ValueError
        n=args[0]
        if op=='divide' and value%n:raise ValueError
        return bounded(dict(add=int.__add__,subtract=int.__sub__,multiply=int.__mul__,divide=int.__floordiv__)[op](value,n))
    if op in ('head','tail','skip','trim'):
        if len(args)!=1 or type(args[0])!=int or args[0]<=0:raise ValueError
        n=args[0]
        return bounded(value[dict(head=slice(n),tail=slice(-n,None),skip=slice(n,None),trim=slice(-n))[op]])
    if op in ('append','prepend','replace','join','split'):
        if not all(type(a)==str and a for a in args) or len(args)!=(2 if op=='replace' else 1):raise ValueError
        if op=='join':
            if type(value)!=list:raise ValueError
            return bounded(args[0].join(value))
        if type(value)!=str:raise ValueError
        if op=='replace' and args[0] not in value:raise ValueError
        return bounded(dict(append=lambda:value+args[0],prepend=lambda:args[0]+value,
            split=lambda:value.split(args[0]),replace=lambda:value.replace(*args))[op]())
    if args:raise ValueError
    f=dict(reverse=lambda v:v[::-1],sort=sorted,unique=lambda v:list(dict.fromkeys(v)),
           sum=sum,count=len,max=max,min=min,upper=str.upper,lower=str.lower,title=str.title)
    return bounded(f[op](value))

def features(model,tok,texts):
    import mlx.core as mx
    import numpy as np
    lm=getattr(model,'language_model',model)
    tokens=[tok.encode('Operation: '+s+'\nType:',add_special_tokens=False) for s in texts]
    if max(map(len,tokens))>256:raise ValueError
    size=max(map(len,tokens))
    batch=mx.array([t+[0]*(size-len(t)) for t in tokens])
    h=lm.model(batch)
    z=mx.stack([mx.concatenate([h[i,len(t)-1],mx.mean(h[i,:len(t)],axis=0)]) for i,t in enumerate(tokens)])
    return np.array(z.astype(mx.float32))

@lru_cache(maxsize=1)
def weights():
    import numpy as np
    with np.load(Path(__file__).with_name('transition-head.npz'),allow_pickle=False) as doc:
        return {k:doc[k] for k in doc.files}

def predict(model,tok,texts,base):
    import numpy as np
    w=weights()
    if str(w['base'])!=base or w['labels'].tolist()!=LABELS:raise ValueError
    scores=((features(model,tok,texts)-w['mean'])/w['scale'])@w['A']@w['B']
    out=[]
    for row in scores:
        best=np.argsort(row)
        if not np.isfinite(row).all() or row[best[-1]]-row[best[-2]]<1.8:raise ValueError
        out.append(LABELS[best[-1]])
    return out
def decode(text,previous=None):
    """Extract input literals independently of operator classification."""
    text=normalize(text)
    seq=LIST.search(text)
    if seq:
        state=bounded(ast.literal_eval(seq.group()))
        text=text[:seq.start()]+' input '+text[seq.end():]
    elif previous is not None:
        state=previous
    else:
        start=QUOTE.search(text)
        if not start:raise ValueError('No source')
        state=start[2]
        text=text[:start.start()]+' input '+text[start.end():]
    if LIST.search(text):raise ValueError('Ambiguous list')
    literals=[]
    def hide(m):
        literals.append(m[2])
        return ' @ '
    text=QUOTE.sub(hide,text)
    text=re.sub(r'(?i)(?:^|[.?!;]\s+)(?:please )?(?:reply|answer|show|output|return|give|print|respond)\b(?=[^.!?;@]*\b(?:only|just|alone|nothing else)\b)[^.!?;@]*[.!?]?$', '',text.strip())
    text=re.sub(r'(?i)^\s*input\s+(?:[—–-]|is|are|lists?|contains?|represents?)\s+[^.!?@]*[.!?]\s*', '',text)
    parts=re.split(r'(?i)(?:\s*[?!,;.]\s+(?:(?:and )?(?:then |next |finally )?)|\s+(?:and then|then|and)\s+)',text)
    steps=[]
    for part in parts:
        part=part.strip(' .!?')
        if not part:continue
        if re.fullmatch(r'(?i)(?:please )?(?:(?:give|show|output|return|reply|answer|print)(?: me| with)? )?(?:only|just|no explanation|nothing else)(?: the)?(?: final)?(?: updated)?(?: result| answer| list| number| value| text| string)?',part):continue
        args=[]
        def restore(m):
            if m[0]=='@':
                val=literals.pop(0)
                args.append(val)
                return repr(val)
            args.append(int(m[0]))
            return m[0]
        part=re.sub('@|'+NUM.pattern,restore,part)
        if not steps and len(parts)>1 and re.match(r'(?i)^(?:from|using|given|with|for|on)\b',part) and not args:
            continue
        if steps and not args and re.match(r'(?i)^(?:including|keeping|preserving)\b',part):
            last,values=steps[-1]
            steps[-1]=(last+' '+part,values)
            continue
        steps.append((part,args))
    if not 1<=len(steps)<=8 or literals:raise ValueError
    return state,steps

def evaluate(value,steps,ops):
    if len(steps)!=len(ops):raise ValueError
    for (clause,args),op in zip(steps,ops):
        if isinstance(value,list) and op in ('add','subtract','multiply','divide') and re.search(r'(?i)\b(each|every|all)\b',clause):
            value=bounded([transition(op,x,args) for x in value])
        else:
            value=transition(op,value,args)
    if not str(value).strip():raise ValueError
    return value

def infer(request,prompt,model,tok,base,activity):
    from plan_executor import context,read_previous
    prior=context(request.get('history'),prompt)
    previous=None
    if prior and not LIST.search(prompt):
        previous=read_previous(prior[1])
    if '`' in prompt and not re.search(r'(?i)\b(then|afterwards|before|instead|change|modify|correct)\b',prompt):
        result=explicit_expression(prompt,previous)
        if result is not None and str(result).strip():
            activity(request,'Checked the supplied expression')
            return dict(answer=str(result),route='Local expression',tokens=0,tps=0)
    state,steps=decode(prompt,previous)
    # Match the state-bearing training examples. Commit only complete paths.
    value=state
    ops=[]
    for step in steps:
        op,=predict(model,tok,['State '+str(value)+' | '+step[0]],base)
        if op in ('revise','abstain'):return
        value=evaluate(value,[step],[op])
        ops.append(op)
    activity(request,'Applied '+', '.join(ops))
    return dict(answer=str(value),route='Qwen3.5 0.8B + state transitions',tokens=0,tps=0)


def explicit_expression(text,previous):
    """Bind one literal source to one explicit expression. Unrelated prose is never executed."""
    from plan_executor import execute
    snippets=re.findall(r'`([^`\n]+)`',text)
    expressions=[]
    for snippet in snippets:
        try:tree=ast.parse(snippet,mode='eval')
        except SyntaxError:continue
        if isinstance(tree.body,(ast.Call,ast.Subscript,ast.BinOp)):
            expressions.append(tree)
    if len(expressions)!=1:return
    tree=expressions[0]
    names={n.id for n in ast.walk(tree) if isinstance(n,ast.Name)}
    functions={n.func.id for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name)}
    names-=functions
    if len(names)>1:return
    sources=LIST.findall(re.sub(r'`[^`]+`',lambda m:m[0] if m[0][1:2]=='[' else '',text))
    if len(sources)>1:return
    if names:
        if sources:previous=bounded(ast.literal_eval(sources[0]))
        if previous is None:return
        for n in ast.walk(tree):
            if isinstance(n,ast.Name) and n.id in names:n.id='prev'
    return execute(ast.unparse(tree),previous)
