import os,json,time,engine,bot_agent
from pathlib import Path
from specialists import predict
from vectors import encoder
root=Path(os.environ['roles'])/'bot-v2/bot-route'
engine.HOME=Path(os.environ['rt'])
def load(small,adapter):
    model,tok=engine.resident(True)
    engine.active_bank.select(Path('lora-bot-route/adapter').resolve())
    return model,tok
def classify(q):
    return predict('bot-route','Bot intent: '+q,load,Path('..').resolve())
cases=[(q,'plan') for q in ['Set your interval to 15 minutes','Use the triage skill from now on','Each hour please check our git branch','Change the routine to report failures','Please watch this project every 20 min','Create a recurring summary of recent changes','Add an hourly reminder to review my notes','Make a bot for release updates']]+[(q,'chat') for q in ['Can you check the diff now?','When is the next reminder due?','Explain the daily reports','Please show the most recent log','What is the schedule for this bot?','Don’t change any settings','Review the current branch','Which files did we edit?']]
dev=[(q['content'][12:],a['content']) for q,a in [json.loads(line)['messages'] for line in (root/'valid.jsonl').read_text().splitlines()]]
for group in (dev,cases):
    ok=0
    for q,a in group:
        actual='plan' if bot_agent.configuration(q,classify) else 'chat'
        if actual!=a:print('miss',q,a,actual)
        ok+=actual==a
    print('combined',ok,len(group))
start=time.perf_counter()
for _ in range(20):
    for q,a in cases:float(encoder().encode([q])[0]@bot_agent.weights())
print('mean warm embedding ms',(time.perf_counter()-start)*1000/320)
