"""Resume a pending data request, with scoped discovery and checked evidence."""
import base64
import csv
import hashlib
import io
import json
import re
from urllib.request import urlopen
from urllib.parse import quote
from autonomous_job import fields, training_session, save_run
from intent_plan import mentioned, BOUNDARY


def fetch(path,limit):
    with urlopen('https://huggingface.co/'+path,timeout=15) as r:
        body=r.read(limit+1)
        if len(body)>limit:raise ValueError('size')
        return body


def candidates(topic):
    words=re.findall('[a-z0-9]+',topic.lower())
    if len(words)<2:return []
    found=json.loads(fetch('api/datasets?search='+quote(topic)+'&limit=10',100000))
    sources={}
    for repo in found[:6]:
        key=repo.get('id','')
        if not re.fullmatch(r'[\w.-]+/[\w.-]+',key) or repo.get('gated') or repo.get('private'):continue
        if re.findall('[a-z0-9]+',key.split('/')[1].lower()) not in (words,words+['train']):continue
        meta=json.loads(fetch('api/datasets/'+key,100000))
        sha=meta.get('sha','')
        if not re.fullmatch('[0-9a-f]{40}',sha):continue
        files=[x.get('rfilename') for x in meta.get('siblings',[])]
        if 'train.csv' not in files:continue
        path='datasets/'+key+'/resolve/'+sha+'/train.csv'
        body=fetch(path,5000000)
        digest=hashlib.sha256(body).hexdigest()
        if digest in sources:
            sources[digest]['copies']+=1
            continue
        def header(raw):
            row=next(csv.reader(io.StringIO(raw.decode('utf-8-sig'))))
            if not 2<=len(row)<=150 or not all(re.fullmatch(r'[\w .-]{1,60}',k) for k in row):raise ValueError('schema')
            return row
        cols=header(body)
        rows=csv.reader(io.StringIO(body.decode('utf-8-sig')))
        next(rows)
        n=0
        for row in rows:
            if len(row)!=len(cols):raise ValueError('invalid row')
            n+=1
        if n<20:continue
        targets=[]
        if 'test.csv' in files:
            test=header(fetch(path[:-9]+'test.csv',5000000))
            if set(test)<set(cols):targets=sorted(set(cols)-set(test))
        sources[digest]=dict(data=body,columns=cols,rows=n,copies=1,targets=targets,url='https://huggingface.co/'+path)
    return list(sources.values())


