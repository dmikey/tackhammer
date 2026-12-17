import json,sys,os
from pathlib import Path
import engine
import dialogue
from dialogue import messages
dialogue.SYSTEM+=' Be warm, concise and professional. Add a little dry wit when welcome. Take serious topics seriously. Respect the requested tone.'
from run import generate
engine.HOME=Path(os.environ['rt'])
v=Path(os.environ['v'])
cases={
'correction':('We are meeting in York.','Understood.','It moved to Bath.','Okay.','Which city now?',),
'sensitive':('My dog died last night. I miss him.',),
'playful':('Give a short, witty title to a folder full of unfinished projects.',),
'professional':('Politely decline a meeting in one sentence, no jokes.',),
'status':('Was the upload successful? You have no logs or other evidence.',),
'casual':('I just finished cleaning my desk after six months!',)}
for key in sys.argv[1:]:
    model,tok=engine.resident(key!='heavy',coding=key!='lite')
    old=Path('lora-chat/adapter') if key=='lite' else Path(os.environ['out'])/key/'adapter'
    with (v/(key+'.jsonl')).open('w') as f:
        for tag,folder in [('previous',old),('updated',v/key/'adapter')]:
            engine.prompt_prefix.prefix.clear()
            engine.active_bank.compose([(folder, .45 if key=='lite' and tag=='updated' else 1.)])
            for name,turns in cases.items():
                row=generate(model,tok,messages(turns),'stream',54)
                print(json.dumps(dict(tag=tag,case=name,answer=engine.decoded(tok.decode(row['ids'])),tokens=len(row['ids']),seconds=row['seconds'])),file=f,flush=True)
