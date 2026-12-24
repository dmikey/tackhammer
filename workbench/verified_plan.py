"""Opt-in exact-result expert. Model proposals have no access to actions or files."""
from collections import Counter
from dataclasses import dataclass
import operator
import re
from conversation_state import RESET
from plan_executor import bounded
from transitions import decode,transition,LIST,QUOTE
from reconstruct import exact_request

@dataclass(frozen=True)
class Step:
    op: str
    args: tuple
    each: bool=False

def require(ok):
    if not ok:raise ValueError('unverified step')

def apply(v,s):
    bounded(v)
    if s.each:
        require(isinstance(v,list))
        return bounded([apply(x,Step(s.op,s.args)) for x in v])
    op,a=s.op,s.args
    if op in ('rotate_left','rotate_right'):
        n,=a
        require(type(n)==int and n>=0 and len(v)>0)
        offset=(n if op=='rotate_left' else -n)%len(v)
        out=v[offset:]+v[:offset]
    elif op in ('odd_positions','even_positions'):
        require(not a)
        out=v[int(op=='even_positions')::2]
    elif op=='filter':
        criterion,literal=a
        require(isinstance(v,list))
        matches={'ge':operator.ge,'le':operator.le,'lt':operator.lt,'gt':operator.gt,
                 'starts':str.startswith,'ends':str.endswith}
        out=[x for x in v if matches[criterion](x,literal)]
    elif op=='strip':
        require(not a and isinstance(v,str))
        out=v.strip()
    elif op=='descending':
        require(not a and isinstance(v,list))
        out=sorted(v,reverse=True)
    elif op=='unique' and isinstance(v,str):
        require(not a)
        out=''.join(dict.fromkeys(v))
    else:
        out=transition(op,v,list(a))
    verify(v,s,bounded(out))
    return out

def verify(v,s,out):
    """Check the postcondition against the input, without calling the executor."""
    op,a=s.op,s.args
    if op in ('sort','descending'):
        cmp=operator.le if op=='sort' else operator.ge
        require(Counter(out)==Counter(v) and all(cmp(x,y) for x,y in zip(out,out[1:])))
    elif op=='unique':
        require(set(v)==set(out) and len(set(v))==len(out) and
                all(v.index(x)<v.index(y) for x,y in zip(out,out[1:])))
    elif op in ('reverse','rotate_left','rotate_right'):
        require(type(out)==type(v) and len(out)==len(v))
        require(all(x==v[-1-i if op=='reverse' else (i+(a[0] if op=='rotate_left' else -a[0]))%len(v)]
                    for i,x in enumerate(out)))
    elif op in ('odd_positions','even_positions','head','tail','skip','trim'):
        def accept(i):
            if op=='even_positions':return i%2==1
            if op=='odd_positions':return i%2==0
            return dict(head=i<a[0],tail=i>=len(v)-a[0],skip=i>=a[0],trim=i<len(v)-a[0])[op]
        require(list(out)==[x for i,x in enumerate(v) if accept(i)])
    elif op in ('upper','lower'):
        require(out.casefold()==v.casefold() and (out.upper() if op=='upper' else out.lower())==out)
    elif op=='title':require(v.casefold()==out.casefold() and out.istitle())
    elif op=='filter':
        criterion,literal=a
        exclude={'ge':operator.lt,'le':operator.gt,'lt':operator.ge,'gt':operator.le,
                 'starts':lambda x,y:x[:len(y)]!=y,'ends':lambda x,y:x[-len(y):]!=y}
        require(out==[x for x in v if not exclude[criterion](x,literal)])
    elif op=='strip':require(out in v and v.strip()==out)
    elif op=='split':require(a[0].join(out)==v and all(a[0] not in x for x in out))
    elif op=='join':require(out.split(a[0])==v)
    elif op=='replace':require(out==a[1].join(v.split(a[0])))
    elif op=='prepend':require(out==a[0]+v)
    elif op=='append':require(out==v+a[0])
    elif op=='count':require(out==sum(1 for _ in v))
    elif op=='sum':require(sum([-out,*v])==0)
    elif op=='add':require(out-a[0]==v)
    elif op=='subtract':require(out+a[0]==v)
    elif op=='multiply':require((a[0]==0 and out==0) or (a[0]!=0 and divmod(out,a[0])==(v,0)))
    elif op=='divide':require(out*a[0]==v and a[0]!=0)
    else:raise ValueError('no independent check')

