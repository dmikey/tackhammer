"""Local task hints. Only live schemas and the normal approval path permit execution."""
import json
import re

CREATE={'create','make','file','open','add','log','submit','raise'}
OBJECTS={'ticket':'issue','bug':'issue','issue':'issue','project':'project','task':'task',
         'page':'page','comment':'comment','document':'document','record':'record','event':'event'}
def words(text):
    return re.findall('[a-z0-9]+',re.sub('([a-z])([A-Z])',r'\1 \2',text).lower())

def creation(prompt):
    # Intent is scoped separately to either a named connection or a verified pane.
    tokens=words(prompt)
    if not tokens or re.search(r"\b(?:not|never|avoid|without|instead|pretend|don['’]t|shouldn['’]t|can['’]t|if|how|why|explain|example code|tutorial|script|function|source code|file named)\b|\.(?:py|md|js|ts|txt)\b",prompt,re.I):
        return None
    start=next((i for i,t in enumerate(tokens[:9]) if t in CREATE),None)
    if start is None or any(t not in {'please','can','could','would','will','you','now','then','also','and','next','just','go','ahead','let','s','ok','okay','yes'} for t in tokens[:start]):
        return None
    for i,t in enumerate(tokens[start+1:start+9],start+1):
        if t in ('file','code','folder','image','website','local','story','diagram','draft'):return None
        if t in OBJECTS:
            if tokens[start]=='open' and 'new' not in tokens[start:i]:return None
            if i+1<len(tokens) and tokens[i+1] in ('template','file','parser','tracker','app','mockup','form','manager','schema','example'):return None
            return OBJECTS[t]

def implicit_target(prompt,kind):
    # Do not infer the last tracker when another provider or a local artifact is named.
    before=[]
    for token in words(prompt):
        if OBJECTS.get(token)==kind:break
        if token in CREATE:
            before=[]
        else:
            before.append(token)
    allowed={'a','an','the','new','me','us','another','one','quick','test','sample','placeholder','dummy','synthetic','fictional','fake','there'}
    return set(before)<=allowed

def create_rank(name,kind):
    tokens=words(name)
    if not kind or not tokens or OBJECTS.get(tokens[-1].removesuffix('s'))!=kind:return 0
    if any(t in tokens for t in ('delete','remove','archive','close','list','get','search','update','bulk','batch')):return 0
    return 3 if 'create' in tokens else 2 if 'save' in tokens else 1 if 'add' in tokens else 0

def ranker(query):
    text=query.casefold()
    terms=set(words(query))-set('do the a to you can in of for and is this that me all with it new'.split())
    kind=creation(query)
    action=action_hint(query)
    terms.update(OBJECTS[t] for t in tuple(terms) if t in OBJECTS)
    def rank(name,description):
        exact=bool(re.search(r'(?<![\w.-])'+re.escape(name.casefold())+r'(?![\w.-])',text))
        label=set(words(name))
        common=len(label & terms)
        action_match=bool(action and any(ACTIONS.get(t)==action for t in label))
        return (exact,create_rank(name,kind),common+int(action_match),common,len(terms & set(words((description or '')[:400]))),len(name) if exact else 0)
    return rank

def sample_request(text):
    return bool(re.search(r'\b(?:place\s*holders?|dummy|synthetic|sample|fictional|fake)\b',text,re.I))

def draft(prompt,kind,tools,generate,ask,server,destination):
    """Compose sample prose only. Never generate a destination or an update ID."""
    candidates=[(create_rank(t['name'],kind),t) for t in tools]
    score=max((n for n,_ in candidates),default=0)
    matches=[t for n,t in candidates if n==score and n]
    if len(matches)!=1:return None
    tool=matches[0]
    schema=tool['schema']
    props=schema.get('properties',{})
    if not isinstance(props,dict) or 'title' not in props or not all(isinstance(v,dict) for v in props.values()):return None
    fields=[k for k in ('title','description') if k in props and props[k].get('type','string')=='string']
    if 'title' not in fields:return None
    # Some create-or-update APIs make the team conditional on absence of an ID.
    destinations=[k for k in props if k in ('team','teamId','team_id','project','projectId','project_id','workspace','workspaceId','workspace_id','folder','folderId','folder_id','parent') and
                  (k in schema.get('required',[]) or (kind=='issue' and k.lower().startswith('team')))]
    if set(schema.get('required',[]))-set(fields)-set(destinations):return None
    args={}
    for key in destinations:
        if props[key].get('type','string')!='string':return None
        answer=destination(key) or ask(f"Which {key} in {server} should receive the new {kind}? Enter its name or ID. You’ll review the draft before it’s created.",source='MCP · '+server)
        if not answer or not answer.strip():raise InterruptedError
        args[key]=answer.strip()
    if set(schema.get('required',[]))-set(fields)-set(args):return None
    raw=generate('Write fictional test content for a new '+kind+'. Return just a JSON object with these string fields: '+', '.join(fields)+'. Use a short specific title and a concise, realistic example. No links, mentions, personal information or real identifiers.',
                 prompt[:1400])
    prose=json.loads(raw)
    if not isinstance(prose,dict) or set(prose)!=set(fields):return None
    for k,v in prose.items():
        if not isinstance(v,str) or not v.strip() or len(v)>(140 if k=='title' else 900) or re.search(r'@|://|www\.|[\x00-\x09\x0b-\x1f]',v):return None
        args[k]=v.strip()
    return tool,args

