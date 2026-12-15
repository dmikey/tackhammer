import asyncio,sys,socket

import mcp_bridge as b
from mcp.server.mcpserver import MCPServer,Context
import uvicorn
s=MCPServer('test')
@s.tool()
async def add(x:int,y:int,ctx:Context)->int:
    await ctx.report_progress(1,2)
    await asyncio.sleep(.05)
    return x+y
async def main():
 sock=socket.socket()
 sock.bind(('127.0.0.1',0))
 port=sock.getsockname()[1]
 app=s.streamable_http_app()
 events=[]
 async def watch(scope,receive,send):
    async def record(message):
        if message['type']=='http.response.start':events.append(dict(message['headers']).get(b'content-type',b''))
        await send(message)
    await app(scope,receive,record)
 server=uvicorn.Server(uvicorn.Config(watch,log_level='error',lifespan='on'))
 task=asyncio.create_task(server.serve(sockets=[sock]))
 try:
    for _ in range(100):
        if server.started:break
        await asyncio.sleep(.02)
    url=f'/mcp http://127.0.0.1:{port}/mcp '
    b.ask=lambda *a,**kw:None
    assert 'Skipped' in await b.execute(url+'tools','') and not events
    b.ask=lambda *a,**kw:'Allow once'
    assert 'add' in await b.execute(url+'tools','')
    result=await b.execute(url+'call add {"x":15,"y":18}','')
    print(events)
    assert '33' in result and any(b'text/event-stream' in t for t in events)
 finally:
    server.should_exit=True
    await task
asyncio.run(main())
