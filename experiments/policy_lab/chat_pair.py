"""Same prose tasks and stream settings for both shipped 4B models."""
from pathlib import Path
import sys
import json
import engine
from inference.prose_loop import ProseMonitor
from run import generate, mx

SYSTEM = ('You are Tackhammer, a local assistant on this Mac. Answer directly. '
          'Use the previous turn to interpret follow-ups. If ambiguous, ask a brief clarifying question. '
          'Use + beside Projects in the sidebar to open a folder.')
TASKS = [
    ('location', 'How do I add my project?', 'Click + beside Projects to choose a folder.', 'Where?', 100),
    ('identity', 'Who developed Python?', 'Guido van Rossum created Python.', 'Who?', 100),
    ('ambiguous','What can you do?', 'I can help write code or review files on your Mac.', 'Where',100),
    ('tools','','','Do you know Docker?',320),
    ('story','','','Tell a short bedtime story about a child who discovers a ball of light. Give it a satisfying ending.',600),
    ('story2','','','Write a short adventure about a lost turtle and a lighthouse in a storm.',600),
]

def run(hybrid):
    model,tok=engine.resident(False,coding=hybrid)
    if (getattr(model,'model_type',None)=='qwen3_5')!=hybrid:
        raise RuntimeError('Unexpected model')
    for case,user,reply,question,budget in TASKS:
        messages=[dict(role='system',content=SYSTEM)]
        if user:
            messages.extend([dict(role='user',content=user),dict(role='assistant',content=reply)])
        messages.append(dict(role='user',content=question))
        mx.reset_peak_memory()
        monitor=ProseMonitor(question,tok.decode,lambda _:None)
        row=generate(model,tok,messages,'stream',budget,emit=monitor)
        print(json.dumps(dict(case=case,model=engine.base_name(False,hybrid),answer=tok.decode(row['ids']),
                              loop=monitor.prefix is not None,truncated=len(row['ids'])>=budget,
                              generated=len(row['ids']),**{k:row[k] for k in ('seconds','ttft_ms','prompt','peak')})),flush=True)

if __name__=='__main__':
    engine.HOME=Path(sys.argv[1]).resolve()
    for hybrid in (False,True):
        run(hybrid)
