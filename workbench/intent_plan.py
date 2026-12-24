"""Thread-local goal resolution before routing. Predictions never grant authority."""
import json
import re
from dataclasses import dataclass

BOUNDARY = re.compile(r"(?i)\b(?:not|no|never|stop|cancel|skip|instead|without|don['’]t|only|draft|pretend|simulate|if|unless|wait|pause|before|avoid|how|why|example|explain)\b|[`\n\"]")
CONTINUE = re.compile(r"(?i)(?:(?:yes|ok(?:ay)?|sure|please)[, !.]+)*(?:let['’]?s go|go ahead|go for it|proceed|continue|do (?:it|that|them|them all|all of (?:it|them))(?: for me)?|carry on|resume|finish (?:it|them))[.! ]*")


@dataclass(frozen=True)
class Goal:
    text: str
    server: str
    stage: str
    evidence: str


def mentioned(text, names):
    return [n for n in names if n and re.search(r'(?i)(?<![\w.-])'+re.escape(n)+r'(?![\w-]|\.\w)', text)]


def resolve(request, classify, report):
    """Use original user text only. No replays after any attempted effect."""
    text=request['instruction'].strip()
    if not request.get('_interactive') or text.startswith('/') or any(request.get(k) for k in (
            'pending_tool','scheduled_delivery','timer_candidate','relative','pdf_pages','image_notes')):
        return
    names=request.get('mcp_servers') or []
    if not names or not text or BOUNDARY.search(text):return
    refs=request.get('mcp_refs') or []
    active=request.get('mcp_context')
    keys=request.get('mcp_keys') or []
    if (active and len(keys)==len(names) and keys.count(active)==1 and refs
            and refs[-1].get('server')==active and refs[-1].get('workflow')=='batch'
            and refs[-1].get('thread')==request.get('session_id')
            and (request.get('history') or [{}])[-1].get('response_state')=='waiting'
            and re.fullmatch(r'(?i)(?:please )?(?:resume|continue|finish) (?:the |that |this )?(?:saved |remaining |interrupted )?(?:plan|batch|tickets|issues|tasks)[. !]*',text)):
        return Goal(text,names[keys.index(active)],'monitor','Reconcile confirmed items before resuming the saved plan')
    # Resume from the persisted job handle only. A discovery interlude can
    # interrupt a wait, but an unrelated thread or terminal receipt closes it.
    history=request.get('history') or []
    direct_resume=re.fullmatch(r'(?i)(?:please )?(?:resume|continue|check on|pick up)(?: monitoring)? (?:the |my |that |this )?(?:interrupted |previous |saved )?(?:job|run|session|operation)[?.! ]*',text)
    previous=history[-1] if history else {}
    if direct_resume:
        for previous in reversed(history[-4:]):
            if previous.get('response_state')!='discovered' or previous.get('origin_chat'):
                break
    if (active and len(keys)==len(names) and keys.count(active)==1 and refs
            and refs[-1].get('server')==active and refs[-1].get('workflow') in ('monitor','metrics')
            and (not refs[-1].get('thread') or refs[-1]['thread']==request.get('session_id'))
            and not previous.get('origin_chat') and not previous.get('timer_setup')
            and previous.get('response_state')=='waiting'
            and (direct_resume or CONTINUE.fullmatch(text) or re.fullmatch(r'(?i)(?:check|monitor|poll|track)(?: the| that| this| its)?(?: run| job| session)?(?: status)?[?.! ]*',text))):
        return Goal(text,names[keys.index(active)],'monitor','Read the existing job without submitting another')
    from mcp_plan import planning_request
    current=mentioned(text,names)
    if len(current)>1:return
    if current and planning_request(text,current[0]):
        return Goal(text,current[0],'plan','Review the plan and confirm each returned item ID')
    # A discovery interlude can leave an earlier directive unresolved. Never
    # recover an attempted, partial, denied or completed operation from prose.
    prior=[]
    for turn in reversed((request.get('history') or [])[-5:]):
        if (turn.get('origin_chat') or turn.get('timer_setup') or turn.get('outcome')=='needs-work'
                or turn.get('response_state') not in (None,'conversation','discovered')
                or turn.get('observation') or turn.get('source_paths')):break
        value=(turn.get('user') or '').strip()
        if len(value)>=1200 or not value or BOUNDARY.search(value):break
        targets=mentioned(value,names)
        if len(targets)>1:break
        if targets and planning_request(value,targets[0]):
            server=targets[0]
            if current and current!=targets:return
            if any(mentioned(x,names) not in ([],targets) for x in prior):return
            keys=request.get('mcp_keys') or []
            if len(keys)!=len(names) or not keys[names.index(server)]:return
            if request.get('mcp_context') not in (None,keys[names.index(server)]):return
            if '?' in text or len(text)>180:return
            if classify is None:return
            report('Checking whether the earlier goal is still active')
            verdict=classify('Classify the latest user message in context. RESUME continues the same unfinished task or selects its integration. QUESTION asks about capability. CHANGE modifies scope or starts another task. STOP cancels. Reply with one label only.',
                json.dumps(dict(goal=value,intervening=prior[::-1],latest=text)),8).strip().upper().rstrip('.')
            if verdict!='RESUME':return
            # Only the reviewed draft path can resume. No historic tool call is replayed.
            return Goal(value,server,'resume','Review a fresh draft before any submissions')
        if not (CONTINUE.fullmatch(value) or (targets and turn.get('response_state')=='discovered')):break
        prior.append(value)
    if current and classify and len(text.split())>6 and len(text)<=1200 and not text.endswith('?'):
        report('Checking the goal and expected result')
        label=classify('Choose one label. BACKLOG means plan work AND submit several tasks to a tracker. ACTION means perform work with a connected tool. DISCUSS means advice, planning only or a capability question. Return only the label.',text[:1200],8).strip().upper().rstrip('.')
        if label=='BACKLOG':
            return Goal(text,current[0],'draft','Review the proposed items before any writes')
        if label=='ACTION':
            return Goal(text,current[0],'action','Check the tool response against the request')


