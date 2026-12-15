import json,statistics,time
from engine import HOME
from run import generate,load,mx
from inference.adapter_bank import AdapterBank
from code_specialist import prompt,LANGS
from inference.metal_attention import enable
sets=[('Accept ages 21 and over.','>=','>'),('Reject values of 21 or more.','<','<='),('21 should be the highest valid age.','<=','<'),('Only accept values greater than 21.','>','>=')]
cases=[]
for lang,fmt in zip(LANGS.values(),['if age %s 21:','return age %s 21;','const ok = age %s 21;','if age %s 21','require(age %s 21, "age");','if age %s 21 {']):
    for goal,expected,old in sets: cases.append((lang,fmt%old,goal,expected))
for goal,expected in [('Use the HTTP method key for this span.','http.request.method'),('Apply the response status code attribute.','http.response.status_code'),('Tag the URL path.','url.path'),('Use the server address key.','server.address')]:
    cases.append(('OpenTelemetry','trace.set_attribute("request.data", data)',goal,expected))
if 'fresh' in __import__('sys').argv:
    cases=[]
    for lang,fmt in zip(LANGS.values(),['return balance %s 57','return balance %s 57;','const canPay = balance %s 57;','ok = balance %s 57','require(balance %s 57);','let valid = balance %s 57;']):
        for task,op,prior in [('Allow a minimum balance of 57.','>=','>'),('Set the maximum balance to 57.','<=','<'),('Require a balance greater than 57.','>','>='),('Allow balances less than 57.','<','<=')]:
            cases.append((lang,fmt%prior,task,op))
    for task,op in [('Use the HTTP verb attribute on this span.','http.request.method'),('Set the response status code key here.','http.response.status_code'),('Use URL path for this key.','url.path'),('Set the server address attribute here.','server.address')]:
        cases.append(('OpenTelemetry','current.setAttribute("observed.value", value)',task,op))
model,tok=load('model-fast')
enable(model,True)
mx.set_cache_limit(128*1024**2)
bank=AdapterBank(model)
for label in ['base','code-v2']:
    size=bank.select(None if label=='base' else HOME/('workbench/lora-'+label+'/adapter'))
    rows=[]
    for lang,code,goal,target in cases:
        mx.reset_peak_memory()
        row=generate(model,tok,prompt(lang,code,goal),'stream',12)
        answer=tok.decode(row['ids']).strip()
        rows.append(dict(label=label,lang=lang,goal=goal,answer=answer,target=target,correct=answer==target,seconds=row['seconds'],peak=row['peak'],size=size))
        print(json.dumps(rows[-1]),flush=True)