def resume_data(request,generate,exchange,report):
    text=request.get('instruction','').strip()
    fallback=re.compile(r'(?i)\bif (?:it|the (?:run|session)) failed before training,? (?:start|run) (?:one|a) separate evaluation\b')
    alternate=bool(fallback.search(text))
    if (not generate or request.get('operation')!='chat' or not request.get('_interactive')
            or not request.get('network_allowed') or request.get('permissions') not in ('Auto','Ask first')
            or request.get('mode')=='Literal' or any(request.get(k) for k in ('scheduled_delivery','pending_tool','timer_candidate','attachments'))
            or BOUNDARY.search(re.sub(r'(?i)\bexplain (?:the results|them)\b','',fallback.sub('',text)))
            or not re.search(r'(?i)\b(resume|continue)\b',text)):return
    match=re.match(r'(?i)^(?:please )?(?:find|locate|look up) (?:the )?([\w -]{3,70}?) (?:dataset|data set)\b',text)
    if not match:return
    topic=match[1].strip()
    server=request.get('mcp_context')
    ref=(request.get('mcp_refs') or [{}])[-1]
    sid=ref.get('session_id','')
    keys=request.get('mcp_keys',[])
    names=request.get('mcp_servers',[])
    def pause(message):
        return dict(route='MCP',answer=message,_receipt='waiting',mcp_context=server,mcp_receipt=ref)
    if not server or keys.count(server)!=1 or len(keys)!=len(names) or ref.get('server')!=server or ref.get('workflow')!='metrics' or not re.fullmatch(r'[\w-]{1,100}',sid):
        return pause('I couldn’t confirm the existing training session in this chat. I did not start another run.')
    index=keys.index(server)
    if mentioned(text,names)!=[names[index]]:return pause('Which connection should I use for this session?')
    def tool(tool_name,**args):
        name=tool_name
        listing=exchange(index,kind='discover',query=name)
        choices=[t for t in listing.get('tools',[]) if t['name']==name] if isinstance(listing,dict) else []
        if len(choices)!=1:raise ValueError('tool')
        result=exchange(index,kind='call',name=name,digest=choices[0]['digest'],arguments=args)
        if not isinstance(result,dict) or result.get('failed'):raise ValueError('call')
        return fields(result)
    try:
        report('Planning dataset discovery and verification of the existing run')
        choice=generate('Choose RESUME for an explicit request to find data and continue an existing session, otherwise ASK. Return one word.',fallback.sub('',text),16)
        if choice.strip().upper().strip('.')!='RESUME':return pause('I could not confirm permission to continue the session.')
        report('Checking what the original session needs')
        pending=tool('impulse_session_pending_input',session_id=sid)
        if pending.get('session_id')!=sid:return pause('The service returned a different session. I stopped.')
        fp=pending.get('decision_fingerprint','')
        question=pending.get('question','')
        separate=False
        if pending.get('awaiting_user') is False:
            report('Checking the existing run before taking any further action')
            state=tool('impulse_chat_status',session_id=sid,max_wait_seconds=1)
            if state.get('session_id')!=sid:return pause('I could not match the status to this session.')
            if state.get('status')=='failed' and state.get('terminal') is True:
                from autonomous_job import failure_summary
                if (alternate and state.get('error_message')=='Run admission failed before execution'
                        and str(state.get('ml_model_attempt_count'))=='0'):
                    separate=True
                else:
                    return dict(route='MCP',answer=failure_summary(state,'failed'),_receipt='failed',mcp_context=server)
            else:
                return training_session(index,server,exchange,generate,report,session=sid)
        elif (not pending.get('awaiting_user') or pending.get('decision_reason')!='agent_requested_clarification'
                or not re.fullmatch('[a-f0-9]{64}',fp) or not re.search(r'(?i)\bdata ?set\b',question)):
            return pause('I couldn’t confirm that this session is waiting for a dataset.')
        report('Searching registered datasets')
        cursor=0
        existing=[]
        for _ in range(8):
            page=tool('impulse_list_datasets',cursor=cursor,limit=25)
            if not isinstance(page.get('items'),list):raise ValueError('inventory')
            existing.extend(x for x in page['items'] if x.get('status')=='ready' and x.get('name','').casefold()==topic.casefold())
            cursor=page.get('next_cursor')
            if cursor is None:break
        if cursor is not None or len(existing)>1:return pause('I could not identify one registered dataset unambiguously.')
        report('Checking public training tables, columns and matching copies')
        tables=candidates(topic)
        if len(tables)!=1 or len(tables[0]['targets'])!=1:return pause('I couldn’t establish one matching labeled table and prediction target.')
        table=tables[0]
        target=generate('Identify the prediction column present in the labeled training table and missing in the test table. Reply only with the exact column name.',
                        json.dumps(dict(topic=topic,train=table['columns'],test=[c for c in table['columns'] if c not in table['targets']])),24).strip().strip('`" .')
        if target.casefold()!=table['targets'][0].casefold():return pause('The proposed target disagreed with the table schema.')
        target=table['targets'][0]
        report(f"Validated {table['rows']:,} training rows · target {target}")
        if existing and (existing[0].get('rows')!=table['rows'] or existing[0].get('columns')!=len(table['columns'])):
            return pause('The registered data differs from the public schema.')
        if separate:
            if (not existing or existing[0].get('size')!=len(table['data'])
                    or not re.fullmatch('[a-f0-9-]{36}',existing[0].get('id',''))):
                return pause('I could not confirm a matching registered dataset for a separate evaluation.')
            report('Original session failed before training · preparing a separate evaluation')
            task=f'Train a classifier on the attached {topic} table to predict {target}. Evaluate accuracy against a majority baseline on an untouched holdout. Save metrics.json. No synthetic data or competition submissions.'
            result=training_session(index,server,exchange,generate,report,text=task,dataset=existing[0]['id'])
            result['answer']=f'The original session failed before training. Separate evaluation · {topic}, {table["rows"]:,} rows, predicting {target}.\n\n'+result['answer']
            return result
        if not save_run(exchange,server,'metrics',session_id=sid):return pause('Could not checkpoint before attaching data.')
        report('Attaching the verified training file to the existing session')
        raw=table['data']
        if len(raw)>4000000:return pause('The selected file exceeds the single transfer limit.')
        start=tool('impulse_dataset_upload',filename='train.csv',content_type='text/csv',session_id=sid,role='training')
        uid=start.get('upload_id')
        if not isinstance(uid,str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,128}',uid):
            return pause('I could not confirm the upload reference.')
        received=tool('impulse_dataset_upload_append',upload_id=uid,expected_offset=0,
                      chunk_base64=base64.b64encode(raw).decode('ascii'))
        if received.get('upload_id',uid)!=uid or received.get('received_bytes',len(raw))!=len(raw):
            return pause('The transfer receipt did not match the file.')
        added=tool('impulse_dataset_upload_finish',upload_id=uid,expected_size_bytes=len(raw),
                   expected_sha256=hashlib.sha256(raw).hexdigest())
        dataset=added.get('dataset_id') or added.get('id')
        if added.get('session_id',sid)!=sid or not isinstance(dataset,str) or not re.fullmatch('[a-f0-9-]{36}',dataset):
            return pause('I could not verify the attached dataset ID.')
        report('Checking whether the attachment resumed the existing run')
        state=tool('impulse_session_pending_input',session_id=sid)
        if state.get('session_id')!=sid:return pause('The session changed during upload.')
        if not state.get('awaiting_user') or state.get('decision_fingerprint')!=fp:
            return training_session(index,server,exchange,generate,report,session=sid)
        if not save_run(exchange,server,'metrics',session_id=sid):return pause('I could not save the session reference.')
        report('Continuing the same session with the verified dataset')
        try:
            response=tool('impulse_session_respond',session_id=sid,expected_decision_fingerprint=fp,
            response=f'Use the registered {topic} training table, dataset_id={dataset}, {table["rows"]} rows. Predict {target}. Compare against a baseline on an untouched holdout. Save metrics.json. Do not generate synthetic data or submit to a competition.')
        except (ValueError,OSError,RuntimeError):
            report('Checking the existing run after an uncertain response')
            return training_session(index,server,exchange,generate,report,session=sid)
        if response.get('session_id',sid)!=sid:return pause('The response did not match the original session.')
        result=training_session(index,server,exchange,generate,report,session=sid)
        result['answer']=f"I found {table['rows']:,} labeled rows for {topic}. The target is {target}.\n\n"+result['answer']
        return result
    except (ValueError,OSError,KeyError,TypeError,AttributeError,StopIteration,RuntimeError,csv.Error) as error:
        report('Dataset check stopped · '+type(error).__name__)
        return pause('I couldn’t verify this step. I stopped without repeating the submission.')
