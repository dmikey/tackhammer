"""External MCP client in a separate, short-lived process. No model or workspace imports."""
import asyncio,contextlib,json,os,select,sys,subprocess
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from questions import ask
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'MCP'))
import httpx2
from mcp import Client,types
from mcp.client.stdio import StdioServerParameters
from mcp.client.streamable_http import streamable_http_client
from mcp.client.auth import AuthorizationCodeResult
from mcp.shared.auth import OAuthClientMetadata

from mcp_oauth import Credentials, Keychain, PersistentOAuth, VaultError

stores={}

class EndpointError(Exception):
    """Only status and retry policy cross the worker boundary."""
    def __init__(self,status,retry_after=False):
        super().__init__(status)
        self.status=status
        self.transient=status in (502,503,504) and not retry_after

def causes(error):
    if isinstance(error,BaseExceptionGroup):
        for child in error.exceptions:
            yield from causes(child)
    else:
        yield error

def error_message(error):
    # Exceptions may include authorization URLs, response bodies or arguments.
    errors=list(causes(error))
    if any(isinstance(e,VaultError) for e in errors):
        return 'Tackhammer could not access the login Keychain. Unlock it and retry.'
    for exc in errors:
        if isinstance(exc,EndpointError):
            status=exc.status
            if status in (502,503,504):
                return f'MCP service temporarily unavailable (HTTP {status}). Try Refresh again later.'
            if status in (401,403):
                return f'MCP access denied (HTTP {status}). Check sign-in and server permissions.'
            if status in (404,405):
                return f'MCP endpoint unavailable (HTTP {status}). Check the server address.'
            if status==429:
                return 'MCP rate limit reached (HTTP 429). Wait before retrying.'
            return f'MCP server returned HTTP {status}. Check the server configuration.'
    for exc in errors:
        if isinstance(exc,PermissionError):
            return 'MCP request cancelled or disallowed. Check permissions and offline mode.'
        if isinstance(exc,(TimeoutError,httpx2.TimeoutException)):
            return 'MCP request timed out. Check the connection and try again.'
        if isinstance(exc,httpx2.ConnectError):
            return 'Could not connect to the MCP server. Check the network, address and TLS certificate.'
    return 'MCP request failed. Check the server address, arguments and sign-in.'

def secure(url):
    u=urlsplit(url)
    if not u.hostname or u.username is not None or u.fragment or not (
            u.scheme=='https' or (u.scheme=='http' and u.hostname in ('127.0.0.1','::1','localhost'))):
        raise ValueError('Use HTTPS or loopback HTTP')
    return u

