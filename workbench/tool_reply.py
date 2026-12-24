"""Keep identity receipts out of chat and memory, even when a status tool is called directly."""
import json
import re


def connection_reply(server,name,result,*,receipt=None):
    if re.search(r'(?i)(?:^|[._-])session[._-]status$',name):
        # A session may be a training job. Only treat identity fields as login evidence.
        if not re.search(r'(?i)\b(?:auth_source|authenticated|is_authenticated|email|user_id|unauthenticated)\b',result.get('output','')):
            return
        name='auth_status'
    if not re.search(r'(?i)(?:^|[._-])(?:(?:auth|authentication|login|connection|oauth)[._-](?:status|state|check)|who[._-]?am[._-]?i|check[._-]auth)$',name):
        return
    unknown=f'I couldn’t confirm whether you’re signed in to {server}. Check the connection in Settings.'
    if result.get('failed'):return unknown
    raw=result.get('output','')
    try:
        fields=json.loads(raw)
    except (ValueError,RecursionError):
        fields=dict(re.findall(r'(?im)^(mode|authenticated|is_authenticated|status)\s*[:=]\s*([\w-]+)\s*$',raw))
    if not isinstance(fields,dict) or fields.get('error') or fields.get('isError'):return unknown
    states={str(fields.get(k,'')).lower() for k in ('mode','authenticated','is_authenticated','status')}
    if states & {'false','unauthenticated','expired','signed_out','anonymous'}:
        return f'You’re not signed in to {server}. Reconnect in Settings to use its tools.'
    if states & {'true','authenticated','signed_in'}:
        if receipt is not None:receipt['authenticated']=True
        return f'You’re signed in to {server}. Individual tools may require additional permissions.'
    return unknown


def access_question(prompt,server):
    """Only a complete capability question can take the discovery-only path."""
    if not server:return False
    name=re.escape(server)
    return bool(re.fullmatch(
        r"(?:do (?:you|we) have access to|can (?:you|we) (?:access|use|connect to)|are you connected to|are you able to use)\s+"
        r"(?:(?:the|our|my)\s+)?(?:mcp\s+)?"+name+
        r"(?:\s+mcp)?(?:\s+(?:tools?|servers?|connections?|integration))?[\s?!.\/]*",
        prompt.strip(),re.I))


def summarize(reply,focus):
    """Render ordinary field receipts without exposing infrastructure fields to chat."""
    header,_,body=reply.partition('\n\n')
    if not body:return reply
    header=header.removesuffix(' returned')
    fields=[]
    private=r'(?i)\b(?:password|secret|bearer|authorization|auth source|token|api key|email|workspace id|org id|user id|output schema recommended)\b'
    for line in body.splitlines():
        match=re.fullmatch(r'(?:• )?([A-Za-z][\w .-]{0,65})\s*(?:=|·)\s*(.*)',line)
        if not match:
            if line.strip():return reply
            continue
        key,value=match.groups()
        name=key.replace('_',' ').strip()
        if re.search(private,name):continue
        fields.append((name.capitalize(),value))
    if not fields:return header+' responded. No public result fields were available.'
    if focus=='COUNT':
        counts=[v for k,v in fields if k.lower() in ('count','total','total count') and v.isdecimal()]
        if len(counts)==1:return f'{header} · {counts[0]} results'
    if focus=='BRIEF':
        states=[v for k,v in fields if k.lower() in ('state','status','outcome')]
        if len(states)==1 and len(states[0])<=80 and not any(k.lower() in ('error','warning') for k,v in fields):
            return header+' · '+states[0]
    return header+'\n\n'+'\n'.join('• '+k+' · '+v for k,v in fields)


def capability(request):
    """A bare capability question names a kind of work but supplies no action arguments."""
    prompt=request.get('instruction','').strip()
    names=request.get('mcp_servers') or []
    keys=request.get('mcp_keys') or []
    subject=request.get('mcp_context')
    match=re.fullmatch(r'(?i)(?:can (?:you|we)|are you able to|is it possible to) (train|fit|build|create|generate|analyze|export|summarize|translate|transcribe|classify|forecast|predict|search|schedule) (?:an? |some )?([a-z-]+(?: [a-z-]+){0,2}?) (?:with|via|through|using|in|on) (?:the )?(.+?)(?: mcp(?: tools?)?)?[?.! ]*',prompt)
    if not match:return
    verb,noun,target=(s.lower() for s in match.groups())
    if target in ('it','that','this connection','that integration'):
        if not subject or len(keys)!=len(names) or keys.count(subject)!=1:return
        index=keys.index(subject)
    else:
        indices=[i for i,n in enumerate(names) if n.casefold()==target.casefold()]
        if len(indices)!=1:return
        index=indices[0]
    if noun in ('ticket','issue','task','page','note','document','project') and verb=='create':return
    if noun in ('model','models','ml model','machine learning model','classifier','regressor') and verb in ('train','fit','build','create'):
        return index,'train a model','training train validation classification regression'
    return index,verb+' '+noun,verb+' '+noun


def capability_reply(server,goal,listing):
    names=listing.get('names') or []
    entries=[(t['name'],t.get('description') or '') for t in listing.get('tools',[])]
    entries.extend((n,'') for n in names)
    training=goal=='train a model'
    for name,desc in entries:
        label=name.lower().replace('_',' ').replace('-',' ')
        data=label+' '+desc.lower()
        if re.search(r'\b(?:unsupported|disabled|deprecated|read.only|cannot|does not|no training|status|cancel|stop|delete)\b',label) or re.search(r'(?i)\b(?:cannot|does not|unsupported|not supported|no training)\b',desc):continue
        if training:
            if not (re.search(r'\b(?:train(?:ing)?|fit)\b',data) and re.search(r'\b(?:models?|classification|training|validation|classifier|regression)\b',data)):continue
            if not (re.search(r'\b(?:train|fit)\b',label) or re.search(r'\b(?:start|run|launch|perform|supports?|for|available|allows?|create|train)\b',desc.lower())):continue
            return f'Yes, {server} offers model training. What would you like to predict, and which dataset should I use?'
        terms=goal.split()
        if terms[0] in label.split() and all(t.rstrip('s') in data for t in terms[1:]):
            return f'Yes, I found a tool in {server} that can {goal}. What should I use as input?'
    return f'I couldn’t confirm a tool to {goal} in {server} from the available descriptions. I haven’t started anything.'
