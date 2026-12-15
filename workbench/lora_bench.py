"""Check novel prompts and model identity while swapping three adapters."""
import json
from pathlib import Path
import statistics
import sys
from time import perf_counter

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent))
from inference.adapter_bank import AdapterBank
from run import generate,load

TOOLS=(
 ('Tell me my branch and if anything is uncommitted','status'),
 ('Show me the local patch against the staging area','diff'),
 ('Summarize revisions in chronological commit history','log'),
 ('Locate the definition of invoice_total in source','search'),
 ('Display the contents of src/workflow.py','read'),
 ('List the paths in this codebase','files'),
 ('Find current Metal docs from the internet','web'),
 ('Run pwd as a shell command inside the VM','bash'),
 ('Explain an immutable object','chat'),
 ('Has anything changed in this worktree','status'),
 ('Look online for the latest git release','web'),
 ('Find the most recent commit hashes','log'),
)
CHAT=tuple((f'What is {a} plus {b}? Give just the integer.',str(a+b)) for a,b in
           [(6,19),(33,41),(81,5),(50,26),(17,15),(8,27),(9,13),(14,11),(2,88),(39,4),(31,4),(26,13)])

if __name__=='__main__':
    model,tok=load('model-fast')
    bank=AdapterBank(model)
    for name,fixtures in [('chat',CHAT),('tools',TOOLS)]:
        for active in (False,True):
            before=perf_counter()
            size=bank.select(ROOT/f'lora-{name}'/'adapter' if active else None)
            elapsed=perf_counter()-before
            assert bank.model is model
            rows=[]
            for prompt,target in fixtures:
                if name=='tools':
                    prompt='Select one action. Reply with the action name only. Actions: status, diff, log, search, read, files, web, bash, chat.\n'+prompt
                output=generate(model,tok,prompt,'stream',24)
                rows.append((tok.decode(output['ids']).strip().lower()==target,output['seconds']))
            print(json.dumps(dict(specialist=name,loaded=active,correct=sum(r[0] for r in rows),total=len(rows),
                   median_s=round(statistics.median(r[1] for r in rows),3),swap_ms=round(elapsed*1000,1),adapter_bytes=size)),flush=True)
    bank.select()
    assert bank.model is model