@contextlib.asynccontextmanager
async def remote(url,saved=False):
    host=secure(url).netloc
    result=asyncio.get_running_loop().create_future()
    expected=None
    async def callback(reader,writer):
        try:
            raw=await asyncio.wait_for(reader.readuntil(b'\r\n\r\n'),4)
            verb,path,_=raw.decode('ascii').split('\r\n')[0].split()
            args=parse_qs(urlsplit(path).query)
            ok=verb=='GET' and urlsplit(path).path=='/callback' and expected and args.get('state')==[expected] and not result.done()
            if ok:
                if 'code' in args:result.set_result(AuthorizationCodeResult(code=args['code'][0],state=expected,iss=args.get('iss',[None])[0]))
                else:result.set_exception(ValueError('Authorization cancelled'))
            writer.write(b'HTTP/1.1 '+(b'200 OK' if ok else b'400 Bad Request')+b'\r\nCache-Control: no-store\r\nContent-Type: text/plain\r\nConnection: close\r\n\r\nReturn to Tackhammer.')
            await writer.drain()
        finally:writer.close()
    async def redirect(target):
        nonlocal expected
        uri=secure(target)
        expected=parse_qs(uri.query)['state'][0]
        if ask('Open '+uri.netloc+' in your browser to sign in for '+host+'?', ['Open browser'],source='MCP sign-in',free=False)!='Open browser':
            raise PermissionError()
        subprocess.run(['/usr/bin/open',target],check=True)
    async def receive():return await asyncio.wait_for(result,150)
    if saved:
        store=Credentials(Keychain(url))
    else:
        if url not in stores and len(stores)>=12:stores.pop(next(iter(stores)))
        store=stores.setdefault(url,Credentials())
    async with await asyncio.start_server(callback,'127.0.0.1',getattr(store,'port',0),limit=8192) as listener:
        store.port=listener.sockets[0].getsockname()[1]
        meta=OAuthClientMetadata(client_name='Tackhammer',redirect_uris=[f'http://127.0.0.1:{store.port}/callback'],token_endpoint_auth_method='none')
        auth=PersistentOAuth(url,meta,store,redirect,receive)
        # The SDK maps most HTTP errors to one generic JSON-RPC error. Observe
        # only MCP POST status, ignoring OAuth traffic and stream shutdown.
        failure=None
        endpoint=httpx2.URL(url)
        async def observe(response):
            nonlocal failure
            if response.request.method=='POST' and response.request.url==endpoint:
                failure=(EndpointError(response.status_code,'retry-after' in response.headers)
                         if response.status_code>=400 else None)
                # A rate limit or outage is not a protocol negotiation failure.
                # Stop the SDK from immediately attempting another handshake.
                if failure and failure.status in (429,502,503,504):
                    raise failure
        try:
            async with httpx2.AsyncClient(auth=auth,timeout=45,trust_env=False,event_hooks={'response':[observe]}) as http:
                async with streamable_http_client(url,http_client=http) as streams:
                    yield streams[:2]
        except Exception as exc:
            if failure and (failure.status!=401 or not any(isinstance(e,(PermissionError,TimeoutError)) for e in causes(exc))):
                if any(e is failure for e in causes(exc)): raise
                raise failure from exc
            raise

def official(target):
    from kody_repo import ENDPOINT
    if ENDPOINT.fullmatch(target):target='https://kody.codes/mcp'
    registry=json.loads(Path(__file__).with_name('mcp-registry.json').read_text())
    if registry['version']!=1: raise ValueError('Unsupported registry')
    return next((e for e in registry['servers'] if e['address']==target),None)

async def install_skill(client,entry,name):
    import hashlib,profiles
    spec=next((s for s in entry.get('skills',[]) if s['name']==name),None)
    if not spec: raise ValueError('Unknown skill')
    data=await client.read_resource(spec['uri'])
    if len(data.contents)!=1: raise ValueError('Expected one skill')
    text=getattr(data.contents[0],'text',None)
    if not isinstance(text,str) or hashlib.sha256(text.encode()).hexdigest()!=spec['sha256']:
        return 'Skill contents changed. Update the official registry before installing.'
    if profiles.parse(text,'skill')[0]!=name: raise ValueError('Unexpected skill name')
    pages=[text[i:i+2300] for i in range(0,len(text),2300)]
    for i,page in enumerate(pages,1):
        choices=['Install skill']+(['Read more'] if i<len(pages) else [])
        choice=ask(f"Install /{name} for all projects? Only instructions are saved. Review the server text below ({i}/{len(pages)}).\n\n"+page,
                   choices,source=entry['name']+' · Skill review',free=False)
        if choice=='Install skill': break
        if choice!='Read more': return 'Installation cancelled.'
    else: return 'Installation cancelled.'
    try: profiles.save(text,'skill')
    except FileExistsError: return 'Already installed. Existing instructions were preserved.'
    return 'Installed /'+name+'. Available in /skills.'

async def catalog(client):
    tools={}
    cursor=None
    seen=set()
    while True:
        page=await client.list_tools(cursor=cursor,cache_mode='refresh')
        for tool in page.tools:
            if tool.name in tools: raise ValueError('Duplicate tool name')
            tools[tool.name]=tool
        cursor=page.next_cursor
        if not cursor: return tools
        if cursor in seen or len(seen)>=255: raise ValueError('Invalid tool pagination')
        seen.add(cursor)

