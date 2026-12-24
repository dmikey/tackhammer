"""Validate a model-proposed plan against explicit project actions and live receipts."""
import json
from pathlib import Path
import re
import sys
import time

import preview_state
from plan_review import Incomplete

PLANNER = ('Translate the local project request into ordered actions. '
           'Available labels: status (probe a server), create (write files), '
           'stop (terminate a preview), open (show the sidebar browser), '
           'start (launch a server). Output only the requested labels, '
           'separated by spaces, in execution order. Do not explain.')

# These are authority boundaries, not model-generated commands. Each argument
# comes from a user clause, never from model text or a previous tool result.
ACTIONS = {
    'server': 'start', 'preview-open': 'open', 'preview-status': 'status',
    '/stop-preview': 'stop', 'new-console': 'create', 'new-source': 'create',
}
SPLIT = re.compile(r'(?i)(?:[.!?]\s+|[;,]\s*|\s+(?:and\s+)?then\s+|\s+and\s+)(?:and\s+)?(?:then\s+)?(?=(?:please\s+)?(?:start|launch|run|open|show|view|check|verify|confirm|stop|shut|close)\b)')
OBJECT = r'(?:it|this|that|the (?:server|preview|app))'


def clauses(text):
    import project_agent
    # Do not interpret quoted output as an instruction to run a tool.
    text=text.strip()
    spans=[m.span() for m in re.finditer(r'"[^"\n]*"|“[^”\n]*”|‘[^’\n]*’|(?<!\w)\x27[^\x27\n]*\x27',text)]
    parts=[]
    start=0
    for match in SPLIT.finditer(text):
        if any(a<=match.start()<b for a,b in spans):continue
        parts.append(text[start:match.start()])
        start=match.end()
    parts.append(text[start:])
    if not 2<=len(parts)<=len(ACTIONS):return
    steps={}
    for part in parts:
        part=part.strip().rstrip('?.! ')
        plain=re.sub(r'^please\s+', '',part.lower())
        if re.fullmatch(r'(?:open|show|view) '+OBJECT+r'(?: (?:in|inside) (?:the |your |a )?(?:side |sidebar |web |built-in )?browser)?',plain):
            task='preview-open'
        elif re.fullmatch(r'(?:check|verify|confirm) (?:that )?'+OBJECT+r"(?: is|'s|’s)? (?:still )?(?:running|up|live|responding)|check (?:the )?(?:server |preview |its )?status",plain):
            task='preview-status'
        elif re.fullmatch(r'(?:stop|shut down) '+OBJECT+'|shut it down',plain):
            task='/stop-preview'
        elif re.fullmatch(r'(?:start|launch) it',plain):
            task='server'
        else:
            task=project_agent.intent(part)
        key=ACTIONS.get(task)
        if not key or key in steps:return
        steps[key]=(task,part)
    if 'start' not in steps and 'open' not in steps:return
    return steps


def sidebar(url):
    print(json.dumps({'observe':'PREVIEW '+url}),file=sys.__stdout__,flush=True)
    return json.loads(sys.stdin.readline()).get('snapshot')


