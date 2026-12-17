"""Independent synthetic diagnostic and repair curricula. No benchmark inputs."""
import json,csv,random,sys
from pathlib import Path
import dialogue
LANG={'Python':'pdb','Go':'Delve','Java':'jdb','Rust':'rust-lldb','TypeScript':'Node inspector','JavaScript':'Node inspector','Solidity':'Foundry debugger','C':'GDB','C++':'LLDB','C#':'.NET debugger'}
ISSUES={
'compile':('compiler cannot resolve the type','syntax error near declaration','cannot build module','missing symbol during build','unknown type at compile time','build rejects an invalid signature'),
'trace':('uncaught exception in the caller','null reference at runtime','process crashes on start','panic on empty input','array access crashes','unexpected exception in the parser'),
'test':('expected a different result','assertion fails in CI','regression in sorting','intermittent unit failure','test returns the wrong value','fixture mismatch'),
'profile':('latency doubled','memory keeps growing','hot loop consumes CPU','heap allocations spike','slow response under load','process runs out of memory'),
'debug':('inspect the local variables','pause before the return','watch a changing field','step through a branch','inspect a stack frame','break on the third iteration'),
'none':('write a short story','describe a language feature','design an icon','summarize an article','compose an email','write documentation')}
TOOLS={'compile':'build diagnostics','trace':'stack trace','test':'focused test','profile':'profiler','none':'none'}
def diagnostic(held=False):
    names=('dashboard','search','activity') if held else ('parser','scheduler','checkout','editor','importer','cache','formatter','queue','index','renderer')
    prefixes=('Please investigate','Help me understand') if held else ('Investigate','What should I check next for','Diagnose','Help with','Look into')
    for lang,debugger in LANG.items():
        for kind,issues in ISSUES.items():
            for issue in (issues[-1:] if held else issues[:-1]):
                for name in names:
                    for prefix in prefixes:
                        task=f'{prefix} {lang} {name}: {issue}'
                        yield task,kind,TOOLS.get(kind,debugger)
def repairs(held=False):
    names='length depth deadline'.split() if held else 'balance index offset tokens total rate maximum threshold bytes count items remaining quota retries latency score age temperature credits stock time load volume rows width height pages size amount hours'.split()
    for lang in LANG:
        for n in names:
            for a,b,goal in [('>','>=','Allow the minimum value'),('<','<=','Include the maximum'),('>=','>','Reject equality at the lower bound'),('<=','<','Exclude the upper limit'),('+','-','Deduct the adjustment'),('-','+','Add the adjustment'),('/','*','Multiply by the factor'),('*','/','Divide by the factor')]:
                for term in (('edge','ceiling') if held else ('limit','cap','boundary','target')) if '>' in a or '<' in a else (('step','increment') if held else ('adjustment','delta','factor','scale')):
                    line=f'{n} {a} {term}'
                    if lang!='Rust': line='return '+line+('' if lang in ('Python','Go') else ';')
                    yield f'{lang} repair: {goal}.\nReturn only one corrected line, no indentation.\n'+line,line.replace(a,b)
if __name__=='__main__':
    out,model=map(Path,sys.argv[1:])
    out.mkdir(parents=True,exist_ok=True)
    with (out/'routing.csv').open('w') as f:
        w=csv.writer(f);w.writerow(['issue','intent'])
        for t,k,_ in diagnostic():w.writerow([t,k])
    for adapter in ('diagnose','repair10'):
        path=out/adapter
        dialogue.prepare(path,model)
        for held in [False,True]:
            data=[('Choose diagnostic and tool as JSON.\n'+t,json.dumps(dict(intent=k,tool=tool),separators=(',',':'))) for t,k,tool in diagnostic(held)] if adapter=='diagnose' else list(repairs(held))
            random.Random(451).shuffle(data)
            with (path/('valid.jsonl' if held else 'train.jsonl')).open('w') as f:
                for q,a in data:print(json.dumps(dict(messages=[dict(role='user',content=q),dict(role='assistant',content=a)])),file=f)
        config=json.loads((path/'run.yaml').read_text())
        config.update(iters=320,batch_size=4,save_every=320,steps_per_eval=160,learning_rate=.0001,max_seq_length=128)
        (path/'run.yaml').write_text(json.dumps(config))
