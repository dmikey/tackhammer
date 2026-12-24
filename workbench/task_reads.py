"""Discover narrowly scoped job observations from the live catalog."""
import re

HANDLE = re.compile(r'[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,159}')
KEY = re.compile(r'(session|job|operation|task|run|workflow|batch)[_-]?id', re.I)
BAD = {'cancel','delete','submit','retry','restart','start','stop','update','send','write','create','execute','remove','publish','set','reset','upload','change','clear','refresh','resume','download','trigger','post','patch','put','invoke','abort','save','deploy','purge'}

def observation(tool):
    name = tool['name']
    tokens = re.findall('[a-z]+', re.sub('([a-z])([A-Z])',r'\1 \2',name).lower())
    if not tokens or set(tokens) & BAD or not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}',name):
        return
    if tool.get('read_only') is not True:
        return
    schema = tool.get('schema',{})
    required = schema.get('required') or []
    if not isinstance(required,list) or len(required)!=1 or not isinstance(required[0],str) or not KEY.fullmatch(required[0]):return
    if tokens[-1] in ('status','progress','wait','poll','state') or tokens[0] in ('poll','wait'):return 'status'
    if tokens[-1] in ('result','results','artifacts','metrics','output'):return 'result'

def canonical(key):
    match=KEY.fullmatch(key)
    if match:return match[1].lower()+'_id'

def handle(args):
    pairs=set()
    for k,v in args.items():
        key=canonical(k)
        if not key or v is None or v=='n/a':continue
        if type(v) not in (str,int) or not HANDLE.fullmatch(str(v)) or str(v).lower() in ('none','null','unknown'):return
        pairs.add(key+':'+str(v))
    if len(pairs)==1:return pairs.pop()

def arguments(tool,ref):
    schema=tool['schema']
    key=schema['required'][0]
    spec=schema.get('properties',{}).get(key,{})
    if spec.get('type')=='integer':
        if not re.fullmatch('0|[1-9][0-9]{0,17}',ref):raise ValueError('invalid numeric reference')
        return {key:int(ref)}
    return {key:ref}

def scoped(tool,args):
    if not observation(tool) or not handle(args):return
    key=tool['schema']['required'][0]
    if key not in args:return
    for k,v in args.items():
        if k==key:continue
        if k=='max_wait_seconds' and type(v) is int and 0<v<=60:continue
        if k=='include_metadata' and v is True:continue
        if k=='include_previews' and v is False:continue
        if k=='filename' and isinstance(v,str) and re.fullmatch(r'[\w-]{1,64}\.json',v):continue
        return
    return handle(args)

def receipt(refs,output):
    import json
    values=dict(refs)
    try:
        body=json.loads(output)
        items=body.items() if isinstance(body,dict) else []
    except ValueError:
        items=[line.split('=',1) for line in output.splitlines() if '=' in line]
    for k,v in items:
        if KEY.fullmatch(k):
            if k in values and str(values[k])!=str(v):return
            values[k]=v
    return handle(values)

def select(entries,key,role):
    """Prefer the one long-poll reader over snapshot reads, never break ties by order."""
    matches=[t for t in entries if observation(t)==role and
             canonical(t['schema']['required'][0])==key]
    if role=='status':
        waits=[t for t in matches if re.search(r'(?i)(?:^|[._-])(wait|poll)(?:[._-]|$)',t['name'])]
        if waits:matches=waits
    return matches

def summary(data):
    for key in ('summary','message','description','headline','result','output'):
        text=data.get(key)
        if isinstance(text,str) and text.strip() and not re.search(
                r'[{}]|^\s*\[|--- Structured fields|\w+_\w+\s*=|(?i:bearer |password|api.key|access.token)',text,re.M):
            return text.strip()[:1200]

def normalize(raw):
    """Keep the wire schema intact for calls and normalize receipts for the monitor."""
    if not isinstance(raw,dict):return raw
    from autonomous_job import fields
    data=fields(raw)
    refs=raw.get('refs') or {}
    for source in (refs,dict(data)):
        for name,value in source.items():
            key=canonical(name)
            if not key or value is None or value=="n/a":continue
            if key in data and str(data[key])!=str(value):raise ValueError('conflicting references')
            data[key]=str(value)
    return dict(raw,output=data)
