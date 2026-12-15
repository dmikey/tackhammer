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
from mcp.client.auth import OAuthClientProvider,AuthorizationCodeResult
from mcp.shared.auth import OAuthClientMetadata

class Memory:
    tokens=info=None
    async def get_tokens(self):return self.tokens
    async def set_tokens(self,tokens):self.tokens=tokens
    async def get_client_info(self):return self.info
    async def set_client_info(self,info):self.info=info

stores={}

def secure(url):
    u=urlsplit(url)
    if not u.hostname or u.username is not None or u.fragment or not (
            u.scheme=='https' or (u.scheme=='http' and u.hostname in ('127.0.0.1','::1','localhost'))):
        raise ValueError('Use HTTPS or loopback HTTP')
    return u

@contextlib.asynccontextmanager
async def remote(url):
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
    if url not in stores and len(stores)>=12:stores.pop(next(iter(stores)))
    store=stores.setdefault(url,Memory())
    async with await asyncio.start_server(callback,'127.0.0.1',getattr(store,'port',0),limit=8192) as listener:
        store.port=listener.sockets[0].getsockname()[1]
        meta=OAuthClientMetadata(client_name='Tackhammer',redirect_uris=[f'http://127.0.0.1:{store.port}/callback'],token_endpoint_auth_method='none')
        auth=OAuthClientProvider(url,meta,store,redirect,receive)
        async with httpx2.AsyncClient(auth=auth,timeout=45,trust_env=False) as http:
            async with streamable_http_client(url,http_client=http) as streams:
                yield streams[:2]

async def execute(command,root):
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
    if action=='disconnect':
        stores.pop(target,None)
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
        server=remote(target)
    if ask(command,['Allow once'],source='MCP · '+origin,free=False)!='Allow once':return 'Skipped. No connection made.'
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
    async with Client(server,elicitation_callback=elicit,read_timeout_seconds=180) as client:
        event('MCP · '+action)
        listing={'tools':client.list_tools,'resources':client.list_resources,'templates':client.list_resource_templates,'prompts':client.list_prompts}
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

async def main():
    while select.select([sys.stdin],[],[],90)[0]:
        line=sys.stdin.readline()
        if not line:break
        try:
            req=json.loads(line)
            if req.get('network_allowed') is False:
                raise PermissionError('Offline mode')
            with contextlib.redirect_stdout(sys.stderr):
                answer=await asyncio.wait_for(execute(req['instruction'],req.get('root','')),240)
            reply=dict(answer='\x60\x60\x60json\n'+answer+'\n\x60\x60\x60',route='MCP')
        except Exception as e:
            reply=dict(error='MCP request failed ('+type(e).__name__+'). Check the server address, arguments and sign-in.')
        print(json.dumps(reply),flush=True)
if __name__=='__main__':asyncio.run(main())
