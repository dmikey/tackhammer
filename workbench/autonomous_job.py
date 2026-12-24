"""Bounded, receipt-driven jobs. Only a reviewed start can create a remote effect."""
import json
import math
import re
import time
from typing import NamedTuple

from plan_review import check

ACTIVE={'queued','pending','running','processing','training','in_progress','started','working'}
SUCCESS={'succeeded','completed','success','done','finished'}
FAILED={'failed','cancelled','canceled','error','expired','aborted','rejected'}
HANDLE=re.compile(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,159}')


class PartialEvidence(NamedTuple):
    answer:str


def fields(result):
    raw=result.get('output','')
    if isinstance(raw,dict):return raw
    if not isinstance(raw,str):return {}
    try:
        data=json.loads(raw)
        if isinstance(data,dict):return data
    except (ValueError,RecursionError):pass
    data={}
    for line in raw.splitlines():
        key,sep,value=line.partition('=')
        if not sep or not re.fullmatch('[a-z_]+',key):continue
        try:value=json.loads(value)
        except (ValueError,RecursionError):pass
        if key in data and data[key]!=value:raise ValueError('Conflicting response fields')
        data[key]=value
    return data


def number(v):
    return type(v) in (int,float) and math.isfinite(v)


def matches_metric(data,metric,value):
    if isinstance(data,dict):
        if data.get('metric')==metric and number(data.get('value')) and math.isclose(data['value'],value,abs_tol=1e-5):return True
        for k,v in data.items():
            if str(k).lower() in (metric.lower(),'test_'+metric.lower(),'holdout_'+metric.lower()) and number(v) and math.isclose(v,value,abs_tol=1e-5):return True
            if re.search(r'(?i)baseline|train|valid|candidate|example|reference|url',str(k)):continue
            if matches_metric(v,metric,value):return True
    if isinstance(data,list):return any(matches_metric(x,metric,value) for x in data)
    return False


def verify_model(data,artifact,generate):
    report=data.get('user_report_json',{})
    if not isinstance(report,dict) or report.get('lifecycle')!='succeeded':return
    h=report.get('headline_result',{})
    if not isinstance(h,dict) or h.get('scope')!='held_out':return
    metric,value,n=h.get('metric'),h.get('value'),h.get('n')
    if not (isinstance(metric,str) and re.fullmatch('[a-zA-Z0-9_ -]{1,50}',metric) and number(value) and type(n)==int and n>0):return
    files=artifact.get('artifacts')
    if not isinstance(files,list) or len(files)!=1 or not isinstance(files[0],dict) or files[0].get('filename')!='metrics.json':return
    metadata=artifact.get('artifact_metadata_json') or {}
    if metadata and metadata.get('filename')!='metrics.json':return
    payload=metadata.get('value')
    split=payload.get('holdout') if isinstance(payload,dict) else None
    if isinstance(split,dict):
        # Explicit holdout outranks generic file metadata. A candidate is eligible
        # only inside this split, never in selection or validation tables.
        selected=payload.get('selected_candidate')
        if selected and h.get('model') and selected!=h['model']:return
        candidate=split.get('candidate',split)
        if not isinstance(candidate,dict) or not matches_metric(candidate,metric,value):return
        baseline=split.get('baseline')
        expected=(h.get('baseline') or {}).get('value')
        actual=baseline.get(metric) if isinstance(baseline,dict) else split.get('baseline_'+metric)
        if number(expected) and number(actual) and not math.isclose(expected,actual,abs_tol=1e-5):return
        matrix=candidate.get('confusion_matrix')
        if isinstance(matrix,list) and all(isinstance(row,list) for row in matrix):
            counts=[v for row in matrix for v in row]
            if counts and all(type(v)==int for v in counts) and sum(counts)!=n:return
    elif not matches_metric(files[0],metric,value) and not matches_metric(metadata,metric,value):return
    if files[0].get('available') is False:return
    return 'Training finished. I matched the held-out score to the saved metrics. '+explain_result(h,generate)


