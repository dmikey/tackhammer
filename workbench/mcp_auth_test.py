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
            if req.headers.get('authorization')=='Bearer fixture':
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
            assert form['code']==['test-code'] and form['resource']==[resource]
            assert base64.urlsafe_b64encode(hashlib.sha256(form['code_verifier'][0].encode()).digest()).decode().rstrip('=')==challenge
            reply=JSONResponse(dict(access_token='fixture',token_type='Bearer',expires_in=3600))
        else:reply=JSONResponse({},404)
        await reply(scope,receive,send)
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
    try:
        while not server.started:await asyncio.sleep(.02)
        with patch.object(bridge.subprocess,'run',launch):
            result=await asyncio.wait_for(bridge.execute('/mcp '+resource+' tools',''),12)
        assert 'hello' in result and '/token' in seen
        print('OAuth discovery, DCR, PKCE, invalid state rejection and authorized tools/list passed.')
    finally:
        print(seen)
        server.should_exit=True
        await task

if __name__=='__main__':asyncio.run(main())
