"""Local authorization server and resource, no external identity or credentials."""
import asyncio,base64,hashlib,json,socket,sys
from urllib.parse import parse_qs,urlsplit,urlencode
import mcp_bridge as bridge
from mcp.server.mcpserver import MCPServer
import uvicorn
from starlette.requests import Request
from starlette.responses import JSONResponse

async def main():
    sock=socket.socket()
    sock.bind(('127.0.0.1',0))
    base='http://127.0.0.1:'+str(sock.getsockname()[1])
    resource=base+'/mcp'
    mcp=MCPServer('example')
    @mcp.tool()
    def hello()->str:return 'hello'
    app=mcp.streamable_http_app()
    seen=[]
    async def handler(scope,receive,send):
        if scope['type']!='http':return await app(scope,receive,send)
        req=Request(scope,receive)
        path=req.url.path
        seen.append(path)
        if path=='/mcp':
            if req.headers.get('authorization')=='Bearer '+current[0]:
                return await app(scope,receive,send)
            reply=JSONResponse({},401,headers={'WWW-Authenticate':f'Bearer resource_metadata="{base}/.well-known/oauth-protected-resource/mcp"'})
        elif 'oauth-protected-resource' in path:
            reply=JSONResponse(dict(resource=resource,authorization_servers=[base]))
        elif 'oauth-authorization-server' in path:
            reply=JSONResponse(dict(issuer=base,authorization_endpoint=base+'/authorize',token_endpoint=base+'/token',registration_endpoint=base+'/register',response_types_supported=['code'],code_challenge_methods_supported=['S256'],grant_types_supported=['authorization_code','refresh_token']))
        elif path=='/register':
            reply=JSONResponse(dict(await req.json(),client_id='public-test'),201)
        elif path=='/token':
            form=parse_qs((await req.body()).decode())
            exchanges.append(form['grant_type'][0])
            assert form['resource']==[resource]
            if form['grant_type']==['authorization_code']:
                assert form['code']==['test-code']
                assert base64.urlsafe_b64encode(hashlib.sha256(form['code_verifier'][0].encode()).digest()).decode().rstrip('=')==challenge
                reply=JSONResponse(dict(access_token='fixture',refresh_token='r1',token_type='Bearer',expires_in=3600))
            else:
                assert form['refresh_token']==['r1' if len(exchanges)==2 else 'r2']
                current[0]='updated-'+str(len(exchanges))
                rotated={'refresh_token':'r2'} if len(exchanges)==2 else {}
                reply=JSONResponse(dict(access_token=current[0],token_type='Bearer',expires_in=3600,**rotated))
        else:reply=JSONResponse({},404)
        await reply(scope,receive,send)
    current=['fixture']
    exchanges=[]
    challenge=''
    async def redirect(target):
        nonlocal challenge
        args=parse_qs(urlsplit(target).query)
        assert args['code_challenge_method']==['S256']
        challenge=args['code_challenge'][0]
        async with bridge.httpx2.AsyncClient(trust_env=False) as browser:
            for state,status in [('wrong',400),(args['state'][0],200)]:
                r=await browser.get(args['redirect_uri'][0],params=dict(code='test-code',state=state))
                assert r.status_code==status
    def launch(cmd,check):asyncio.create_task(redirect(cmd[1]))
    bridge.ask=lambda q,choices,**kwargs:choices[0]
    from unittest.mock import patch
    server=uvicorn.Server(uvicorn.Config(handler,log_level='error',lifespan='on'))
    task=asyncio.create_task(server.serve(sockets=[sock]))
    vault=bridge.Keychain(resource)
    assert not vault.access('read')
    async def invoke(**plan):
        return json.loads(await bridge.execute('/mcp '+resource+' tools','','Auto',json.dumps(plan),saved=True))
    try:
        while not server.started:await asyncio.sleep(.02)
        with patch.object(bridge.subprocess,'run',launch):
            # Exercise Settings -> chat handoff with the same saved endpoint.
            entry=dict(name='Fixture',id='fixture',requiredTools=['hello'])
            with patch.object(bridge,'official',lambda url:entry if url==resource else None):
                command='/mcp '+resource+' test fixture'
                first=json.loads(await bridge.execute(command,'','Ask first',saved=True))
                assert first['status']=='verified' and first['tools']==['hello']
                @mcp.tool()
                def get_release()->str:return 'current'
                second=json.loads(await bridge.execute(command,'','Ask first',saved=True))
                assert second['tools']==['get_release','hello']
            fresh=await invoke(kind='discover',query='get_release')
            descriptor=next(t for t in fresh['tools'] if t['name']=='get_release')
            assert (await invoke(kind='call',name='get_release',digest=descriptor['digest'],arguments={}))['output']=='current'
            assert seen.count('/register')==1
            catalog=await asyncio.wait_for(invoke(kind='discover',query='hello'),12)
            tool=next(t for t in catalog['tools'] if t['name']=='hello')
            call=dict(kind='call',name='hello',digest=tool['digest'],arguments={})
            assert (await invoke(**call))['output']=='hello'
            assert exchanges==['authorization_code']
            state=vault.access('read')
            assert state['expires'] and state['tokens']['refresh_token']=='r1'
            state['expires']=1
            vault.access('write',state)
            assert (await invoke(**call))['output']=='hello'
            assert vault.access('read')['tokens']['refresh_token']=='r2'
            current[0]='revoked'
            assert (await invoke(**call))['output']=='hello'
            assert exchanges==['authorization_code','refresh_token','refresh_token'],exchanges
            assert vault.access('read')['tokens']['refresh_token']=='r2'
            await bridge.execute('/mcp '+resource+' disconnect','','Auto')
            assert not vault.access('read')
        print('OAuth DCR, PKCE, state, Keychain, tool execution, expiry, 401 refresh, rotation and disconnect passed.')
    finally:
        vault.access('delete')
        print(seen)
        server.should_exit=True
        await task

if __name__=='__main__':asyncio.run(main())