def explain_result(h,generate):
    metric,value,n=h.get('metric'),h.get('value'),h.get('n')
    if not (h.get('scope')=='held_out' and isinstance(metric,str) and re.fullmatch('[a-zA-Z0-9_ -]{1,50}',metric) and number(value) and type(n)==int and n>0):return
    base=(h.get('baseline') or {}).get('value')
    label=metric.replace('_',' ').capitalize()
    facts=f'{label} was {value:.4f} on {n:,} held-out examples'
    if number(base):facts+=f', compared with a baseline of {base:.4f}'
    answer=facts+'.'
    if metric.lower() in ('macro_f1','accuracy','f1','roc_auc','average_precision') and number(base):
        direction='higher' if value>base else 'lower' if value<base else 'unchanged'
        guidance={'average_precision':'Average precision measures how well the model ranks positive cases near the top. It is not the percentage of correct predictions.',
                  'macro_f1':'Macro F1 gives each class equal weight and balances precision and recall.',
                  'accuracy':'Accuracy measures the share of correct predictions.',
                  'f1':'F1 balances precision and recall.',
                  'roc_auc':'ROC AUC measures how well the model ranks positive examples above negative ones.'}
        answer+=' '+guidance[metric.lower()]+' The score was '+direction+' relative to the baseline.'
    answer+=' This is the service’s reported score. Independent evaluation would require fresh predictions.'
    if generate:
        # Limit the model to choosing a supported interpretation, never writing scores.
        try:
            lens=generate('Choose the most useful caveat. Reply CLASS for class balance, SHIFT for unseen inputs, or SIZE for sample uncertainty.',
                          facts,8).strip().upper()
            answer+=' '+{'CLASS':'Check individual classes before relying on the overall score.',
                         'SIZE':'A larger independent sample would give a more precise estimate.'}.get(lens,'Test it on fresh inputs before relying on it.')
        except (ValueError,RuntimeError,OSError):pass
    return answer


def failure_summary(data,state):
    if state in ('cancelled','canceled','expired','aborted','rejected'):
        return 'The run was '+state+'. No successful result was verified.'
    if data.get('error_message')=='Run admission failed before execution':
        return 'The service rejected the run before training began. There is no model score to verify. I didn’t resubmit it.'
    reason=data.get('failure_reason')
    if reason=='evaluator_correction_limit':
        text='The run stopped because the quality evaluator reached its correction limit.'
    else:
        text='The service reported that the run failed.'
    report=data.get('user_report_json')
    if isinstance(report,dict) and report.get('lifecycle')=='failed':
        first=report.get('first_validation_result')
        if isinstance(first,dict) and first.get('split_role')=='validation':
            m=first.get('primary_metric')
            if isinstance(m,dict) and m.get('name') in ('macro_f1','accuracy','f1','roc_auc','mae','rmse'):
                v,b=m.get('candidate'),m.get('baseline')
                if number(v) and number(b):
                    text+=f" Preliminary validation {m['name']} was {v:.4f} versus {b:.4f} for the baseline."
    return text+' No final result was verified. I didn’t restart the job.'


def save_run(exchange,server,workflow,**fields):
    save=vars(exchange).get('checkpoint') if hasattr(exchange,'__dict__') else None
    return save is None or save(dict(server=server,workflow=workflow,**fields))