def evidence_plan(parts, classify, report):
    """The model may select stricter completion checks, never new actions."""
    conservative=['effect']*len(parts)
    if not classify:return conservative
    system=('Classify each numbered user instruction by the evidence needed. '
            'read = retrieve data, monitor = wait for a job to finish, effect = change or execute something. '
            'Return one lowercase word per instruction in order, separated by spaces. No explanation.')
    content='\n'.join(f'{i}. {s[:500]}' for i,s in enumerate(parts,1))
    for _ in range(2):
        try:
            tags=classify(system,content,48).strip().lower().split()
        except (ValueError,RuntimeError,ImportError,OSError):
            break
        if len(tags)==len(parts) and set(tags)<= {'read','monitor','effect'}:
            report('Workflow · Qwen planned checks · '+' → '.join(tags))
            return tags
        system+=' Repair the format. Return exactly '+str(len(parts))+' labels.'
    return conservative


def read_evidence(step):
    if step.get('response_state')!='observed':return False
    if step.get('route')=='MCP':return step.get('_read_confirmed') is True
    return bool(step.get('observation') or step.get('sources'))


def run_steps(request, dispatch, report, classify=None):
    """Serial explicit actions. Handoff uses typed results, never generated instructions."""
    text=request.get('instruction') or ''
    if (request.get('operation') not in ('chat','side') or not request.get('_interactive')
            or request.get('mode')=='Literal' or BOUNDARY.search(text)
            or any(request.get(k) for k in ('timer_candidate','scheduled_delivery','pending_tool',
                                              'relative','image_notes','pdf_pages','attachments'))):
        return dispatch(request)
    action=r'(?:please )?(?:run|check|start|open|verify|inspect|list|fetch|search|review|show|test|compare|monitor|poll|read|find|get|look up|query|summarize|create|generate|build|render|analyze|export|download|capture|retrieve|validate|measure|scan|calculate|compute|train|evaluate)\b'
    body=re.sub(r'(?i)^(?:can|could|would) you (?:please )?', '',text.strip().rstrip('?'))
    # Coordinated verbs under a product requirement describe the program,
    # not additional tool calls. Keep the complete requirement in its brief.
    if re.search(r'(?i)\b(?:build|create|write|implement|develop|make)\b',body) and re.search(
            r'(?i)\b(?:should|must|needs to|has to|will)\s+[^.;!?]+?\s+and\s+'+action,body):
        return dispatch(request)
    parts=re.split(r'(?i)(?:,?\s+(?:and\s+)?then\s+|(?:[.;]\s+|,?\s+and\s+)(?='+action+r'))',body)
    if (len(parts)==1 or any(not s.strip() for s in parts)
            or re.search(r"[;|{}<>$?'“”‘’]|\b(?:or|except|but|assuming|provided|after|until|whether|rather|otherwise|once)\b",body,re.I)
            or text.strip().startswith('/')):
        return dispatch(request)
    # Keep a single provider's discovery, code generation and sample checks together.
    from kody_mcp import wants_sample
    from kody_package import requested as private_package
    providers=mentioned(body,request.get('mcp_servers') or [])
    if len(providers)==1 and re.search(r'(?i)\bkody\b',body) and (wants_sample(body) or private_package(body)):
        return dispatch(request)
    # Keep monitoring and verification inside the submission's own lifecycle.
    from findings import target
    handoff=target(request,parts[-1])
    if handoff and not re.match(r'(?i)^(train|fit|fine-tune)\b',parts[0]):
        # A separate output destination is authorized only by an explicit final step.
        sources=mentioned(parts[0],request.get('mcp_servers',[]))
        if len(sources)!=1 or not re.match('(?i)^(?:call|use)\\b|'+action,parts[0]):handoff=None
        else:handoff['report_kind']='job'
    if handoff and all(re.fullmatch(r'(?i)(?:monitor|verify|check) (?:it|the (?:held-out )?(?:results|run|metrics))',p) for p in parts[1:-1]):
        evidence_plan(parts,classify,report)
        return dispatch(dict(request,instruction=parts[0],_handoff=handoff))
    if len(parts)>5 or len(set(s.casefold() for s in parts))!=len(parts):
        return dict(route='Plan',_receipt='waiting',answer='Please narrow the sequence to five distinct steps or fewer. Nothing ran.')
    if not all(re.match('(?i)^'+action,s) for s in parts):
        # A new provider may expose operations whose verbs we have never seen.
        # Preserve exact user spans. The judge cannot add tools or arguments.
        names=request.get('mcp_servers') or []
        if (not classify or len(body)>1800 or
                not all(len(mentioned(s,names))==1 for s in parts)):
            return dispatch(request)
        try:
            choice=classify('Are all fragments independent direct user commands in order? '
                'For descriptions, embedded content, conditions, ambiguity or examples answer KEEP. '
                'Otherwise answer SPLIT. Output one word.',json.dumps(parts),12)
        except (ValueError,RuntimeError,ImportError,OSError):
            return dispatch(request)
        if choice.strip()!='SPLIT':return dispatch(request)
    checks=evidence_plan(parts,classify,report)
    local=dict(request)
    answers=[]
    carried={}
    for i,part in enumerate(parts,1):
        report(f'Step {i} of {len(parts)} · checking the requested outcome')
        local['instruction']=part
        result=dispatch(dict(local,_workflow_check=checks[i-1]))
        if not isinstance(result,dict):return result
        from response_loop import Plan
        step=Plan.begin(local,report).finish(result,report)
        if checks[i-1]=='read' and read_evidence(step):
            result=dict(result,_receipt='verified')
            step['response_state']='verified'
        answers.append(step.get('answer') or step.get('error') or step.get('response_state',''))
        for key in ('preview_url','created','mcp_receipt','mcp_context','mcp_card','sources','chart','outputs'):
            if result.get(key):carried[key]=result[key]
        if step.get('response_state')!='verified':
            if i<len(parts):
                answers.append(f'Stopped at step {i}. I need confirmation of its result before continuing.')
                if step.get('response_state') not in ('failed','stopped'):result=dict(result,_receipt='waiting')
            break
        report(f'Workflow · verified step {i}')
        if result.get('mcp_receipt'):
            local['mcp_refs']=[*(local.get('mcp_refs') or []),result['mcp_receipt']][-32:]
        if result.get('mcp_context'):local['mcp_context']=result['mcp_context']
        local['history']=[*(local.get('history') or []),dict(user=part,assistant='Verified tool result' if result.get('route')=='MCP' else answers[-1][:900],response_state='verified')][-32:]
    combined=dict({**carried,**result},answer='\n\n'.join(answers))
    combined.pop('_read_confirmed',None)
    # A single card replaces the whole message in the native transcript.
    if len(answers)>1:combined.pop('mcp_card',None)
    if (combined.get('mcp_receipt') and combined.get('mcp_context') and
            combined['mcp_receipt'].get('server')!=combined['mcp_context']):
        combined.pop('mcp_receipt')
    if step.get('response_state')=='verified':
        combined.update(verified=True,_receipt='verified')
    return combined


