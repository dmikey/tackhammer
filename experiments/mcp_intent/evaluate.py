import sys,os,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'workbench'))
import engine,mcp_intent,agent_mcp
engine.HOME=Path(os.environ['RUNTIME'])
sys.path.insert(0,str(engine.HOME))
from run import generate
model,tok=engine.resident("--large" not in sys.argv,coding=True)
votes=0
def infer(system,content):
    global votes
    votes+=1
    row=generate(model,tok,[dict(role='system',content=system),dict(role='user',content=content)],'stream',8)
    return engine.decoded(tok.decode(row['ids'])).strip()
cases={
'overview':['What tools are does the connection have?', 'Could you walk me through its capabilities?', 'What tools can you use?', 'What can you do with it?', 'What tricks does it have up its sleeve?', 'What tols does that conection offer?', 'Which operations could we perform via that link?'],
'list':['List them all','Show me the tools by name','Give me the complete catalog'],
'count':['How many are there?', 'What is the size of the tool collection?'],
'access':['Is that still connected?'],
'other':['What tools can you use for woodworking?', 'Run it', 'List my files','How many lines are in this file?', 'What can you do?', 'Which tools would be best for repairing a bicycle?', 'Find my latest experiment','Which of my projects failed?','Start a training job', 'What is the capital of Iceland?']}
from validation import CASES
if '--dev' not in sys.argv: cases=CASES
if '--holdout' in sys.argv:
    from holdout import CASES as cases
discoveries=0
def discover(index,**plan):
    global discoveries
    discoveries+=1
    assert index==1 and plan['kind']=='discover'
    names=['orchard_item_'+str(i) for i in range(12)]
    return dict(count=len(names),names=names,
                tools=[dict(name=name,description='',schema={}) for name in names[:8]])
agent_mcp.exchange=discover
agent_mcp.ask=lambda *a,**kw:None  # unexpected chooser is scored as an error
request=dict(_interactive=True,mcp_servers=['Atlas','Orchard'],mcp_keys=['first','second'],
             permissions='Auto',network_allowed=True)
question='Can you use the Orchard MCP?'
first=agent_mcp.route(dict(request,instruction=question),None,infer=infer)
assert first['mcp_context']=='second' and first['answer'].startswith('Yes,')
def observed(prompt):
    before=discoveries
    result=agent_mcp.route(dict(request,instruction=prompt,mcp_context=first['mcp_context'],
        history=[dict(user=question,assistant=first['answer'])]),None,infer=infer)
    if result is None:return 'other'
    if discoveries==before and result.get('route')=='Conversation' and result.get('_receipt')=='waiting':
        print('Clarified without discovery:',prompt,flush=True)
        return 'other'
    answer=result['answer']
    if answer.startswith('Yes,'):return 'access'
    if 'orchard_item_11' in answer:return 'list'
    if 'examples' in answer:return 'overview'
    if answer=='Orchard has 12 tools available.':return 'count'
    return 'unexpected'
from collections import Counter
stats=Counter()
for expected,phrases in cases.items():
    for prompt in phrases:
        actual=observed(prompt)
        stats['total']+=1
        if actual!=expected:
            stats['false_discovery' if expected=='other' else 'miss' if actual=='other' else 'format']+=1
            print(expected,actual,prompt,flush=True)
        else: stats['correct']+=1
print(stats,'Qwen decisions',votes,flush=True)