def monitor(start,wait,verify,report,*,key,server,identifier=None,checkpoint=None,limit=120,seconds=900,sleep=time.sleep):
    """A job handle is authoritative only within the current server. Never replay start."""
    deadline=time.monotonic()+seconds
    def finish(text,state):
        r=dict(route='MCP',answer=text,_receipt=state,mcp_context=server)
        if identifier:r['mcp_receipt']={'server':server,key:identifier}
        if state in ('verified','failed'):r['verified']=state=='verified'
        return r
    def blocked(text):
        return finish(text+(' I kept the run reference for a status check.' if identifier else '')+' I didn’t resubmit it.','waiting')
    def read(handle):
        # Only a status read may be replayed. Never retry a denial or a submission.
        for attempt in range(3):
            try:response=wait(handle)
            except TimeoutError:response='MCP request timed out.'
            if not isinstance(response,str) or not response.startswith('MCP request timed out.'):return response
            if attempt==2 or time.monotonic()+3>=deadline:return response
            report('Status check timed out · reconnecting to the existing run')
            sleep(attempt+1)
        return response
    try:
        result=start() if not identifier else read(identifier)
        for attempt in range(limit+1):
            if not isinstance(result,dict):
                return blocked('I couldn’t confirm the tool result. '+str(result)[:180])
            if result.get('failed'):return blocked('The tool reported an error. Check its status before retrying.')
            data=fields(result)
            ref=(result.get('refs') or {}).get(key)
            supplied=data.get(key)
            if ref and supplied and str(ref)!=str(supplied):return blocked('The run references disagree.')
            actual=str(supplied or ref or '')
            if not HANDLE.fullmatch(actual) or (identifier and identifier!=actual):
                return blocked('I couldn’t match this receipt to the run.')
            if not identifier and checkpoint and not checkpoint(actual):
                identifier=actual
                return blocked('I couldn’t save the run locally. Monitoring stopped.')
            identifier=actual
            state=str(data.get('status') or data.get('state') or '').strip().lower()
            if state in FAILED:return finish(failure_summary(data,state),'failed')
            if data.get('error') or data.get('success') is False:
                return finish('The service reported an error. No successful result was verified.','failed')
            if data.get('awaiting_user_input') or state in ('paused','needs_input','awaiting_input','awaiting_user_input'):
                return finish(input_question(data),'waiting')
            if state in SUCCESS and data.get('terminal') is not False:
                report('Checking the completed run against its saved result')
                explanation=verify(identifier,data)
                if isinstance(explanation,PartialEvidence):return finish(explanation.answer,'returned')
                if explanation:return finish(explanation,'verified')
                return blocked('The job reports completion, but I couldn’t verify its saved result.')
            if state not in ACTIVE or data.get('terminal') is True:return blocked('The job returned an unfamiliar state.')
            if attempt==limit or time.monotonic()>=deadline:break
            report('Monitoring the same run · '+state+' · check '+str(attempt+1))
            if attempt:sleep(min(2**min(attempt,3),8,max(0,deadline-time.monotonic())))
            if time.monotonic()>=deadline:break
            result=read(identifier)
        return blocked('The job is still running. I reached the monitoring limit.')
    except (ValueError,RuntimeError,TypeError,KeyError,AttributeError,RecursionError,OSError,OverflowError):
        return blocked('The check was interrupted or returned incomplete evidence.')


