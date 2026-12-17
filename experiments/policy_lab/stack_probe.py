"""Paired, synthetic evaluation. Do not read benchmark tasks, tests or solutions."""
import ast,engine,os,time
from pathlib import Path
from adapter_probe import CASES
from run import generate,mx
engine.HOME=Path(os.environ['rt'])
model,tok=engine.resident(True)
def path(key):return engine.HOME/'workbench'/('lora-'+key)/'adapter'
for aux,weight in [(None,0),('code-v2',.15),('repair10',.20),('repair',.18)]:
    parts=[(path('line'),1.)]
    if aux:parts.append((path(aux),weight))
    engine.active_bank.compose(parts)
    engine.prompt_prefix.prefix.clear()
    mx.reset_peak_memory()
    ok=[];start=time.monotonic()
    for label,line,expected,goal in CASES:
        prompt=f'Python repair: {label}. Return only one corrected line, no indentation.\n'+line
        row=generate(model,tok,prompt,'stream',48)
        text=engine.decoded(tok.decode(row['ids'])).strip()
        suffix=' pass' if line.endswith(':') else ''
        try:good=ast.dump(ast.parse(text+suffix))==ast.dump(ast.parse(expected+suffix))
        except SyntaxError:good=False
        ok.append(int(good))
    print(aux,weight,sum(ok),len(ok),ok,round(time.monotonic()-start,2),round(mx.get_peak_memory()/1e6,1),flush=True)
