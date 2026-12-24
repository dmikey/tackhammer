"""Carry a requested tracker handoff across a job restart. No raw provider output."""
import re
from intent_plan import mentioned
from mcp_plan import creation, create_rank


def target(request,text):
    names=request.get('mcp_servers',[])
    keys=request.get('mcp_keys',[])
    matches=mentioned(text,names)
    if len(matches)!=1 or len(names)!=len(keys) or not request.get('session_id'):return
    name=matches[0]
    kind=creation(text)
    if kind not in ('issue','task') or not re.fullmatch(
            r'(?i)(?:please )?(?:create|file|make|open) (?:a |an |one )?(?:new )?(?:'+re.escape(name)+
            r' )?(?:ticket|issue|task)(?: (?:in|on|using) '+re.escape(name)+
            r')? (?:with|for|summarizing|containing) (?:the |these |those |my |its )?(?:findings|results|metrics|report)[.!]?',text):return
    index=names.index(name)
    if not keys[index] or keys.count(keys[index])!=1:return
    return dict(thread=request['session_id'],destination=keys[index],directive=text)


def ticket_title(record):
    target=record['target'].replace('_',' ')
    if record.get('report_kind')=='job':return 'Review results from '+target
    suffix=' on synthetic data' if record.get('synthetic')=='yes' else ''
    return f'Validate predictions for {target}{suffix} before deployment'


def publish(request,record,out,exchange,progress):
    from goal_runner import batch
    from mcp_destinations import resolve,Unresolved
    from questions import ask
    if not record.get('directive') or out.get('_receipt')!='verified' or not out.get('verified'):return out
    def pause(why):
        return dict(out,verified=None,_receipt='waiting',answer=out['answer']+' '+why)
    text=record['directive']
    contract=target(request,text)
    if (not contract or any(record.get(k)!=v for k,v in contract.items())
            or request.get('network_allowed') is not True or request.get('permissions') not in ('Ask first','Auto')
            or not request.get('_interactive') or request.get('scheduled_delivery')):
        return pause('The destination or permissions changed. No ticket was sent.')
    i=request['mcp_keys'].index(contract['destination'])
    destination=resolve_ticket(request,record,exchange,progress,ask)
    if not destination:return pause('I could not confirm a unique team and creation tool. No ticket was sent.')
    tool,team=destination
    label=record.get('target','')
    if not re.fullmatch(r'[A-Za-z0-9_.-]{1,64}',label):return pause('Missing verified target. No ticket was sent.')
    item=dict(team=team,title=ticket_title(record),
              description=f'Prediction target — {label}\n\n'+out['answer']+
              '\n\nAcceptance criteria — score new examples against the same baseline, review false positives and missed cases, and document whether the model is ready.')
    if record.get('report_kind')=='job':
        note=out.get('_saved_summary')
        if not note or note!=out.get('answer') or re.search(r'(?i)https?://|@|[<>]|Tackhammer ref:',note):
            return pause('I could not confirm a shareable saved summary. No ticket was sent.')
        item['description']=f'Verified job result — {label}\n\n'+note
    def reviewed(index,**plan):
        if (index==i and plan.get('name')==tool['name'] and plan.get('kind')=='call'
                and exchange is __import__('agent_mcp').exchange):
            plan['verifiedFindings']=True
        return exchange(index,**plan)
    reviewed.checkpoint=getattr(exchange,'checkpoint',None)
    result=batch(request,i,reviewed,progress,tool,[item],text)
    result['answer']=out['answer']+'\n\n'+result['answer']
    return result


def resolve_ticket(request,record,exchange,progress,ask):
    from mcp_destinations import resolve,Unresolved
    text=record['directive']
    i=request['mcp_keys'].index(record['destination'])
    kind=creation(text)
    progress('Checking the destination and the tracker creation schema')
    listing=exchange(i,kind='discover',query=text+' create '+kind)
    tools=[t for t in listing.get('tools',[]) if create_rank(t['name'],kind)
           and {'title','team','description'}<=set(t.get('schema',{}).get('properties',{}))
           and set(t['schema'].get('required',[]))<={'title','team','description'}] if isinstance(listing,dict) else []
    if len(tools)!=1:return
    def choose(question,options,**kwargs):
        if len(options)==1:return options[0]
        return ask(question,options,**kwargs)
    try:
        team=resolve('team',listing,lambda **kw:exchange(i,**kw),choose,request['mcp_servers'][i])
    except (Unresolved,InterruptedError):team=None
    if not team:return
    return tools[0],team


def preflight(request,record,exchange,progress):
    from dataset_context import timing_facts
    import agent_mcp
    if exchange is not agent_mcp.exchange or request.get('permissions')!='Auto':return
    if not record.get('thread') or record['thread']!=request.get('session_id'):return
    destination=resolve_ticket(request,record,exchange,progress,lambda *a,**kw:None)
    if not destination:return
    tool,team=destination
    return dict(destination=record['destination'],team=team,writer=tool['name'],
                title=ticket_title(record),
                timing=timing_facts(record) or '',digests={'writer':tool['digest']})