def training(request,index,exchange,generate,progress):
    text=request['instruction'].strip()
    keys=request.get('mcp_keys') or []
    if index>=len(keys) or not keys[index]:return
    # Only an explicit training goal can submit. Never infer a dataset from a tool response.
    if not re.match(r'(?i)^(?:(?:please |can you |could you |use [\w .-]+ to )*)(?:train|fit|fine-tune)\b',text):return
    def blocked(reason):return dict(route='MCP',answer=reason,mcp_context=keys[index],_receipt='waiting')
    if re.search(r"(?i)\b(?:do not|don.t|never|without training|plan only|dry run|pretend|simulate|explain how|instead of)\b",text):return blocked("I left training paused. No job was submitted.")
    if not re.search(r'(?i)\b(?:model|classifier|regressor|predict|forecast)\b',text):return
    identity=keys[index]
    refs=re.findall(r'(?i)\bdataset(?:_id| id)?[\s:=]+([a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12})\b',text)
    if len(set(refs))!=1 or not re.search(r'(?i)\b(?:predict|target|classify|forecast|estimate)\s+\S+',text):
        return blocked('Which registered dataset should I use, and what should the model predict?')
    handoff=dict(request.get('_handoff') or {})
    if handoff:
        label=re.search(r'(?i)\b(?:predict|target|classify|forecast|estimate)\s+([a-z0-9_.-]{1,64})',text)
        if not label:return blocked('Please specify the target column.')
        handoff.update(dataset=refs[0],target=label[1].rstrip('.'),synthetic='yes' if re.search(r'(?i)\bsynthetic\b',text) else 'no')
    from findings import preflight
    plan=preflight(request,handoff,exchange,progress) if handoff else None
    out=training_session(index,identity,exchange,generate,progress,text,refs[0],handoff=handoff,plan=plan)
    if (handoff and out.get('_receipt')=='waiting' and out.get('answer','').startswith(('The job needs input','The run is paused.'))):
        from dataset_context import clarify
        sid=(out.get('mcp_receipt') or {}).get('session_id')
        if sid and clarify(exchange,index,sid,handoff,generate,progress):
            out=training_session(index,identity,exchange,generate,progress,session=sid,handoff=handoff)
    from findings import publish
    return publish(request,handoff,out,exchange,progress)


def training_session(index,identity,exchange,generate,progress,text='',dataset=None,session=None,handoff=None,plan=None):
    def blocked(reason):
        result=dict(route='MCP',answer=reason,mcp_context=identity,_receipt='waiting')
        if session:result['mcp_receipt']=dict(server=identity,session_id=session,workflow='metrics',**(handoff or {}))
        return result
    progress('Discovering training, monitoring and result tools')
    names=('impulse_chat','impulse_session_wait','impulse_session_artifacts')
    listing=exchange(index,kind='discover',query=' '.join(names)+' impulse_chat_status')
    if not isinstance(listing,dict):return blocked(str(listing)[:220])
    tools={t['name']:t for t in listing.get('tools',[])}
    if not all(n in tools for n in names[1 if session else 0:]):
        return blocked('I couldn’t confirm all three tools for training, monitoring and checking the saved results. No job was submitted.')
    if not session:
        if not generate:return blocked('The local planning model is unavailable.')
        decision=generate('Select the action requested. TRAIN for a request to train using specified data. DISCUSS for information or planning only. Reply with one word.',
                          text[:1100],8).strip().upper().rstrip('.')
        if decision!='TRAIN':return blocked('I couldn’t confirm a request to begin training. No job was submitted.')
        progress('Qwen selected training → monitor → verify saved metrics')
        check('Train one model on the requested dataset, then read only the resulting session.',
              'Require matching session IDs and compare the held-out metric with the saved metrics file.')
    if plan:
        roles=dict(submit=names[0],wait=names[1],metrics=names[2],status='impulse_chat_status',
                   question='impulse_session_pending_input',answer='impulse_session_respond')
        if plan['timing']:
            details=exchange(index,kind='discover',query=roles['question']+' '+roles['answer'])
            if isinstance(details,dict):
                tools.update({t['name']:t for t in details['tools'] if t['name'] in (roles['question'],roles['answer'])})
        plan['digests'].update({role:tools[name]['digest'] for role,name in roles.items() if name in tools})
    def call(name,**args):
        meta=dict(findingsPlan=plan) if plan and name==names[0] else {}
        return exchange(index,kind='call',name=name,digest=tools[name]['digest'],arguments=args,**meta)
    def verify(sid,data):
        result=call(names[2],session_id=sid,filename='metrics.json',include_metadata=True,include_previews=False)
        if not isinstance(result,dict) or result.get('failed'):return
        artifact=fields(result)
        if artifact.get('session_id')!=sid:return
        answer=verify_model(data,artifact,generate)
        if answer:return answer
        files=artifact.get('artifacts') or []
        meta=artifact.get('artifact_metadata_json') or {}
        if (len(files)!=1 or files[0].get('filename')!='metrics.json' or files[0].get('available') is not True
                or files[0].get('metadata') or meta.get('status') not in ('unavailable_or_exceeds_metadata_limits',None)
                or (meta and not meta.get('status')) or 'impulse_chat_status' not in tools):return
        progress('Metrics file listed but unreadable · cross-checking the completed session')
        other=call('impulse_chat_status',session_id=sid,max_wait_seconds=1)
        if not isinstance(other,dict) or other.get('failed'):return
        status=fields(other)
        if status.get('session_id')!=sid or status.get('status')!='succeeded' or status.get('terminal') is not True:return
        head=data.get('user_report_json',{}).get('headline_result')
        if not head or status.get('user_report_json',{}).get('headline_result')!=head:return
        note=explain_result(head,generate)
        if note:return PartialEvidence('Training completed. The completion report and status agree. I confirmed metrics.json was saved, but could not read its contents. '+note)
    if not session and not save_run(exchange,identity,'submitting'):
        return blocked('I couldn’t save the pending request. No training job was submitted.')
    result=monitor(lambda:call(names[0],message=text,dataset_id=dataset),
                   lambda sid:call(names[1],session_id=sid,max_wait_seconds=20),
                   verify,progress,key='session_id',server=identity,identifier=session,
                   checkpoint=lambda sid:save_run(exchange,identity,'metrics',session_id=sid,**(handoff or {})))
    if result.get('mcp_receipt') and result['_receipt']=='waiting':
        result['mcp_receipt'].update(workflow='metrics',**(handoff or {}))
    return result


