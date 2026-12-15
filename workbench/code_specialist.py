"""Narrow specialist. Propose one replacement token for a unique operator or telemetry key."""
from pathlib import Path
import json,random,re
LANGS={'.py':'Python','.js':'JavaScript','.ts':'TypeScript','.rb':'Ruby','.sol':'Solidity','.rs':'Rust','.go':'Go','.ex':'Elixir','.exs':'Elixir'}
OPS={
'>=':['Allow at least {n}.','Include {n} and larger inputs.','The minimum allowed value is {n}.'],
'<=':['Permit up to and including {n}.','Allow at most {n}.','Cap the accepted values at {n} inclusive.'],
'>':['Require strictly more than {n}.','Accept only above {n}.','The input must exceed {n}.'],
'<':['Require strictly less than {n}.','Accept only below {n}.','Require a value under {n}.']}
ATTR={
'http.request.method':['Use the HTTP request method attribute.','Record HTTP verb using the request method convention.'],
'http.response.status_code':['Capture the HTTP response status code.','Use the HTTP status code attribute.'],
'url.path':['Use URL path as the span attribute.','Record the path portion of the URL.'],
'server.address':['Track the server address.','Record server hostname as the address attribute.']}
def prompt(language,code,task):
    return f'{language} edit. Reply with only the new comparison operator or OpenTelemetry attribute name.\nSource: {code.strip()}\nChange: {task}'
def sample(seed,count):
    rng=random.Random(seed)
    for i in range(count):
        lang=list(LANGS.values())[i%6]
        name=rng.choice(['count','size','price','total','score','n','level'])
        if i%5:
            op=rng.choice(list(OPS))
            other=rng.choice([o for o in OPS if o!=op])
            n=rng.randint(2,400)
            source=f'{name} {other} {n}'
            code={'Python':f'return {source}','JavaScript':f'return {source};','TypeScript':f'const valid: boolean = {source};','Solidity':f'require({source});','Rust':f'let valid = {source};','Ruby':f'valid = {source}'}[lang]
            task=rng.choice(OPS[op]).format(n=n)
        else:
            op=rng.choice(list(ATTR))
            lang='OpenTelemetry'
            method=rng.choice(['setAttribute','set_attribute'])
            code=f'span.{method}("legacy.{name}", {name})'
            task=rng.choice(ATTR[op])
        yield dict(messages=[dict(role='user',content=prompt(lang,code,task)),dict(role='assistant',content=op)])
if __name__=='__main__':
    base=Path(__file__).resolve().parent
    out=base/'lora-code'
    out.mkdir(exist_ok=True)
    for tag,seed,n in [('train',86,448),('valid',64,42)]:
        (out/f'{tag}.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in sample(seed,n)))
    (out/'train.yaml').write_text((base/'lora-tools-v2/train.yaml').read_text().replace('lora-tools-v2','lora-code').replace('126','160'))

# Keep the adapter's authority narrow. A prediction must agree with a separate
# interpretation of the request, and only the located span can change.
def scope(source,goal,relative):
    language=LANGS.get(Path(relative).suffix)
    if not language or len(goal)>155 or '\n' in goal or re.search(r'\b(?:not|except|also|instead|and then|then|or else)\b',goal,re.I): return
    if language in ("Go","Elixir"):
        if "not " in source or any(marker in source for marker in ('"', "'", "`", "#", "//", "/*", "!")):
            return
    matches=list(re.finditer(r'\b[A-Za-z_]\w*\s*(>=|<=|>|<)\s*(\d+)\b',source))
    checks=[]
    for match in matches:
        number=match[2]
        if re.findall(r'\b\d+\b',goal)!=[number]: continue
        checks.append(match)
    if len(checks)==1:
        m=checks[0]
        patterns={'>=':r'at least|minimum|or (?:above|higher|more)|and (?:above|over|larger)', '<=':r'at most|maximum|up to|or (?:below|lower|less)|and (?:below|smaller)', '>':r'greater than|more than|exceed|strictly above', '<':r'less than|under|strictly below|lower than'}
        if re.search(r'\b(reject|deny|exclude|invalid|fail|unless|disallow|reverse|negate|decrease|increase)\b',goal,re.I): return
    else:
        attrs=list(re.finditer(r'''\b(?:set_attribute|setAttribute)\(\s*["']([\w.]+)["']''',source))
        if len(attrs)!=1 or not re.search(r'attribute|telemetry|span|key',goal,re.I): return
        language='OpenTelemetry'
        m=attrs[0]
        patterns=dict(zip(ATTR,[r'http (?:request )?(?:method|verb)',r'(?:response |http )?status code',r'url path',r'server (?:address|hostname)']))
    desired=[key for key,pattern in patterns.items() if re.search(r'\b(?:'+pattern+r')\b',goal,re.I)]
    if len(desired)!=1 or desired[0]==m[1]: return
    line=source[source.rfind('\n',0,m.start())+1:].split('\n',1)[0]
    if len(line)>220 or line.strip().startswith(('#','//','*')): return
    return prompt(language,line,goal),m.span(1),desired[0]

def propose(original,instruction,relative,loader):
    target=scope(original,instruction,relative)
    if not target: return
    query,(first,last),expected=target
    from run import generate,mx
    from telemetry import publish
    publish(stage='Checking focused edit',model='Qwen3 0.6B · code LoRA')
    model,tok=loader(True,adapter='code')
    mx.reset_peak_memory()
    row=generate(model,tok,query,'stream',12)
    result=tok.decode(row['ids']).strip()
    if result==expected:
        return original[:first]+result+original[last:],row,'0.6B code LoRA · checked token'
