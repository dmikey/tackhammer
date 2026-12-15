import json,sys
from inference import metal_attention as direct
from inference.collect import mx,load
from run import generate
from inference.metal_next_prefix import ReuseStream
from inference.prompts import TEST
model,tok=load(sys.argv[1])
calls=0
kernel=direct.attend
def counted(*args):
    global calls
    calls+=1
    return kernel(*args)
direct.attend=counted
queries=[TEST['edit'],'\n'.join(f'let id{i} = {i*4}' for i in range(25))+'\nExplain the pattern and implement it in Swift.',
         '\n'.join(f'def inc_{i}(n): return n + {i}' for i in range(58))+'\nImplement a generic version and add tests.']
for mode in [False,True]:
    direct.enable(model,mode)
    generate(model,tok,queries[1],'stream',6)
for trial in range(int(sys.argv[2])):
    for idx,q in enumerate(queries):
        for mode in ([True,False] if (trial+idx)%2 else [False,True]):
            calls=0
            direct.enable(model,mode)
            mx.reset_peak_memory()
            row=generate(model,tok,q,'stream',32,prefix_stream=ReuseStream())
            print(json.dumps(dict(idx=idx,trial=trial,direct=mode,kernels=calls,**row)),flush=True)