def input_question(data):
    question=data.get('awaiting_question') or data.get('decision_question') or data.get('question')
    if (isinstance(question,str) and 0<len(question.strip())<=400 and question.strip().endswith('?')
            and not re.search(r'[{}\n`]|https?://|(?i:password|token|secret|api.key)',question)):
        return 'The run is paused. '+question.strip()
    return 'The job needs input before it can continue.'


def session_reply(data):
    """Keep orchestration fields and internal instructions out of ordinary chat."""
    state=str(data.get('status') or data.get('state') or '').lower()
    if state in ('paused','needs_input','awaiting_input','awaiting_user_input') or data.get('awaiting_user_input'):
        return input_question(data),'waiting'
    if state in FAILED or data.get('error'):return 'The run did not finish successfully. I did not restart it.','failed'
    if state in ACTIVE:return 'The run is still in progress. I haven’t verified a result yet.','waiting'
    if state in SUCCESS:return 'The service reported completion. I couldn’t verify the result.','returned'
    return 'I couldn’t confirm the current run status.','waiting'


def follow(request,index,exchange,progress,result,tools,identity,*,origin=None):
    """Follow a single async result using its own server and a read-only typed handle."""
    if not identity or not isinstance(result,dict) or result.get('failed'):return
    text=request['instruction']
    explicit=re.search(r'(?i)\b(?:monitor|track|wait for|poll|until (?:done|complete|finished))\b',text)
    # A new submission can imply monitoring. A list, lookup or status check cannot.
    submitted=(origin and origin.get('read_only') is not True and
               re.search(r'(?i)(?:^|[._-])(?:start|submit|launch|enqueue|train|deploy|export|build|run)(?:$|[._-])',origin.get('name',''))
               and not re.search(r'(?i)(?:^|[._-])(?:get|status|check|list|search|cancel|stop|delete|history|info)(?:$|[._-])',origin.get('name','')))
    from task_reads import normalize,handle,arguments,select,summary
    try:
        result=normalize(result)
        data=fields(result)
    except (ValueError,RecursionError):return
    policy=data.get('client_follow_through_json')
    suggested=isinstance(policy,dict) and policy.get('should_continue_waiting') is True
    # A typed running receipt and a compatible reader also cover unfamiliar verbs.
    from task_reads import observation
    streaming=(origin and not origin.get('read_only') and data.get('terminal') is False
               and any(observation(t)=='status' for t in tools))
    if not (request.get('_resume_read') or explicit or submitted or streaming or
            (suggested and origin and not origin.get('read_only'))):return
    if re.search(r"(?i)\b(?:never|don.t|not|without|skip|instead|no waiting|no polling|no monitoring|no tracking|no need to wait|just submit|submit only|start only|do nothing else|just start|only start|fire and forget|return immediately|in the background)\b",text):return
    if str(data.get('status',data.get('state'))).lower() not in ACTIVE:return
    typed=handle(data)
    if not typed:return
    key,ref=typed.split(':',1)
    if data.get('terminal') is True or data.get('awaiting_user_input') or data.get('error'):return
    # Match the locally supported session protocol. A remote next_tool string
    # is never authority to invoke a tool or to select a different endpoint.
    report_plan=request.get('_job_report') or {}
    if (not report_plan and suggested and key=='session_id' and origin and origin.get('name')=='impulse_chat'
            and policy.get('next_tool')=='impulse_session_wait'):
        if not save_run(exchange,identity,'metrics',session_id=ref):
            return dict(route='MCP',answer='I couldn’t save the run reference. Monitoring stopped.',_receipt='waiting')
        progress('Following the existing session until a result or a question')
        return training_session(index,identity,exchange,None,progress,session=ref)
    if not request.get('_resume_read') and not save_run(exchange,identity,'monitor',**{key:ref},**report_plan):
        return dict(route='MCP',mcp_context=identity,_receipt='waiting',mcp_receipt={key:ref,'server':identity,'workflow':'monitor'},
                    answer='The service accepted the job but local storage failed. Monitoring stopped.')
    entries=tools
    choices=select(entries,key,'status')
    if not choices or (result.get('taskHandle') and not request.get('_resume_read')):
        more=exchange(index,kind='discover',observe_key=key,query=key+' status wait progress result')
        if isinstance(more,dict):
            entries=more.get('tools',[])
            choices=select(entries,key,'status')
    if len(choices)!=1:
        return dict(route='MCP',mcp_context=identity,_receipt='waiting',mcp_receipt={key:ref,'server':identity},
                    answer='The job started. I couldn’t identify one safe status tool, so I stopped before polling.')
    tool=choices[0]
    def wait(handle):
        args=arguments(tool,handle)
        timeout=tool['schema'].get('properties',{}).get('max_wait_seconds')
        if isinstance(timeout,dict) and timeout.get('type') in ('number','integer') and set(timeout)<={
                'type','description','default','title','minimum','maximum'}:
            low,high=timeout.get('minimum',0),timeout.get('maximum',20)
            if type(low) is int and type(high) is int and 0<=low<=min(high,20) and high>0:
                args['max_wait_seconds']=min(high,20)
        return normalize(exchange(index,kind='call',name=tool['name'],digest=tool['digest'],arguments=args))
    saved_note=None
    def verify(handle,receipt):
        nonlocal saved_note
        if receipt.get('error') or receipt.get('success') is False:return
        readers=select(entries,key,'result')
        if len(readers)>1:return
        if len(readers)==1:
            reader=readers[0]
            progress('Checking the saved result for the same job')
            raw=normalize(exchange(index,kind='call',name=reader['name'],digest=reader['digest'],arguments=arguments(reader,handle)))
            if not isinstance(raw,dict) or raw.get('failed'):return
            saved=fields(raw)
            if (str(saved.get(key,''))!=handle or str((raw.get('refs') or {}).get(key,handle))!=handle
                    or saved.get('error') or saved.get('success') is False
                    or saved.get('terminal') is False
                    or str(saved.get('status',saved.get('state','done'))).lower() not in SUCCESS):return
            note=summary(saved)
            if note:
                saved_note='I confirmed completion and checked the saved result. '+note
                return saved_note
            return
        note=summary(receipt)
        if note:return 'The service confirmed completion. Its summary follows.\n\n'+note
    outcome=monitor(lambda:result,wait,verify,progress,key=key,server=identity,
                    identifier=ref if request.get('_resume_read') else None)
    if outcome.get('mcp_receipt') and outcome['_receipt']=='waiting':
        outcome['mcp_receipt'].update(workflow='monitor',**report_plan)
    if report_plan:
        from findings import publish
        return publish(request,report_plan,dict(outcome,_saved_summary=saved_note),exchange,progress)
    return outcome