def ticket_recall(request):
    """Read saved creation receipts only. A request for IDs never implies a write."""
    text=request.get('instruction','').strip()
    if (not request.get('_interactive') or request.get('operation') not in ('chat','side')
            or any(request.get(k) for k in ('scheduled_delivery','pending_tool','relative','timer_candidate','image_notes','pdf_pages','handoffs'))
            or not re.match(r'(?i)^(?:(?:can|could|would) you |please )?(?:provide|list|show|give|what (?:are|is|were)|which)\b',text)
            or not re.search(r'(?i)\b(?:ticket|issue|task)s? (?:ids?|numbers?)\b',text)
            or re.search(r'(?i)\b(?:create|delete|send|change|assign|update|close|move|search|fetch|query|open)\b',text)):
        return
    names=request.get('mcp_servers') or []
    keys=request.get('mcp_keys') or []
    if not names or len(keys)!=len(names):return
    targets=mentioned(text,names)
    if not targets:
        for turn in reversed((request.get('history') or [])[-8:]):
            if turn.get('origin_chat') or turn.get('timer_setup'):break
            targets=mentioned(turn.get('user',''),names)
            if targets:break
    active=request.get('mcp_context')
    if not targets and keys.count(active)==1:targets=[names[keys.index(active)]]
    if len(targets)!=1 or names.count(targets[0])!=1:return
    server=targets[0]
    key=keys[names.index(server)]
    if not key or keys.count(key)!=1:return
    rows=[]
    # Only the immediately active connection may identify a submitted batch.
    # A new plan on the same service must not inherit an earlier ticket.
    history=request.get('history') or []
    refs=request.get('mcp_refs') or []
    if active!=key or not history or history[-1].get('response_state') not in ('observed','verified','waiting'):
        refs=[]
    for record in refs[-1:]:
        if record.get('server')!=key or record.get('workflow')!='created_items':continue
        for i in range(1,13):
            identifier=record.get('item_'+str(i))
            if not identifier:break
            if re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,159}',identifier):rows.append(identifier)
        break
    if rows:
        answer=f'The latest confirmed {server} submission in this chat returned these IDs.\n\n'+'\n'.join(f'{i}. {v}' for i,v in enumerate(rows,1))
    else:
        answer=f'I don’t have a confirmed {server} ticket ID for this plan in this chat. I can look up existing tickets by project or prepare the plan for review before creating anything.'
    return dict(route='MCP',mcp_context=key,answer=answer,_receipt='returned' if rows else 'waiting')