# These action families only aid discovery. Schemas and approval still control calls.
FAMILIES={
    'read':'read inspect get fetch retrieve show view lookup check open describe summarize',
    'search':'find search query locate filter browse',
    'list':'list enumerate',
    'edit':'edit update set change modify rename assign move revise patch reschedule resolve close reopen',
    'create':'create make add schedule log save file post draft submit',
    'remove':'delete remove archive cancel',
    'send':'send publish share reply invite',
    'run':'execute run invoke call start launch',
}
ACTIONS={verb:name for name,verbs in FAMILIES.items() for verb in verbs.split()}

def action_hint(text):
    match=re.match(r"(?i)^(?:(?:can|could|would|will|you|please|now|also|then|and|next|okay|ok|just|use it to)[, ]+)*([a-z]+)\b",text.strip())
    return ACTIONS.get(match[1].lower()) if match else None

def refers_to_server(text,receipt):
    if not action_hint(text) or re.search(r'\b(?:files?|git|repository|terminal|browser|local|code|directory|folder|workspace|tools?|commands?)\b',text,re.I):
        return False
    if re.search(r'\b(?:in|on|via|from|through|using)\s+(?!(?:it|there|this|that|the same)\b)\w+',text,re.I):
        return False
    if re.search(r'\b(?:there|using it|through it|from it|that server|same integration)\b',text,re.I):
        return True
    if not receipt:return False
    if re.search(r'\b(?:it|that|this|same|latest|previous)\b',text,re.I):
        nouns={OBJECTS.get(w,w) for w in words(text)} & set(OBJECTS.values())
        return not nouns or any(k[:-3] in nouns for k in receipt if k.endswith('_id'))
    return False

def clarify(tool,missing,server,ask):
    """Ask for one public scalar, never credentials or arbitrary schema prose."""
    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,48}',missing):return None
    field=tool['schema'].get('properties',{}).get(missing,{})
    if not isinstance(field,dict):return None
    scalar=field.get('type')
    if scalar is None and isinstance(field.get('anyOf'),list):
        options=field['anyOf']
        nonnull=[o for o in options if isinstance(o,dict) and o.get('type')!='null']
        if len(nonnull)==1 and not field.get('writeOnly') and field.get('format')!='password':
            field={**field,**nonnull[0]}
            scalar=field.get('type')
    if isinstance(scalar,list):
        types=[t for t in scalar if t!='null']
        scalar=types[0] if len(types)==1 else None
    if scalar not in ('string','integer','number','boolean'):return None
    if field.get('writeOnly') or field.get('format')=='password':return None
    label=' '.join(words(missing))
    if label not in {'id','name','title','description','query','limit','start','end','date','time','status','priority','team','project','workspace','folder','page','text','body','message','summary','subject'}:
        from mcp_refs import field as reference_kind
        if not reference_kind(missing) or 'token' in label:return None
    values=field.get('enum',[])
    if not isinstance(values,list):return None
    options=[str(v) for v in values if isinstance(v,str) and 0<len(v)<=80][:6]
    if scalar=='boolean':options=['true','false']
    question=f"What {label} should I use in {server}?"
    for attempt in range(2):
        answer=ask(question,options,source='MCP · '+server)
        if not answer or not answer.strip():raise InterruptedError
        answer=answer.strip()
        if scalar=='string':
            if (not values or answer in values) and field.get('minLength',0)<=len(answer)<=field.get('maxLength',4096):
                return answer
        else:
            try:value=json.loads(answer)
            except ValueError:value=None
            if type(value) in {'boolean':(bool,),'integer':(int,),'number':(int,float)}[scalar] and (not values or value in values):
                return value
        question=f"That value didn’t fit the {label} field in {server}. Please try again."
    return None


