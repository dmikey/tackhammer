"""One response boundary for worker operations. No commands or permissions come from the advisor."""
from dataclasses import dataclass
import re

LABELS=('COUNT','LIST','BRIEF','DETAIL','NEXT')
GOALS={
    'artifact':'Review the draft → check the saved file',
    'bash':'Check how the command finishes → review its output',
    'table':'Check the computed values and any requested chart',
    'browser':'Open the page → check what loaded',
    'web':'Read the sources → check which claims they support',
    'lookup':'Check the source of the answer',
    'apply':'Compare the proposed edit with the saved changes',
    'verify':'Report the check result and any remaining failures',
    'botRun':'Check the bot result against the approved routine',
    'mcp':'Check the connection → verify what the tool returns',
    'recording':'Check transcript availability',
    'preview':'Distinguish a proposed edit from a verified change',
}
CLAIM=re.compile(r"(?i)^(?:done[.!,: ]+|sure[,! ]+)?(?:i(?:['’]ve| have)? (?:just |successfully )?(?:sent|deployed|scheduled|installed|launched|started|opened|saved|ran|committed|uploaded|published|deleted|created (?:the |a )?(?:file|ticket|issue|server|reminder))\b|(?:your |the )?(?:server|app|service|preview) is (?:now )?(?:running|live|online)\b|(?:all )?tests (?:have )?passed\b)")
ACTION=re.compile(r"(?i)^(?:(?:please |(?:can|could|would|will) you |you |go ahead and )+)?(?:run|start|execute|open|schedule|send|publish|install|deploy|save|commit|upload|delete|create|launch|restart|stop)\b")


def question(text):
    return 'Choose reply focus: COUNT LIST BRIEF DETAIL NEXT.\nRequest: '+text[:350]


def score(model,tok,questions):
    import mlx.core as mx
    from inference.collect import encode
    tokens=[tok.encode(s,add_special_tokens=False)[0] for s in LABELS]
    if len(set(tokens))!=len(tokens) or model.model_type!='qwen3' or not model.args.tie_word_embeddings:
        raise ValueError('Incompatible response model')
    rows=[encode(tok,q) for q in questions]
    width=max(map(len,rows))
    if width>512 or len(rows)>8:raise ValueError('Response budget exceeded')
    ids=mx.array([row+[0]*(width-len(row)) for row in rows])
    hidden=model.model(ids)[mx.arange(len(rows)),mx.array([len(row)-1 for row in rows])]
    probs=mx.softmax((hidden@model.model.embed_tokens(mx.array(tokens)).T).astype(mx.float32),axis=-1).tolist()
    return [(LABELS[p.index(max(p))],max(p)) for p in probs]


def advise(text,loader,home):
    from adapter_bundle import SPECIALISTS,location,digest
    key='response'
    folder=home/location(key)
    if [digest(folder/f) for f in ('adapters.safetensors','adapter_config.json')]!=SPECIALISTS[key]:
        raise ValueError('Unverified advisor')
    model,tok=loader(True,adapter=key)
    return score(model,tok,[question(text)])[0]


@dataclass(frozen=True)
class Plan:
    operation:str
    prompt:str
    objective:str
    previous:str

    @classmethod
    def begin(cls,request,report):
        op=request.get('operation') or 'preview'
        text=(request.get('instruction') or '').strip()
        last=(request.get('history') or [{}])[-1]
        prior=last.get('response_state','') if isinstance(last,dict) else ''
        goal=GOALS.get(op,'Check the requested outcome against the returned evidence')
        if request.get('pending_tool'):goal='Pick up the pending request → check the result'
        elif op in ('chat','side') and ACTION.match(text):
            goal='Check what’s needed → verify the result'
        if op in GOALS or ACTION.match(text):report('Plan · '+goal)
        return cls(op,text,goal,prior)

    def finish(self,result,report,advisor=None):
        if not isinstance(result,dict):return result
        r=dict(result)
        answer=r.get('answer') or ''
        if not isinstance(answer,str):return result
        route=r.get('route') or ''
        receipt=r.pop('_receipt',None)
        if r.get('error') or r.get('verified') is False or receipt=='failed':state='failed'
        elif route in ('Stopped','Redirected') or receipt=='cancelled':state='stopped'
        elif receipt=='waiting' or any(r.get(k) for k in ('pending_tool','need_project','web_query','browser_goal','timer_reviewed')):state='waiting'
        elif self.operation=='bash' and (match:=re.match(r'^Exit (-?\d+)\b',answer)):
            state='verified' if int(match[1])==0 else 'failed'
        elif r.get('verified') is True or receipt=='verified':state='verified'
        elif r.get('patch') or r.get('candidate') or r.get('email_draft') or r.get('artifact') or r.get('bot_plan'):state='proposed'
        elif receipt=='discovered':state='discovered'
        elif receipt=='returned' or any(r.get(k) for k in ('mcp_card','mcp_receipt','chart','generated_png','created','outputs','preview_url','observation','validation','links','sources')):state='observed'
        elif route=='MCP':state='unconfirmed'
        else:state='conversation'
        if state=='conversation' and self.operation in ('chat','side','localConversation','revise') and (
                CLAIM.match(answer.strip()) or (ACTION.match(self.prompt) and self.prompt.casefold().rstrip('?.!')==answer.strip().casefold().rstrip('?.!'))):
            state='unconfirmed'
            r['answer']=('The previous attempt failed. ' if self.previous=='failed' else '')+'I don’t have a tool result confirming that action.'
        if state=='conversation' and self.operation in ('chat','side') and not route.startswith(('Browser','Google')):
            from action_judge import review
            if review(self.prompt,answer):
                report('Checking for evidence of the requested action')
                state='unconfirmed'
                r['answer']='I have no tool result confirming this action.'
        if state=='conversation' and self.operation in GOALS:state='unconfirmed'
        if state=='conversation':return r
        r['response_state']=state
        focus='default'
        if advisor and state in ('observed','verified','failed') and self.prompt and not r.get('error'):
            try:
                label,confidence=advisor(self.prompt)
                if confidence>=.90 and label in LABELS:focus=label
                report('Response LoRA · '+focus.lower())
            except (ImportError,ValueError,KeyError,OSError,RuntimeError,IndexError):
                report('Using the standard response format')
        r['response_focus']=focus
        if route=='MCP' and receipt=='returned' and not r.get('mcp_card') and not re.search(r'(?i)\b(?:json|raw)\b',self.prompt):
            from tool_reply import summarize
            r['answer']=summarize(answer,focus)
        if route=='MCP' and not r.get('mcp_card') and not r.get('pending_tool'):
            from mcp_cards import looks_structured,render
            text=r.get('answer','')
            if (looks_structured(text) and not re.search(r'(?i)\b(?:raw json|as json|show (?:me )?(?:the )?json)\b',self.prompt)
                    and '\x60\x60\x60javascript' not in text):
                render(r,'MCP','result',text,failed=state=='failed')
        if state=='verified' and r.get('preview_url') and focus=='BRIEF' and not r.get('created') and 'HTTP 200' in answer:
            r['answer']='The preview is responding with HTTP 200.'
        if state=='failed' and focus=='NEXT' and r.get('retry_paths') and not r.get('error'):
            r['answer']=answer+'\n\nThe next step is to inspect the failing paths and repeat the check.'
        if not r.get('observation'):report('Response · '+state)
        return r
