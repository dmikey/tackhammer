from lora_bench import TOOLS,load,AdapterBank,generate,ROOT
from tool_tune import prefix
import mlx.core as mx
import statistics
from time import perf_counter
new=[
('List dirty files and branch name','status'),('Any unstaged changes right now?','status'),
('What lines did I add or delete?','diff'),('Display patch hunks for my current files','diff'),
('Show the latest changesets','log'),('Print the five newest commits','log'),
('Which module has the calculateTax method?','search'),('Grep for cache_key in the app','search'),
('Show me the text in api/routes.ts','read'),('Print out notes.md','read'),
('What files are in our directory?','files'),('List the repository tree','files'),
('Find online pricing for laptops','web'),('Search the internet for Metal tutorials','web'),
('In the VM execute date','bash'),('Run whoami via a shell','bash'),
('Explain what git diff does','chat'),('Do you understand me?','chat')]
model,tok=load('model-fast')
from inference.metal_attention import enable
enable(model,True)
mx.set_cache_limit(128*1024**2)
bank=AdapterBank(model)
for name,parts in [('tools',[('tools-v2',1.)]),('blend',[('tools-v2',0.75),('tools',0.25)]),('chat_mix',[('tools-v2',1.),('chat',0.25)]),('dual',[('tools-v2',1.),('tools',0.5)])]:
    mx.reset_peak_memory()
    size=bank.compose([(ROOT/('lora-'+key)/'adapter',w) for key,w in parts])
    for cases in (TOOLS,new):
        correct=0
        latency=[]
        for question,label in cases:
            start=perf_counter()
            answer=tok.decode(generate(model,tok,prefix+question,'stream',12)['ids']).strip().lower()
            latency.append(perf_counter()-start)
            correct+=answer==label
        print(name,correct,len(cases),statistics.median(latency),size,mx.get_peak_memory(),flush=True)

bank.select()
assert not bank.original and bank.model is model