def recover_text(prompt, pending, properties, generate):
    """One local extraction pass. No IDs, destinations, tool changes or actions."""
    fields=[key for key in pending if key in ('title','description','summary','body','subject','query','message','text')
            and properties.get(key,{}).get('type') in ('string',['string','null'],['null','string'])
            and not properties[key].get('writeOnly') and properties[key].get('format')!='password']
    if not fields:return {}
    try:
        result=json.loads(generate(
            'Repair an incomplete tool plan. Extract only explicitly specified values for '+', '.join(fields)+
            '. Copy exact spans of the user request. Omit absent or ambiguous fields. Return only a JSON object.',
            prompt[:1600],128))
    except (TypeError, ValueError):
        return {}
    if not isinstance(result,dict):return {}
    return {k:v for k,v in result.items() if k in fields and isinstance(v,str) and v.strip()
            and v==v.strip() and v in prompt and len(v)<=1024 and v.casefold()!=k.casefold()}


def check_creation(result,kind,args):
    """Check what the server actually acknowledged, without retrying a write."""
    if result.get('failed'):return None
    try:
        row=json.loads(result['output'])
    except (ValueError,TypeError,RecursionError):
        row=None
    for _ in range(4):
        if not isinstance(row,dict):break
        if row.get('error') or row.get('isError') or row.get('success') is False or row.get('ok') is False:
            return 'The server reported an error. Check the destination before retrying.'
        nested=next((row[k] for k in ('structuredContent',kind,'data','result') if isinstance(row.get(k),dict)),None)
        if nested is None:break
        row=nested
    if not isinstance(row,dict):row={}
    if 'title' in args and 'title' in row and row['title']!=args['title']:
        return 'The returned title differs from the draft. Check the item before retrying.'
    if not (row.get('identifier') or row.get('id') or (result.get('refs') or {}).get(kind+'_id')):
        return 'The server didn’t return an item ID. Check the destination before retrying.'


def has_payload(text,server,kind):
    """An action, provider and object alone aren't content for a new record."""
    structural=CREATE | {word for word,noun in OBJECTS.items() if noun==kind} | set(words(server))
    structural.update('a an the new another can could would will you please now me us in on with using through for there mcp title titled called named'.split())
    return bool(set(words(text))-structural or re.search(r'[^\x00-\x7f][^\x00-\x7f]',text))


def delegate_text(answer):
    return bool(re.fullmatch(
        r"(?i)\s*(?:(?:you|please|just|can you|could you)\s+)*(?:make (?:one|it|something|that|them) up|make up (?:one|something|a title|a description)|(?:write|generate|suggest|create|pick|choose|draft|invent|make|decide)(?: (?:one|it|something|them|a title|a description|the title|the description|yourself))?|use your (?:judgment|judgement|best judgment))(?: for me)?[.!? ]*",answer))


def compose_field(prompt,field,args,generate):
    context={k:v for k,v in args.items() if k in ('title','description','summary','subject') and not delegate_text(str(v))}
    goal=re.sub(r"(?i)^.*?\b(?:ticket|issue|task)\s+(?:that |to |for )?",'',prompt).strip() or prompt
    # A follow-up with no named subject must not invent an object or a customer.
    if not sample_request(prompt) and re.fullmatch(
        r"(?i)(?:(?:has|have|me|us|I|can|will|should|to|come|back|return|later|follow|up|and|remind|so)\s+)*(?:verify|recheck|double.check|validate)(?: (?:it|this|that|later|again))*[.!? ]*",goal):
        if field in ('title','subject'):
            return 'Follow up to verify the result'
        if not context or context.get('title')=='Follow up to verify the result':
            return 'Revisit the original request and compare the actual result with what was expected. Record what passed and flag any remaining gaps.'
    style=('Write one short imperative title for the work itself. Do not mention creating a ticket.' if field in ('title','subject')
           else 'Write two practical sentences describing what to do and how to tell it is done. Do not repeat the title.')
    raw=generate(style+' Plain text only. No invented dates, people, links or identifiers.',
                 json.dumps(dict(goal=goal[:1200],existing=context))[:2000])
    value=raw.strip().strip('"').strip()
    if (not value or len(value)>(140 if field in ('subject','title') else 900) or delegate_text(value)
        or re.search(r'@|://|www\.|[{}\x00-\x1f]',value) or value.casefold()==prompt.casefold() or any(value.casefold()==str(v).casefold() for v in context.values())):return None
    return value


