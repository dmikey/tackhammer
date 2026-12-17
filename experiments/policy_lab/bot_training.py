"""Intent proposals only. The classifier has no authority to run a tool."""
import os,json,random
from pathlib import Path
from vectors import encoder
import numpy as np
dest=Path(os.environ['roles'])/'bot-route'
dest.mkdir(exist_ok=True,parents=True)
prompts={
'plan':['schedule {x} {t}','change your routine to {x} {t}','set a timer to {x} {t}','remind me to {x} {t}','{t} please {x}','use the {s} skill for {x}','configure a bot to {x}','add {s} to your skills','switch your schedule to run {t}','create a routine for {x}','{x} {t}','bind the {s} skill','make this a recurring job {t}','start checking {t}','enable {s} for this bot','change the interval to {t}'],
'chat':['do not {x} {t}','why do you {x} {t}?','can you explain how to {x}?','{x} now','please {x}','what changed since yesterday?','what is a {s} skill?','how often do you {x}?','show me your schedule','does it run {t}?','how would I automate this {t}?','never schedule {x}','summarize the last result','explain what {s} does','tell me about {x}','what would happen if I {x} {t}?']}
prompts['chat'] += ['can you {x} just for now','only {x} this time','display my {s} schedule','explain the schedule for {s}','show the current {s} routine','describe your {s} timer','tell me when you {x}','list recent {s} updates','show the last {s} changes','how often is {s} running?','is this {s} routine working?','what is your {s} schedule?','{x} for me today']
prompts['plan'] += ['make a new {s} routine','schedule it {t}','repeat that {t}','switch to {t}','use {s} from now on','set up a repeating job to {x}','assign the {s} skill','bind {s} to the bot','attach {s} to this job','run that {t} instead']
actions=['compare branches','read the inbox','fetch a report','check the server','list git changes','check the build','summarize changes','review recent commits','say good morning','inspect the repo','report new files','check git status','track the release','summarize the diff','prepare a briefing','write a report','list tasks']
times=['every morning','every ten minutes','every 5 minutes','every hour','daily','each week','every two days','every 30 min']
names=['morning','monthly','nightly','release','audit','git','notes','reviewer','planning','code-review','writer','summary','triage','devops']
rng=random.Random(430)
rows=[]
for label,templates in prompts.items():
    strings={template.format(x=x,t=t,s=s) for template in templates for x in actions for t in times for s in names}
    strings.update("Could you "+s for s in list(strings) if not s.endswith("?"))
    rows.extend((text,label) for text in rng.sample(sorted(strings),950))
rng.shuffle(rows)
assert len(set(t for t,l in rows))==len(rows)
checks=[(q,'plan') for q in ['Start a reminder every 45 minutes to inspect the dashboard','Give me a digest each afternoon','Change your cadence to hourly','Please add the finance skill','Run the status report every three hours','Set up a bot that watches commits','Make this happen every Friday','Connect the markdown skill to this routine']]+[(q,'chat') for q in ['Why is the job scheduled every day?','What files changed recently?','Do not schedule anything','Describe the weekly schedule','Check my branch just this once','How do timers work?','Show the latest commits','What was the previous result?']]
for name,data in [('train',rows),('valid',checks)]:
    (dest/(name+'.jsonl')).write_text(''.join(json.dumps(dict(messages=[dict(role='user',content='Bot intent: '+q),dict(role='assistant',content=l)]))+'\n' for q,l in data))
cfg={'train': True, 'fine_tune_type': 'lora', 'num_layers': 8, 'lora_parameters': {'rank': 8, 'scale': 12.0, 'dropout': 0.0, 'keys': ['self_attn.q_proj', 'self_attn.v_proj', 'mlp.up_proj']}, 'batch_size': 4, 'iters': 240, 'learning_rate': 0.00012, 'max_seq_length': 72, 'mask_prompt': True, 'grad_checkpoint': True, 'steps_per_report': 8, 'steps_per_eval': 120, 'val_batches': 4, 'save_every': 240, 'seed': 904}
cfg['model']=str(Path(os.environ['rt'])/'model-fast')
cfg.update(data=str(dest),adapter_path=str(dest/'adapter'),iters=180,save_every=180,steps_per_eval=180)
(dest/'run.yaml').write_text(json.dumps(cfg))
model=encoder()
x=np.vstack([model.encode([q for q,l in rows[i:i+64]]) for i in range(0,len(rows),64)])
y=np.array([1 if l=='plan' else -1 for q,l in rows])
w=np.linalg.solve(x.T@x+np.eye(x.shape[1]),x.T@y)
scores=model.encode([q for q,l in checks])@w
print('embedding validation',sum((score>0)==(l=='plan') for score,(_,l) in zip(scores,checks)),len(checks))
(dest/'weights.json').write_text(json.dumps(w.round(6).tolist()))
