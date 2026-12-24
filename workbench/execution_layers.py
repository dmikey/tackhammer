"""Opt-in, local, exact-answer experts. No tool or permission changes."""
from pathlib import Path
from collections import Counter
from functools import lru_cache
import re, json, hashlib

ROOT=Path(__file__).with_name('execution-v2')
FORMAT=re.compile(r'(?i)\b(?:only|just|no explanation|nothing else|alone|nothing more|no words|single (?:number|word|value))\b')
def features(text):
    words=re.findall(r"[a-z]+|\d+|[\[\](){}:=%+*/]",text.lower())
    words=['#' if w.isdigit() else w for w in words]
    shape=['digit' if w=='#' else 'symbol' if not w.isalpha() else 'word' for w in words]
    return Counter(words+['@'+a+b for a,b in zip(shape,shape[1:])]+[a+' '+b for a,b in zip(words,words[1:])])

def select(weights,text,prior=''):
    if not 5<len(text)<=600 or not FORMAT.search(text):return
    x=features(text)
    if prior:
        for k,v in features(prior[:600]).items():x[k]+=v*.65
    scores=sorted((sum(min(v,2)*w.get(k,0) for k,v in x.items()),label)
                  for label,w in weights.items())
    best,label=scores[-1]
    if best<.8 or best-scores[-2][0]<.7:return
    return label

@lru_cache(maxsize=1)
def manifest():
    return json.loads((ROOT/'manifest.json').read_text())

def parts(doc,expert,followup,base):
    if base!=doc['base']:raise ValueError('Base mismatch')
    # More independent checking for derived numeric answers than literal edits.
    review={'quantity':.45,'python':.35,'edit':.2}[expert] if followup else 0
    layers=[]
    for key,weight in [('solve',1-review),('review',review)]:
        if not weight:continue
        folder=ROOT/key
        for name in ('adapter_config.json','adapters.safetensors'):
            if hashlib.sha256((folder/name).read_bytes()).hexdigest()!=doc[key][name]:
                raise ValueError('Adapter mismatch')
        layers.append((folder,weight))
    return layers


def prior_turn(history, prompt):
    from conversation_state import RESET, REF
    if not history or RESET.search(prompt):
        return
    pair=history[-1]
    user,answer=pair.get('user'),pair.get('assistant')
    if (pair.get('outcome')=='needs-work' or pair.get('timer_setup') or not user or not answer
            or len(user)>600 or len(answer)>240 or not FORMAT.search(user)):
        return
    overlap=set(re.findall('[a-z]{4,}',prompt.lower())) & set(re.findall('[a-z]{4,}',user.lower()))
    if REF.search(prompt) or overlap-{'answer','reply','only','just','return','give','result','number','what','with'}:
        return user,answer


def run_expert(request, prompt, model, tok, bank, base, generate, emit, activity):
    """Temporary layers are never reused across prompts or shared with action planning."""
    doc=manifest()
    prior=prior_turn(request.get('history'),prompt)
    expert=select(doc['weights'],prompt,prior[0] if prior else '')
    if not expert:return
    messages=[]
    if prior:
        messages=[dict(role='user',content=prior[0]),dict(role='assistant',content=prior[1])]
    messages.append(dict(role='user',content=prompt))
    layers=parts(doc,expert,bool(prior),base)
    route='Qwen3.5 0.8B + '+expert+' execution LoRA'
    if prior:route+=' + review LoRA'
    try:
        bank.compose(layers)
        activity(request,route)
        row=generate(model,tok,messages,'stream',80,emit=emit)
        draft=tok.decode(row['ids']).strip()
        if not draft or len(row['ids'])>=80 or draft.startswith(('TOOL_QUERY','ASK_USER','<think>')):
            return
        if expert=='quantity':
            from literal_check import equation
            computed=equation(draft)
            if computed and '=' in draft:
                draft=computed
                activity(request,'Recalculated the arithmetic')
        tokens=len(row['ids'])
        if prior and expert=='quantity' and re.fullmatch(r'-?\d+',draft):
            activity(request,'Checking the result against the inputs')
            query=messages[:-1]+[dict(role='user',content=prompt+'\nGive a short check and the result.')]
            check=generate(model,tok,query,'stream',64,emit=emit)
            tokens+=len(check['ids'])
            if len(check['ids'])<64:
                correction=verified_correction(draft,tok.decode(check['ids']),prior[0]+' '+prompt)
                if correction and correction!=draft:
                    activity(request,'Corrected the result after recalculation')
                    draft=correction
        return dict(answer=draft,route=route,tokens=tokens,tps=row['tps'],peak=row['peak'])
    finally:
        bank.select(None)


def verified_correction(draft,check,source):
    """Accept only a reproducible integer check grounded in the request."""
    from literal_check import equation
    lines=[s.strip() for s in check.splitlines() if s.strip()]
    if len(lines)!=2 or not re.fullmatch(r'-?\d+',lines[-1]):return
    expr=lines[0].split('=',1)[0].strip()
    numbers=re.findall(r'\d+',expr)
    if len(numbers)<2 or Counter(numbers)!=Counter(re.findall(r'\d+',source)):
        return
    if not re.fullmatch(r'-?\d+',draft) or equation(expr)!=lines[-1]:return
    return lines[-1]