def planning_request(text,server):
    if not re.search(r'\b(plan|outline|scope|break down|roadmap|backlog)\b',text,re.I):return False
    # An invariant about the product is not a negated publication request.
    directive=re.sub(r"(?i)\bwithout (?:changing|altering|modifying|losing) (?:any )?(?:existing|saved|previous|prior) (?:tasks|data|rows|files|records)\b","",text)
    if re.search(r"\b(not|never|without|avoid|don['’]t|do nothing|if|explain|how to|pretend|simulate)\b",directive,re.I):return False
    if re.search(r"(?i)\b(?:plan only|only plan|draft only|do not|cancel|skip|before|unless)\b",text):return False
    via=r'\b(?:use|using|via|through)\s+(?:the )?'+re.escape(server)+r'(?: MCP)?(?: tools?)?\s+(?:to |for )?(?:create|add|file|log|submit|post|open|save|publish)\b'
    if re.search(via,text,re.I) and re.search(r'\b(?:tasks|tickets|issues|work items|backlog)\b',text,re.I):return True
    return bool(re.search(r'\b(?:put|file|add|create|turn|post|send|save|log|publish|export)\b[^.!?\n]{0,100}\b(?:in|into|to|on)\s+'+re.escape(server)+r'(?![\w-]|\.\w)',text,re.I))


def work_goal(prompt,server):
    prompt=re.sub(r'(?i)(?:,?\s+(?:and |then )*)\b(?:use|using|via|through)\s+(?:the )?'+re.escape(server)+r'(?: MCP)?(?: tools?)?\s+(?:to |for )?(?:create|add|file|log|submit|post|open|save|publish)\s+(?:a series of |a set of |several |the )?(?:tickets|tasks|issues|work items)\b','',prompt)
    # Strip only routing clauses. Keep constraints on either side of the destination.
    return re.sub(r'(?i)\b(?:(?:and |then )*(?:put|file|add|create|turn|post|send|save|log|publish|export)\s+)(?:(?:the|those|these|it|them|all|work|test|tickets?|issues?|tasks?|items?|as|new|each|steps?)\s+){0,10}(?:in|into|to|on)\s+'+re.escape(server)+r'(?![\w-]|\.\w)', '', prompt).strip() or prompt


def valid_items(items):
    return (isinstance(items,list) and 2<=len(items)<=5 and all(isinstance(i,dict) and set(i)=={'title','description'}
            and all(isinstance(v,str) and v.strip() and len(v)<=(120 if k=='title' else 360)
                    and not re.search(r'@|://|[\x00-\x1f]',v) for k,v in i.items()) for i in items)
            and len({i['title'].strip().casefold() for i in items})==len(items))


def parse_items(raw):
    """Accept a single complete draft. Never extract partial JSON from prose."""
    if not isinstance(raw,str) or len(raw)>12000:
        return None
    fenced=re.fullmatch(r'\s*```(?:json)?\s*(.*?)\s*```\s*',raw,re.I|re.S)
    def unique(pairs):
        if len(dict(pairs))!=len(pairs):
            raise ValueError('Repeated draft field')
        return dict(pairs)
    text=(fenced.group(1) if fenced else raw).strip()
    if text.startswith('Title:'):
        lines=[line.strip() for line in text.splitlines() if line.strip()]
        if not 6<=len(lines)<=15 or len(lines)%3:
            return None
        items=[]
        for pos in range(0,len(lines),3):
            title,step,check=lines[pos:pos+3]
            if not all(line.startswith(key) and line[len(key):].strip() for line,key in
                       zip((title,step,check),('Title:','Step:','Check:'))):
                return None
            items.append(dict(title=title[6:].strip(),description=step[5:].strip()+' Acceptance criteria: '+check[6:].strip()))
        return items if valid_items(items) else None
    try:
        data=json.loads(text,object_pairs_hook=unique)
    except (ValueError,RecursionError):
        return None
    if isinstance(data,dict) and len(data)==1 and next(iter(data)) in ('items','tasks','issues'):
        data=next(iter(data.values()))
    if isinstance(data,list):
        for item in data:
            if isinstance(item,dict) and isinstance(item.get('description'),str):
                item['description']=re.sub(r'[\n\r\t]+',' ',item['description']).strip()
    return data if valid_items(data) else None