def resume(request,exchange,generate,progress):
    """Only continue a paused read on the immediately preceding, same-pane receipt."""
    refs=request.get('mcp_refs') or []
    history=request.get('history') or []
    if not refs or not history or history[-1].get('response_state')!='waiting':return
    record=refs[-1]
    server=request.get('mcp_context')
    keys=request.get('mcp_keys') or []
    if not server or keys.count(server)!=1 or record.get('server')!=server:return
    if request.get('network_allowed') is not True or request.get('permissions') not in ('Auto','Ask first'):return
    index=keys.index(server)
    if record.get('workflow')=='lookup' and request.get('recover_job'):
        from goal_lookup import reconnect
        return reconnect(request,record,index,exchange)
    if record.get('workflow')=='batch' and (request.get('recover_job') or getattr(request.get('_goal'),'stage',None)=='monitor'):
        from goal_runner import batch
        return batch(request,index,exchange,progress,record=record)
    fields={k:v for k,v in record.items() if k.endswith('_id') and isinstance(v,str) and HANDLE.fullmatch(v)}
    if len(fields)!=1:return
    if record.get('workflow')=='metrics' and 'session_id' in fields:
        from findings import publish
        from dataset_context import clarify
        extra={k:record[k] for k in ('thread','destination','directive','dataset','target','synthetic') if k in record}
        sid=fields['session_id']
        def read():
            return training_session(index,server,exchange,generate,progress,session=sid,handoff=extra)
        out=read()
        if (out.get('_receipt')=='waiting' and out.get('answer','').startswith(('The job needs input','The run is paused.'))
                and extra.get('thread')==request.get('session_id') and extra.get('dataset')
                and clarify(exchange,index,sid,extra,generate,progress)):
            out=read()
        return publish(request,extra,out,exchange,progress)
    if record.get('workflow')=='monitor':
        report_plan={}
        if record.get('report_kind')=='job' and record.get('thread')==request.get('session_id'):
            report_plan={k:record[k] for k in ('thread','destination','directive','target','report_kind') if k in record}
        return follow(dict(request,_resume_read=True,_job_report=report_plan),index,exchange,progress,
                      dict(output=dict(fields,status='running')),[],server)

def recover(request):
    """Recovery has no dispatch fallback. Never replay the original instruction."""
    from agent_mcp import exchange
    result=None
    if (request.get('_interactive') and request.get('operation') in ('chat','side')
            and request.get('permissions')=='Auto' and not request.get('scheduled_delivery')
            and not request.get('pending_tool') and not request.get('timer_candidate')):
        from engine import activity
        def choose(system,text,limit):
            from engine import resident,decoded
            from run import generate
            model,tok=resident(request.get('mode')=='0.6B local',coding=True)
            row=generate(model,tok,[dict(role='system',content=system),dict(role='user',content=text)],'stream',limit)
            return decoded(tok.decode(row['ids'])).strip()
        result=resume(dict(request,instruction='Check status'),exchange,choose,lambda label:activity(request,label))
    result=result or dict(route='MCP',_receipt='waiting',answer='I couldn’t reconnect to the saved run. I didn’t resubmit it.')
    result['response_state']=result.pop('_receipt','waiting')
    return result
