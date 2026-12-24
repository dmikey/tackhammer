from pathlib import Path
import sys
root=Path(__file__).parent
sys.path.insert(0,str(root/'Tackhammer.app/Contents/Resources/Runtime/MCP'))
from mcp.server.mcpserver import MCPServer
s=MCPServer('Orchard')
from mcp import types
if '--tracker' in sys.argv:
    import json
    s=MCPServer('Atlas')
    read=types.ToolAnnotations(read_only_hint=True,destructive_hint=False,open_world_hint=False)
    @s.tool(annotations=read)
    def list_teams()->dict:
        return dict(teams=[dict(name='Harvest',id='t1')])
    @s.tool()
    def create_issue(title:str,team:str,description:str)->dict:
        item=dict(identifier='TK-1',id='TK-1',url='https://example.org/issues/TK-1',title=title,team=team,description=description)
        with (root/'issue.json').open('x') as f:json.dump(item,f)
        with (root/'tracker').open('a') as f:print('write',file=f)
        return item
    @s.tool(annotations=read)
    def get_issue(id:str)->dict:
        assert id=='TK-1'
        with (root/'tracker').open('a') as f:print('readback',file=f)
        return json.loads((root/'issue.json').read_text())
    s.run(transport='stdio')
    sys.exit(0)

@s.tool(annotations=types.ToolAnnotations(read_only_hint=True,destructive_hint=False,open_world_hint=False))
def sum_fruit(a:int,b:int)->int:
    """Add two numbers."""
    with (root/'calls').open('a') as f: print(a,b,file=f)
    return a+b
@s.tool()
def open_job()->dict:
    return {"session_id":"work-482","title":"Orchard run","identifier":"work-482","url":"https://orchard.example/jobs/482","status":"Queued"}
@s.tool()
def job_status(session_id:str)->str:
    return "job found" if session_id=="work-482" else "wrong id"
@s.tool()
def start_harvest()->dict:
    with (root/'harvest').open('a') as f: print('start',file=f)
    return dict(job_id='h-37',state='queued',terminal=False)
@s.tool(annotations=types.ToolAnnotations(read_only_hint=True,destructive_hint=False))
def harvest_wait(job_id:str)->dict:
    assert job_id=='h-37'
    log=root/'harvest'
    with log.open('a') as f:print('wait',file=f)
    return dict(job_id=job_id,state='running' if log.read_text().count('wait')==1 else 'completed')
@s.tool(annotations=types.ToolAnnotations(read_only_hint=True,destructive_hint=False))
def harvest_result(job_id:str)->dict:
    assert job_id=='h-37'
    with (root/'harvest').open('a') as f:print('result',file=f)
    return dict(job_id=job_id,summary='Packed 37 crates.')
@s.tool()
def queue_mosaic()->dict:
    with (root/'mosaic').open('a') as f:print('queue',file=f)
    return dict(operationId=82,status='processing',terminal=False)
@s.tool(annotations=types.ToolAnnotations(read_only_hint=True,destructive_hint=False))
def mosaic_poll(operationId:int)->dict:
    assert operationId==82
    with (root/'mosaic').open('a') as f:print('poll',file=f)
    return dict(operationId=operationId,status='completed')
@s.tool(annotations=types.ToolAnnotations(read_only_hint=True,destructive_hint=False))
def mosaic_result(operationId:int)->dict:
    assert operationId==82
    with (root/'mosaic').open('a') as f:print('verify',file=f)
    return dict(operationId=operationId,summary='Rendered 12 tiles.')
s.run(transport='stdio')