def prior_user(history,prompt):
    if RESET.search(prompt):return
    for r in reversed((history or [])[-4:]):
        if not isinstance(r,dict) or any(r.get(k) for k in ('observation','source_paths','pending_tool','artifactID','timer_setup')):return
        user=r.get('user')
        if not isinstance(user,str) or RESET.search(user) or r.get('response_state') in ('waiting','blocked','failed'):return
        if re.fullmatch(r'(?i)(thanks|ok|got it|great)[.! ]*',user.strip()):continue
        if user!=prompt and exact_request(user):return user
        return

SMALL='zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty'.split()
def numbers(text):
    return re.sub(r'\b('+'|'.join(SMALL)+r')\b',lambda m:str(SMALL.index(m[0].lower())),text,flags=re.I)

def revised(original,text):
    """Replace a unique referenced operand and replay. Repeated values need more context."""
    for pattern,swapped in [(r'\b(\d+)(?:\s+[a-z]+){0,3}?\s*,?\s+(?:not|instead of|rather than)\s+(\d+)\b',True),
                            (r'(?:from|change|correct|replace)\s+(\d+)\s+(?:to|with)\s+(\d+)',False)]:
        match=re.search(pattern,text,re.I)
        if not match:continue
        old,new=match.groups()[::(-1 if swapped else 1)]
        anchors=re.findall(r'\b\d+\b',text[:match.start()])
        require(not re.search(r'\d',text[match.end():]))
        if anchors:
            require(len(anchors)==1)
            # A repeated group count can identify the correction, but cannot introduce a new operand.
            require(re.search(r'\b'+anchors[0]+r'\b[^\d.!?;]{1,48}\b'+old+r'\b',original))
        rewritten,count=re.subn(r'\b'+old+r'\b',new,original)
        require(count==1 and old!=new)
        return rewritten

def ledger(text,propose,start=None):
    """Ground grouped quantities in source order. Refuse partial ledgers or unsupported rates."""
    require(not re.search(r'[$@%:/=+-]|\d[.,]\d|\b(?:half|double|twice|except|percent|approximately|instead|not)\b',text,re.I))
    clauses=[s.strip() for s in re.split(r'(?i)[.,;!?]|\b(?:and|then|but)\b',text) if re.search(r'\d',s)]
    require(1<=len(clauses)<=8 and (start is not None or len(clauses)>=2))
    total=0 if start is None else bounded(start)
    require(type(total)==int)
    from quantity_slots import SLOTS,evaluate
    bindings={}
    expression=[]
    if start is not None:
        bindings[SLOTS[0]]=start
        expression.append(SLOTS[0])
    for i,(clause,(op,confidence)) in enumerate(zip(clauses,propose(clauses),strict=True)):
        ns=list(map(int,re.findall(r'\b\d{1,8}\b',clause)))
        require(len(ns)==len(re.findall(r'\d+',clause)) and 1<=len(ns)<=2)
        if len(ns)==2:require(re.search(r'(?i)\b(?:each|of|per|every|apiece)\b',clause))
        amount=ns[0] if len(ns)==1 else ns[0]*ns[1]
        if i==0 and start is None:
            require(op in ('keep','gain') and confidence>=.12)
            op='gain'
        else:
            require(op in ('gain','loss','keep') and confidence>=.12)
            if op=='keep':require(len(ns)==2)
        total=apply(total,Step('subtract' if op=='loss' else 'add',(amount,)))
        slots=SLOTS[len(bindings):len(bindings)+len(ns)]
        require(len(slots)==len(ns))
        bindings.update(zip(slots,ns))
        if expression:expression.append('-' if op=='loss' else '+')
        expression.append('*'.join(slots))
    # Verify the fold against a separately parsed slot expression with complete operand coverage.
    require(len(bindings)==len(re.findall(r'\d+',text))+(start is not None))
    require(total==evaluate(''.join(expression),bindings,0))
    return total

