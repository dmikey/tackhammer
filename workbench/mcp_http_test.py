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
 failures=[]
 async def watch(scope,receive,send):
    if scope.get('method')=='POST' and failures:
        from starlette.responses import PlainTextResponse
        code,headers=failures.pop(0)
        return await PlainTextResponse('private-server-text',code,headers=headers)(scope,receive,send)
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
    import json
    failures.append((503,{}))
    first=json.loads(await b.execute(url+'refresh',''))
    assert not failures and first['status']=='verified'
    for action,code,headers,attempts in [
        ('refresh',503,{},2),('refresh',503,{'Retry-After':'30'},1),
        ('refresh',429,{},1),('refresh',404,{},2),('call add {"x":1,"y":1}',503,{},1)]:
        failures[:]=[(code,headers)]*3
        try:
            await b.execute(url+action,'')
        except Exception as error:
            message=b.error_message(error)
            assert f'HTTP {code}' in message and 'private-server-text' not in message,message
            assert len(failures)==3-attempts,(action,code,failures)
        else:raise AssertionError(('Unexpected success',action,code))
    failures.clear()
    nested=ExceptionGroup('private',[ExceptionGroup('secret',[TimeoutError('sensitive')])])
    assert 'timed out' in b.error_message(nested) and 'sensitive' not in b.error_message(nested)
    @s.tool()
    def new_feature()->str: return 'ready'
    second=json.loads(await b.execute(url+'refresh',''))
    assert 'new_feature' not in first['tools'] and 'new_feature' in second['tools']
    # Chat uses the same transport but plans only contain tool names and inputs.
    async def chat(**plan):
        return await b.execute(url+'tools','','Ask first',json.dumps(plan))
    catalog=json.loads(await chat(kind='discover',query='add'))
    assert 'new_feature' in catalog['names']
    add_tool=next(t for t in catalog['tools'] if t['name']=='add')
    call=dict(kind='call',name='add',digest=add_tool['digest'],arguments={'x':15,'y':18})
    before=len(events)
    b.ask=lambda *a,**kw:None
    assert 'Skipped' in await chat(**call) and len(events)==before
    b.ask=lambda *a,**kw:'Allow once'
    answer=json.loads(await chat(**call))
    assert not answer['failed'] and '33' in answer['output'],answer
    # A saved HTTP endpoint goes through the same typed policy as stdio.
    scopes=[]
    def authorize(*args,**kw):
        scopes.append(kw.get('mcp_scope'))
        return 'Allow once' if scopes[-1]!='once' else None
    b.ask=authorize
    @s.tool(annotations=b.types.ToolAnnotations(read_only_hint=True,destructive_hint=False,open_world_hint=False))
    def get_total()->int: return 42
    async def saved(**plan):
        return await b.execute(url+'tools','','Auto',json.dumps(plan),saved=True)
    updated=json.loads(await saved(kind='discover',query='get_total'))
    item=next(t for t in updated['tools'] if t['name']=='get_total')
    actual=json.loads(await saved(kind='call',name='get_total',digest=item['digest'],arguments={}))
    assert '42' in actual['output'] and scopes==['discovery','read:'+item['digest']],scopes
    assert 'Skipped' in await saved(**call) and scopes[-1]=='once'
    assert '42' in await b.execute(url+'call get_total {}','','Auto',saved=True)
    assert scopes[-2:]==['discovery','read:'+item['digest']]
    b.ask=lambda *a,**kw:'Allow once'
    result=await b.execute(url+'call add {"x":15,"y":18}','')
    # Verify a large live catalog, user-selected team and denial before a write.
    from unittest.mock import patch
    import agent_mcp
    writes=[]
    @s.tool()
    def save_issue(title:str,description:str,team:str)->dict:
        writes.append((title,description,team))
        return {"identifier":"SIM-44","title":title}
    @s.tool()
    def list_teams()->dict:
        return {'teams':[{'name':'QA','id':'qa1'},{'name':'Engineering','id':'eng2'}]}
    def filler()->str:return 'unused'
    for i in range(80):s.tool(name='list_sample_content_'+str(i))(filler)
    loop=asyncio.get_running_loop()
    def exchange(index,**plan):
        assert index==0
        raw=asyncio.run_coroutine_threadsafe(saved(**plan),loop).result(timeout=20)
        return raw if raw.startswith('Skipped') else json.loads(raw)
    req=dict(_interactive=True,network_allowed=True,permissions='Auto',mcp_servers=['Tracker'],
             mcp_keys=['unique'],mcp_context='unique',instruction='Make a new sample ticket there')
    def compose(*_):return json.dumps(dict(title='Checkout test',description='Verify the total.'))
    with patch.object(agent_mcp,'exchange',exchange),patch.object(agent_mcp,'ask',side_effect=['Derek','QA','QA']) as choose:
        cards=[]
        def review_create(question,*args,**kw):
            if kw.get('mcp_review',{}).get('tool')=='list_teams':
                return 'Allow once'
            if kw.get('mcp_scope')=='discovery':
                return authorize(question,*args,**kw)
            card=kw['mcp_review']
            assert '{' not in question and card['tool']=='save_issue'
            assert {f['label']:f['value'] for f in card['fields']}=={
                'Team':'QA','Title':'Checkout test','Description':'Verify the total.'}
            assert 'repeatLabel' not in card
            cards.append(card)
            return authorize(question,*args,**kw) if len(cards)==1 else 'Allow once'
        b.ask=review_create
        denied=await asyncio.to_thread(agent_mcp.route,req,compose)
        assert not writes and 'Skipped' in denied['answer'] and scopes[-2:]==['discovery','once']
        assert choose.call_count==2 and choose.call_args.args[1]==['QA','Engineering']
        confirmed=await asyncio.to_thread(agent_mcp.route,req,compose)
        assert len(cards)==2 and cards[0]==cards[1]
        assert confirmed['mcp_card']['items'][0]['reference']=='SIM-44'
        assert 'SIM-44' in confirmed['answer'] and writes==[('Checkout test','Verify the total.','QA')]
        # Recover from an invented title and missing team in the same turn.
        def plan(*_):return json.dumps(dict(name='save_issue',arguments={'title':'invented','description':'Verify the total.'}))
        choose.side_effect=['QA','Checkout test']
        clarified=await asyncio.to_thread(agent_mcp.route,dict(req,instruction='Create a new Tracker ticket. Verify the total.'),plan)
        assert 'SIM-44' in clarified['answer'] and len(cards)==3 and cards[-1]['fields']==cards[0]['fields'],(clarified,choose.call_args_list)
        assert len(writes)==2 and writes[-1]==writes[0]
        choose.side_effect=['QA',None]
        cancelled=await asyncio.to_thread(agent_mcp.route,dict(req,instruction='Create a new Tracker ticket. Verify the total.'),plan)
        assert 'Cancelled' in cancelled['answer'] and len(writes)==2 and len(cards)==3
        print('Fresh catalog, denied, approved, clarified and cancelled creation passed')
    print(events)
    assert '33' in result and any(b'text/event-stream' in t for t in events)
 finally:
    server.should_exit=True
    await task
asyncio.run(main())