def tracker_plan(prompt,server,listing,destination,generate,ask,call,progress,confirmed=None,durable=None):
    """Create only reviewed items on one connection. Never replay a write."""
    candidates=[(t,k) for t in listing['tools'] for k in ('issue','task')
                if create_rank(t['name'],k) and {'title','description'}<=set(t['schema'].get('properties',{}))]
    if len(candidates)!=1:
        return f'I couldn’t identify a unique issue or task creation tool on {server}. Nothing was submitted.'
    tool,kind=candidates[0]
    schema=tool['schema']
    targets=[k for k in schema['properties'] if k in ('team','teamId','team_id','project','projectId','project_id','workspace','workspaceId','folder')
             and (k in schema.get('required',[]) or (kind=='issue' and k.startswith('team')))]
    if set(schema.get('required',[]))-{'title','description'}-set(targets):
        return 'This tracker needs more information to create items. Nothing was submitted.'
    progress('Planning work items and acceptance checks')
    goal=work_goal(prompt,server)
    items=[]
    for attempt in range(2):
        system=('Plan the smallest usable version. Give 3 distinct deliverable features in dependency order, or up to 5 if explicitly required. Exclude scoping paperwork and unsolicited accounts, authentication, billing and deployment. Use a specific sample input and its visible result in every check. Return only a JSON array of objects with title and description. Each description must include an implementation step, then "Acceptance criteria: " and a concrete example with expected output. Do not add timing requirements. Never create tasks about filing tickets. Keep each item under 40 words. No URLs, people, IDs or extra fields.') if not attempt else (
            'Plan three core user-facing features in dependency order. Omit unspecified integrations, accounts and infrastructure. For each output exactly three lines beginning '
            'Title: then Step: then Check: . Use a concise title, one implementation sentence and a concrete '
            'acceptance example containing an action and observable result. No JSON, numbering, introduction, '
            'extra fields, links, people, deadlines or ticket filing steps.')
        system+=(' If the user lists actions, allocate one item per action in order. Name the action and its object in every title. '
                 'Describe how the stored state changes. Show the same example record progressing through the steps. '
                 'Do not substitute validation policies, extra confirmation steps or design decisions for requested features.')
        raw=generate(system,goal[:1800])
        items=parse_items(raw)
        if items:break
        progress('Retrying with a smaller plan' if not attempt else 'Could not validate the plan format')
    else:return 'I couldn’t prepare a reliable work breakdown. No items were submitted.'
    from plan_review import improve, Incomplete
    try:
        items=improve(items,goal)
    except Incomplete as exc:
        return str(exc)+' No items were submitted.'
    plan='\n\n'.join(f"{n}. {i['title']}\n{i['description']}" for n,i in enumerate(items,1))
    if ask(f'Review this plan for {server} before submitting individual items.\n\n'+plan,
           ['Review items','Keep as draft'],source='Project plan',free=False)!='Review items':
        return 'Draft plan · Nothing submitted\n\n'+plan
    scope={}
    for key in targets:
        value=destination(key) or clarify(tool,key,server,ask)
        if not value:raise InterruptedError
        scope[key]=value
    if durable and set(scope)=={'team'}:
        return durable(tool,[dict(item,**scope) for item in items],goal)
    verified=[]
    records=[]
    seen=set()
    for n,item in enumerate(items,1):
        progress(f'Reviewing {kind} {n} of {len(items)}')
        args={**scope,**item}
        result=call(kind='call',name=tool['name'],digest=tool['digest'],arguments=args)
        if isinstance(result,str) or result.get('failed') or check_creation(result,kind,args):
            reason=result if isinstance(result,str) else 'The server didn’t confirm the requested item. Check it before retrying.'
            return '\n'.join(verified+[f'Stopped at item {n}. {reason}', 'Remaining plan, starting with the unconfirmed item:',plan[plan.index(str(n)+'. '+item['title']):]])
        try:record=json.loads(result['output'])
        except ValueError:record={}
        if not isinstance(record,dict):record={}
        ref=record.get('identifier') or record.get('id') or (result.get('refs') or {}).get(kind+'_id')
        if not ref:return '\n'.join(verified+[f'Stopped at item {n}. Check its ID before retrying.'])
        if str(ref) in seen or ('description' in record and record['description']!=item['description']):
            return '\n'.join(verified+[f'Stopped at item {n}. The returned ID repeated or the description differed. Check {ref} before retrying.',plan[plan.index(str(n)+'. '+item['title']):]])
        seen.add(str(ref))
        if confirmed is not None:confirmed.append(str(ref))
        records.append(record)
        verified.append(f"• {ref} · {item['title']}")
    from mcp_cards import present
    receipt={}
    raw=json.dumps(records,ensure_ascii=False)
    if len(raw)<=24000:
        present(receipt,server,'list_'+kind+'s',raw)
        if receipt.get('mcp_card'):return receipt
    return f'{server} confirmed {len(verified)} {kind}s.\n\n'+'\n'.join(verified)
