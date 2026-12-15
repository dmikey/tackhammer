"""Score routing without executing the requests or loading weights for clear intents."""
import ast,time,statistics
from pathlib import Path
from tool_discovery import select_action

def cases(file,key):
    tree=ast.parse(Path(__file__).with_name(file).read_text())
    return next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and getattr(n.targets[0],'id',None)==key)

original=list(cases('lora_bench.py','TOOLS'))+cases('blend_bench.py','new')
fresh={
    'status':['Anything untracked here?', 'Which branch did we check out?', 'Check for modified files'],
    'diff':['Compare our edits with HEAD','May I see the patch?', 'Show removed lines'],
    'log':['Who committed this last?', 'What is the newest commit?', 'List revisions from yesterday'],
    'search':['Where is loadConfig declared?', 'Locate uses of ParserError', 'Find all references to invoiceId'],
    'read':['Open the contents of docs/setup.md','Cat lib/client.rb','Please display Dockerfile'],
    'files':['List our folders', 'Print a tree of this project','Which files live here?'],
    'web':['Google the MLX guide', 'Look on the internet for package releases','Check online for the Swift roadmap'],
    'bash':['Execute uptime', 'Run pytest in isolation','Launch the shell command pwd'],
    'chat':['How does git log work?', 'Do not open private.md', 'Explain a shell pipeline']}
for group,data in [('selection',original),('additional',[(q,k) for k,v in fresh.items() for q in v])]:
    times=[]
    for q,_ in data:select_action(q)
    for _ in range(50):
        for q,_ in data:
            t=time.perf_counter()
            select_action(q)
            times.append(time.perf_counter()-t)
    errors=[(q,k,select_action(q)) for q,k in data if select_action(q)!=k]
    print(group,len(data)-len(errors),len(data),'median us',round(statistics.median(times)*1e6,2),errors)