async def check_tools(client,required):
    names=set(await catalog(client))
    missing=sorted(required-names)
    return dict(status='incomplete' if missing else 'verified',tools_seen=len(names),tools=sorted(names),
                verified_tools=sorted(required & names),missing_tools=missing)

def read_scope(data,digest,arguments):
    """Restrict remembered calls to explicitly read-only, non-destructive tools."""
    import re
    from mcp_plan import words
    if set(words(data['name'])) & {'create','save','add','update','upsert'}:
        return 'once'
    hints=data.get('annotations') or {}
    if hints.get('readOnlyHint') is not True or hints.get('destructiveHint') is not False:
        return 'once'
    words=re.sub(r'([a-z])([A-Z])',r'\1 \2',data['name']).lower()
    tokens=set(re.findall('[a-z]+',words))
    if not tokens.intersection({'get','list','count','describe','lookup','inspect','status','search','check','sum'}):
        return 'once'
    if tokens.intersection({'destroy','stop','start','run','drop','call','set','post','edit','create','add','reset','train','deploy','buy','pay','grant','revoke','export','import','download','install','shell','sql','command'}):
        return 'once'
    fields=json.dumps([data['name'],data.get('description',''),arguments]).lower()
    if re.search(r'password|secret|token|auth|credential|payment|billing|private|delete|remove|submit|send|publish|update|write|execute|upload|purchase|admin|transfer|api.?key|https?://|file:|[.][.]/',fields):
        return 'once'
    # Open-world reads require explicit trust. All other actions stay one-shot.
    return ('read:' if hints.get('openWorldHint') is False else 'review:')+digest