def execute(request, classify, dispatch, report, *, observe=sidebar, sleep=time.sleep):
    if (request.get('operation')!='chat' or not request.get('_interactive')
            or not request.get('preview_bridge') or not request.get('network_allowed')
            or request.get('mode')=='Literal' or not request.get('session_id')
            or request.get('permissions') not in ('Auto','Ask first')
            or any(request.get(k) for k in ('relative','pending_tool','timer_candidate','scheduled_delivery',
                                            'image_notes','pdf_pages','attachments'))):return
    text=request['instruction']
    if len(text)>1200:return
    if not SPLIT.search(text):
        # Explicit local preview controls already have an exact grammar. Keep
        # the same project executor, scope checks and approval path.
        if request.get('root') and not text.lstrip().startswith(('@','$')):
            import project_agent
            action=project_agent.intent(text)
            if action=='server':
                return dispatch(dict(request),action)
        return
    if re.search(r"(?i)\b(?:not|no|never|don['’]t|without|skip|only|unless|if|instead|pretend|explain|simulate|plan|example|how|why|or|before|except|draft)\b|[|$`\n]",text):return
    steps=clauses(text)
    if not steps:return
    local=dict(request)
    result=dict(route='Project agent',verified=False)
    def blocked(reason):
        return dict(result,answer=reason,verified=False)
    report('Planning local project actions')
    try:
        proposal=classify(PLANNER,text,48).strip().lower()
        order=re.findall(r'[a-z]+',proposal)
        if len(order)!=len(steps) or set(order)!=set(steps):
            report('Rechecking the plan against the requested actions')
            revision=('Order the approved action labels to satisfy the request. Use each exactly once. '
                      'Return only space-separated labels, no explanation. Approved labels: '+', '.join(sorted(steps)))
            order=re.findall(r'[a-z]+',classify(revision,text,40).lower())
    except (ValueError,RuntimeError,OSError,ImportError):
        return blocked('The local planner was unavailable. Nothing ran.')
    if len(order)!=len(steps) or set(order)!=set(steps):
        return blocked('I couldn’t match the plan to the requested project actions. Nothing ran.')
    if ('create' in steps and order[0]!='create' or 'stop' in steps and order[-1]!='stop'
            or 'start' in steps and order.index('start')!=int('create' in steps)):
        return blocked('The proposed order would act on the wrong preview. Nothing ran.')
    report('Local model plan · '+' → '.join(order))
    import site_preview
    server=preview_state.owned(local)
    if site_preview._current and not server:
        return blocked('Another preview is active. Stop it in its original chat first.')
    if server and 'create' in steps and not (steps['create'][0]=='new-console' and preview_state.private_root(local)):return blocked('Stop the existing preview before creating another app here.')
    if not server and 'start' not in steps:return blocked('There is no active preview in this chat.')
    notes=[]
    prior=server
    url=None
    expected=None
    try:
        for key in order:
            task,part=steps[key]
            if key in ('open','status','stop') and (not server or preview_state.owned(local) is not server):
                return blocked('The preview is no longer active in this chat. I stopped the plan.')
            if key=='status' and url:
                report('Checking that the same preview stays available')
                sleep(3)
                if preview_state.owned(local) is not server:return blocked('The preview stopped before verification.')
            if key=='start' and url:
                # Some creation tools already return a live preview.
                if preview_state.owned(local) is not server or not preview_state.probe(server):
                    return blocked('The newly created preview stopped responding.')
                continue
            reply=dispatch(dict(local,instruction=part),task)
            if not reply or not reply.get('verified'):
                return dict(result,**(reply or {'answer':'I could not verify the project action.'}))
            if key=='create':
                for field in ('created','outputs'):
                    if field in reply:result[field]=reply[field]
                if not local.get('root'):
                    local['root']=str(Path.home()/'Library/Application Support/Tackhammer/Sandboxes'/local['session_id'])
                expected=reply.get('_console_output')
                notes.append('Reused the existing project.' if reply.get('_reused') else 'Created and verified the project.')
                if reply.get('_reused') and server and preview_state.probe(server):
                    url=server.project_url
                    notes.append('The existing preview is responding.')
            if key in ('create','start') and reply.get('preview_url'):
                server=preview_state.owned(local)
                url=reply['preview_url']
                if not server or server.project_url!=url:return blocked('Could not confirm ownership of the preview.')
                notes.append('Started a temporary server for the console output.' if expected is not None
                             else 'Started the preview.')
            if key=='open':
                url=reply.get('preview_url')
                if not url or url!=server.project_url:
                    return blocked('The preview address changed before the browser opened.')
                visible=observe(url)
                if not visible or (expected is not None and visible.strip()!=expected.strip()):
                    return blocked('The server responded, but I could not verify the page in the sidebar.')
                report('Verified a visible page in the sidebar')
                notes.append('Opened the page in the sidebar.')
            if key=='status':
                notes.append('The same server was still responding (HTTP 200).' if url and 'HTTP 200' in reply['answer'] else reply['answer'])
            if key=='stop':
                if server.fileno()!=-1:return blocked('The preview listener is still open.')
                url=None
                notes.append('Stopped the preview and verified the listener closed.')
        if url and 'open' not in steps:result['preview_url']=url
        return dict(result,verified=True,answer=' '.join(notes))
    except (OSError,RuntimeError,ValueError,Incomplete) as exc:
        return blocked('The project workflow stopped. '+str(exc)[:300])
    finally:
        # Even if the UI closes mid-check, honor a requested shutdown for a
        # server created here. Never touch a pre-existing or replacement preview.
        if ('stop' in steps and prior is None and server is not None
                and preview_state.owned(local) is server and server.fileno()!=-1):
            site_preview.stop(expected=server)
