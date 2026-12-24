"""Real model, simulated external transport. No network or external writes."""
from pathlib import Path
from unittest.mock import patch
import sys,json
import engine
engine.HOME=Path(sys.argv[1])
tool=dict(name='save_issue',schema=dict(properties={k:dict(type='string') for k in ('id','team','title','description')}),
          description='Create a new issue or update one by ID.',digest='test')
def run(mode):
    req=dict(_interactive=True,mcp_servers=['Orchard','Linear'],mcp_keys=['a','b'],mode=mode,
             network_allowed=True,permissions='Auto',operation='chat',instruction='Do you have access to the Linear mcp tool?')
    calls=[]
    def exchange(index,**plan):
        assert index==1
        if plan['kind']=='discover':
            return dict(count=81,names=['save_issue']+['other_'+str(i) for i in range(80)],tools=[tool])
        calls.append(plan)
        assert plan['name']=='save_issue' and plan['arguments']['team']=='Testing'
        assert set(plan['arguments'])=={'title','description','team'}
        return dict(failed=False,output=json.dumps(dict(identifier='TEST-1',title=plan['arguments']['title'])))
    with patch('agent_mcp.exchange',exchange),patch('agent_mcp.ask',return_value='Testing'):
        first=engine._handle(req.copy())
        print(mode,first)
        assert not calls and first['answer']=='Yes, I can use Linear.'
        req.update(mcp_context=first['mcp_context'],history=[dict(user=req['instruction'],assistant=first['answer'])],
                   instruction='Can you make a new linear ticket that is a test, generate all the place holder content')
        second=engine._handle(req.copy())
        print(second,calls)
        return len(calls)==1 and 'TEST-1' in second['answer']
assert all([run(mode) for mode in ('0.6B local','Automatic')])