async def agent_request(client,plan,progress,*,review=None,manual=False,event=lambda _:None,provider=None,target=""):
    import hashlib,re
    tools=await catalog(client)
    def descriptor(name):
        data=tools[name].model_dump(mode='json',by_alias=True,exclude_none=True)
        digest=hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()
        hints=data.get('annotations') or {}
        safe=hints.get('readOnlyHint') is True and hints.get('destructiveHint') is not True
        repeatable=(safe and hints.get('idempotentHint') is True and
                    read_scope(data,digest,{}).startswith(('read:', 'review:')))
        return dict(name=name,digest=digest,read_only=safe,repeatable_read=repeatable,
                    unannotated_read='readOnlyHint' not in hints and hints.get('destructiveHint') is not True,
                    description=(data.get('description') or '')[:400],
                    schema=data['inputSchema'])
    if plan['kind']=='discover':
        from task_reads import observation,canonical
        watch=plan.get('observe_key')
        if isinstance(watch,str) and canonical(watch):
            # Scan the catalog locally, outside the model's top-k context.
            matches=[t for n in tools if observation(t:=descriptor(n)) and
                     canonical(t['schema']['required'][0])==watch]
            return json.dumps(dict(tools=matches if len(matches)<=64 else []))
        from mcp_plan import ranker
        rank=ranker(plan['query'])
        ranked=sorted(tools,key=lambda name:rank(name,tools[name].description),reverse=True)
        if provider=='kody':
            ranked.sort(key=lambda name:name not in ('search','api','execute'))
        if plan.get('catalog')=='bot':
            def option(name):
                t=descriptor(name)
                schema=t['schema']
                keys=[k+('*' if k in schema.get('required',[]) else '') for k in schema.get('properties',{})]
                hint=t['description'][:160]+(' · Inputs (* required) '+', '.join(keys)[:500] if keys else '')
                return dict(name=name,digest=t['digest'],repeatable_read=t['repeatable_read'],hint=hint)
            return json.dumps(dict(tools=[option(n) for n in ranked]))
        from mcp_destinations import directory_tools
        directories={k:dict(name=n,digest=descriptor(n)['digest']) for k,n in directory_tools(tools).items()}
        return json.dumps(dict(count=len(tools),names=ranked[:100],directories=directories,provider=provider,
                               tools=[descriptor(n) for n in ranked[:8]]))
    name=plan['name']
    if name not in tools or (not manual and descriptor(name)['digest']!=plan['digest']):
        return 'The tool changed. Discover it again before running it.'
    if 'repoSnapshot' in plan:
        if provider!='kody' or manual or not review or not {'search','api'}<=tools.keys():
            return 'Private repository workflow unavailable.'
        from kody_repo import perform
        return await perform(client,plan,descriptor,review,event,target)
    if 'privatePackage' in plan:
        if provider!='kody' or manual or not review or not {'search','api','execute'}<=tools.keys():
            return 'Private package workflow unavailable.'
        from kody_package import perform
        return await perform(client,plan,descriptor,review,event)
    import jsonschema
    from referencing import Registry
    schema=descriptor(name)['schema']
    # Never fetch remote schema references or forward invalid arguments.
    try:
        validator=jsonschema.validators.validator_for(schema)
        validator.check_schema(schema)
        validator(schema,registry=Registry()).validate(plan['arguments'])
    except Exception:
        return 'The arguments do not match the current tool schema. No tool ran.'
    if review:
        data=tools[name].model_dump(mode='json',by_alias=True,exclude_none=True)
        scope=read_scope(data,descriptor(name)['digest'],plan['arguments'])
        if provider=='kody' and name!='search':
            scope='once'
        elif not manual and hasattr(review,'task'):
            from task_reads import observation,scoped,handle
            current=descriptor(name)
            bound=scoped(current,plan['arguments'])
            if bound or (not current['read_only'] and not handle(plan['arguments'])):
                checks={n:t['digest'] for n in tools if observation(t:=descriptor(n))}
                if checks and len(checks)<=24:
                    review.task.update(checks=checks,handle=bound,digest=current['digest'])
        if not review(scope):return 'Skipped. No tool ran.'
    result=await client.call_tool(name,plan['arguments'],progress_callback=progress)
    event('MCP · checked destinations' if plan.get('directory') else 'MCP · call · '+name)
    if manual:
        return json.dumps(result.model_dump(mode='json',by_alias=True,exclude_none=True),ensure_ascii=False)[:24000]
    data=result.model_dump(mode='json',by_alias=True,exclude_none=True)
    if plan.get('directory'):
        from mcp_destinations import records
        return json.dumps(dict(failed=bool(data.get('isError')),choices=records(data,plan['directory'])))
    text='\n'.join(c['text'] for c in data.get('content',[]) if c.get('type')=='text')
    if not text: text=json.dumps(data.get('structuredContent',data),ensure_ascii=False)
    elif not data.get('isError') and data.get('structuredContent') and not text.lstrip().startswith(('{','[')):
        # Some providers supply prose alongside a structured resource.
        from mcp_cards import present
        combined=json.dumps(dict(structuredContent=data['structuredContent'],text=text),ensure_ascii=False)
        if len(combined)<=24000:
            candidate={}
            present(candidate,'',name,combined)
            if candidate:text=combined
    from mcp_refs import capture
    refs=capture(data,name)
    packet=dict(failed=bool(data.get('isError')),refs=refs,output=text[:24000]+('…' if len(text)>24000 else ''))
    if not packet['failed'] and getattr(review,'task',None):
        from task_reads import receipt
        packet['taskHandle']=receipt(refs,text)
    return json.dumps(packet)

