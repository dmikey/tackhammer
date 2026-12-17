"""Paired, synthetic evaluation. Do not read benchmark tasks, tests or solutions."""
import ast,engine,os,time
from pathlib import Path
from adapter_probe import CASES
from run import generate,mx
engine.HOME=Path(os.environ['rt'])
model,tok=engine.resident(True)
def path(key):return engine.HOME/'workbench'/('lora-'+key)/'adapter'
for name,cond in zip('edges coupons2 readings tickets elements tracks folders windows tiles visits'.split(),['{} == cutoff','isinstance({}, float)','{} >= ceiling','{} == tag','{}.closed','{} in scope','{}.startswith(root)','{} is False','{} != last','{} == 123']):
    value=cond.format(name+'[0]')
    CASES.append(('empty','if '+value+':','if '+name+' and '+value+':','empty input'))
for base,weight in [(1.,0.),(.6,.65),(1.,.5),(.5,.7)]:
    parts=[(path('line'),base)]
    if weight:parts.append((Path(os.environ['roles'])/'sequence/adapter',weight))
    engine.active_bank.compose(parts)
    engine.prompt_prefix.prefix.clear()
    mx.reset_peak_memory()
    ok=[];start=time.monotonic()
    for label,line,expected,goal in CASES:
        if label!='empty':continue
        prompt=f'Python repair: {label}. Return only one corrected line, no indentation.\n'+line
        row=generate(model,tok,prompt,'stream',48)
        text=engine.decoded(tok.decode(row['ids'])).strip()
        suffix=' pass' if line.endswith(':') else ''
        try:good=ast.dump(ast.parse(text+suffix))==ast.dump(ast.parse(expected+suffix))
        except SyntaxError:good=False
        ok.append(int(good))
    print(base,weight,sum(ok),len(ok),ok,round(time.monotonic()-start,2),round(mx.get_peak_memory()/1e6,1),flush=True)