ALIASES=dict(ascending='sort',length='count',total='sum',prefix='prepend',suffix='append',times='multiply',loss='subtract',gain='add')
def sequence(text,propose,start=None):
    # Protect literal payloads from word-number rewriting.
    text=re.sub(r'\b(leading and trailing|trailing and leading)\s+(whitespace|spaces)\b',r'surrounding \2',text,flags=re.I)
    value,parts=decode(text,start)
    labels=list(propose([s for s,_ in parts]))
    require(len(labels)==len(parts))
    done=0
    for (clause,args),(label,gap) in zip(parts,labels):
        if not done and not args and label in ('keep','discard_noise') and re.search(r'\binput$',clause):continue
        if done and not args and re.fullmatch(r'(?i)what is the (?:resulting|final|new) (?:python )?(?:list|string|number|value)',clause):continue
        if re.search(r'(?i)\b(?:field|positions?|indices|words?|columns?)\b',clause) and label in ('upper','lower','reverse','replace'):raise ValueError('scoped operation')
        if not args and re.search(r'(?i)^(?:reply|respond|return|show|give|output|print|answer)\b',clause) and re.search(r'(?i)\b(?:only|just|nothing else|without quotes)\b',clause):
            require(label in ('discard_noise','unrelated','extend_result'))
            continue
        require(gap>=.12 and not re.search(r'(?i)\b(?:except|without changing|unless|instead|do not|never)\b',clause))
        op=ALIASES.get(label,label)
        each=isinstance(value,list) and bool(re.search(r'(?i)\b(?:each|every|individually)\b',clause))
        if op=='filter':
            patterns={'ge':r'at least','le':r'at most','gt':r'(?:more|greater) than','lt':r'less than',
                      'starts':r'starts? with','ends':r'ends? with'}
            criterion,=[k for k,pat in patterns.items() if re.search(r'\b'+pat+r'\b',clause,re.I)]
            args=[criterion,*args]
        value=apply(value,Step(op,tuple(args),each))
        done+=1
    require(done and str(value).strip())
    return value

def solve(prompt,original,propose):
    require(exact_request(prompt) and not re.search(r'(?i)\b(?:explain|deploy|execute|send|email|publish|save|delete file|write code)\b',prompt))
    if not original and not (LIST.search(prompt) or QUOTE.search(prompt)):
        require(re.search(r'(?i)\b(?:how many|total|quantity|count|calculate|integer|number|how much)\b',prompt))
    if LIST.search(prompt) or (not original and QUOTE.search(prompt)):
        return sequence(prompt,propose)
    if original:
        if LIST.search(original) or QUOTE.search(original):
            value=sequence(original,propose)
            require(re.search(r'(?i)\b(?:previous|that|it|those|result|returned|output|answer)\b',prompt))
            return sequence(prompt,propose,value)
        old,current=map(numbers,(original,prompt))
        rewrite=revised(old,current)
        if rewrite:return ledger(rewrite,propose)
        require(re.search(r'(?i)\b(?:previous|that|result|remaining|answer)\b',prompt))
        return ledger(current,propose,ledger(old,propose))
    return ledger(numbers(prompt),propose)

def infer(request,prompt,model,tok,base,activity):
    from operation_features import proposals
    if not exact_request(prompt):return
    prior=prior_user(request.get('history'),prompt)
    if not (LIST.search(prompt) or QUOTE.search(prompt) or re.search(r'\d',prompt) or prior):return
    activity(request,'Plan · Check the original inputs → verify each operation')
    is_ledger=not any(LIST.search(t) or QUOTE.search(t) for t in (prompt,prior or ''))
    value=solve(prompt,prior,lambda texts:proposals(model,tok,texts,base,ledger=is_ledger))
    kind='event ledger' if is_ledger else 'checked operations'
    activity(request,'Checked the intermediate results')
    # Verifying execution does not prove semantic interpretation.
    return dict(answer=str(value),route='Qwen3.5 0.8B + '+kind,tokens=0,tps=0)