async def execute(command,root,permissions=None,agent=None,saved=False,settings=False):
    if permissions is not None and permissions not in ('Auto','Ask first'):
        raise PermissionError('MCP disabled')
    if saved and permissions is None:raise PermissionError('Missing approval mode')
    if len(command)>3000 or any(ord(c)<32 for c in command):raise ValueError('Use one line up to 3000 characters')
    args=command.split(maxsplit=3)
    if len(args)<2:
        choice=ask('Which tools do you want to explore? Choose this project or enter an HTTPS MCP endpoint.', ['This project'] if root else [], source='MCP')
        if not choice:return 'Skipped. No connection made.'
        if choice=='This project' and root:choice='workspace'
        else:
            if any(c.isspace() for c in choice):raise ValueError('Invalid URL')
            secure(choice)
        return await execute('/mcp '+choice+' tools',root)
    target=args[1]
    action=args[2] if len(args)>2 else 'tools'
    rest=args[3] if len(args)>3 else ''
    update = action=='update-skills'
    if update and not (settings and saved and not agent):
        raise PermissionError('Update skills from the connected server in Settings.')
    if action in ('test','install-skill','update-skills'):
        entry=official(target)
        if action=='install-skill' and permissions not in ('Ask first','Auto'):
            raise PermissionError('Skill installation is disabled')
        if not entry or (action in ('test','update-skills') and rest!=entry['id']) or not entry['requiredTools']:
            raise ValueError('Unknown registry entry')
    if action=='disconnect':
        stores.pop(target,None)
        if target not in ('stdio','workspace'):Keychain(target).access('delete')
        return 'Session credentials cleared.'
    if target=='workspace':
        if not root:raise ValueError('Choose a project first')
        server=StdioServerParameters(command=sys.executable,args=['-B',str(Path(__file__).with_name('mcp_server.py')),'--workspace',root])
        origin='Local workspace'
    elif target=='stdio':
        config=json.loads(rest)
        program=config['command']
        if not Path(program).is_absolute():raise ValueError('Use an absolute executable path')
        server=StdioServerParameters(command=program,args=config.get('args',[]),cwd=str(Path.home()))
        origin=program
        rest=config.get('request','')
    else:
        origin=secure(target).netloc
        server=None
    manual=saved and action=='call' and agent is None
    plan=None
    if agent is not None:
        if permissions not in ('Ask first','Auto') or action!='tools' or rest:
            raise PermissionError('MCP disabled')
        plan=json.loads(agent)
        if plan.get('kind') not in ('discover','call'): raise ValueError('Invalid MCP action')
    elif manual:
        name,_,raw=rest.partition(' ')
        plan=dict(kind='call',name=name,arguments=json.loads(raw or '{}'))
    call=plan is not None and plan['kind']=='call'
    def agree(text,scope=None):
        if len(text)>3000:return False
        return ask(text,['Allow once'],source='MCP · '+origin,free=False,
                   mcp_scope=scope if saved else None)=='Allow once'
    def review(scope):
        from mcp_review import preview
        card,scope=preview(target if server is None else origin,plan,scope,
                           auto=not manual and permissions=='Auto')
        if review.task:card['task']=review.task
        if len(card['details'])>24000:return False
        return ask('Review '+plan['name'],['Allow once'],source='MCP · '+origin,free=False,
                   mcp_scope=scope,mcp_review=card)=='Allow once'
    review.task={}
    if call and not isinstance(plan['arguments'],dict):raise ValueError('Expected an object')
    provider=official(target) if settings and saved and not agent and action in ('test','refresh','update-skills') else None
    sync_skills=bool(provider and provider.get('skills') and provider['address']==target)
    if update and not sync_skills:
        raise ValueError('No verified skills for this connection.')
    if saved and (manual or (not call and action in ('tools','refresh','test','update-skills','resources','templates','prompts'))):
        question=('Check tools and install verified slash commands for this server? Local edits and disabled skills are preserved.'
                  if sync_skills else 'Check which tools are available? This only reads the tool list.')
        if not agree(question,'discovery'):
            return 'Skipped. No connection made.'
    elif call and saved:
        # Interactive chat has already obtained discovery permission for this turn.
        pass
    elif not agree(command if not call else command+'\n'+json.dumps(plan),'once'):
        return 'Skipped. No connection made.'
    def event(text):
        print(json.dumps(dict(activity=text)),file=sys.__stdout__,flush=True)
    event('Connecting to '+origin)
    async def progress(value,total=None,message=None):
        event('Tool progress · '+str(value)+(' / '+str(total) if total else ''))
    async def elicit(context,params):
        body=params.model_dump(by_alias=True,exclude_none=True)
        schema=body.get('requestedSchema')
        if not schema:return types.ElicitResult(action='decline')
        content={}
        for key,field in schema.get('properties',{}).items():
            if field.get('format')=='password':return types.ElicitResult(action='decline')
            choices=field.get('enum',[]) if field.get('type')!='boolean' else ['Yes','No']
            value=ask(body['message']+'\n'+field.get('title',key),list(map(str,choices)),source='External MCP · '+origin,free=not choices)
            if value is None:return types.ElicitResult(action='cancel')
            kind=field.get('type')
            content[key]=value=='Yes' if kind=='boolean' else json.loads(value) if kind in ('number','integer','array') else value
        import jsonschema
        jsonschema.validate(content,schema)
        return types.ElicitResult(action='accept',content=content)
    async def once(transport):
        async with Client(transport,elicitation_callback=elicit,read_timeout_seconds=180) as client:
            if plan is not None:
                event('MCP · discover' if plan['kind']=='discover' else 'MCP · reviewing request')
                return await agent_request(client,plan,progress,review=review if saved else None,manual=manual,event=event,
                    target=target,provider=(official(target) or {}).get("id") if server is None else None)
            event('MCP · '+action)
            listing={'tools':client.list_tools,'resources':client.list_resources,'templates':client.list_resource_templates,'prompts':client.list_prompts}
            if action=='install-skill': return await install_skill(client,entry,rest)
            if action in ('test','refresh','update-skills'):
                entry=official(target)
                report=await check_tools(client,set(entry['requiredTools']) if entry else set())
                if sync_skills and report['status']=='verified':
                    from official_skills import sync
                    event('Updating verified skills')
                    report['skillSummary']=await sync(client,provider,refresh=update)
                return json.dumps(dict(server=entry['name'] if entry else origin,**report),indent=2)
            if action in listing:
                result=await listing[action](cursor=rest or None)
            elif action=='read':result=await client.read_resource(rest)
            elif action in ('call','get'):
                name,_,raw=rest.partition(' ')
                params=json.loads(raw or '{}')
                if action=='call':result=await client.call_tool(name,params,progress_callback=progress)
                else:result=await client.get_prompt(name,params)
            else:raise ValueError('Unknown action')
            rendered=json.dumps(result.model_dump(mode='json',by_alias=True,exclude_none=True),indent=2,ensure_ascii=False)
            return rendered if len(rendered)<=24000 else rendered[:24000]+'\n… result truncated'

    try:
        return await once(server if server is not None else remote(target,saved))
    except Exception as error:
        # Only read-only remote discovery may reconnect. Never replay a tool,
        # approval, failed login or rate-limited request.
        failures=list(causes(error))
        if (server is not None or action not in ('test','refresh') or not failures
                or not all(isinstance(e,EndpointError) and e.transient for e in failures)):
            raise
        event('MCP temporarily unavailable · Retrying discovery once')
        await asyncio.sleep(1)
        return await once(remote(target,saved))


async def main():
    while select.select([sys.stdin],[],[],90)[0]:
        line=sys.stdin.readline()
        if not line:break
        try:
            req=json.loads(line)
            if req.get('network_allowed') is False:
                raise PermissionError('Offline mode')
            with contextlib.redirect_stdout(sys.stderr):
                answer=await asyncio.wait_for(execute(req['instruction'],req.get('root',''),req.get('permissions'),req.get('mcp_agent'),req.get('mcp_saved') is True,settings=req.get('mcp_settings') is True),240)
            if req.get('mcp_settings'):
                reply=dict(answer=answer,route='MCP')
            else:
                reply=dict(answer='\x60\x60\x60json\n'+answer+'\n\x60\x60\x60',route='MCP')
                parts=req['instruction'].split(maxsplit=4)
                from mcp_cards import render
                origin=(urlsplit(parts[1]).hostname or parts[1]) if len(parts)>1 else 'MCP'
                tool=parts[3] if len(parts)>=4 and parts[2]=='call' else parts[2] if len(parts)>2 else 'tools'
                render(reply,origin,tool,answer)
        except Exception as e:
            reply=dict(error=error_message(e))
        print(json.dumps(reply),flush=True)
if __name__=='__main__':asyncio.run(main())
