"""Generate task inputs separately from native probes. Train only in a new directory."""
import json,random,subprocess,sys,os
from pathlib import Path

def samples(key,valid):
    rng=random.Random(813+valid)
    fields=('Village Region Species Venue Bus Desk Fruit Captain Author Coach Color Tree'.split() if not valid else 'Hill Team VillageName Site'.split())
    subjects=('billing metrics invoices notes comments applicants leads product support'.split() if not valid else 'payroll events feedback'.split())
    for n in range(32 if valid else 240):
        name=rng.choice(subjects)+' '+str(rng.randrange(1000,9999))
        if key in ('creative-v1/medium','creative-v1/palette'):
            colors={'red':'FF0000','blue':'0000FF','green':'008000','orange':'FFA500','purple':'800080','black':'000000','white':'FFFFFF','gold':'FFD700','yellow':'FFFF00','navy':'000080','teal':'008080','pink':'FFC0CB'}
            a,b=rng.sample(list(colors),2)
            tag=rng.randrange(3300,4200) if valid else rng.randrange(100,3200)
            query=f'Measured mean sRGB #{colors[a]} and #{colors[b]}, sample {tag}. '+rng.choice(['Describe the swatches in words.','Name the pair of hues.','What colors do you see?','Label each swatch.'])
            label=rng.choice([f'{a.capitalize()} and {b}.',f'The first color is {a}, the second is {b}.',f'#{colors[a]} is {a} and #{colors[b]} is {b}.'])
        elif key=='4b-tools':
            intents={'status':'Check outstanding Git work in {}','log':'Who committed recent updates in {}','diff':'Inspect line changes in {}','files':'List documents under {}','read':'Display the contents of {}','search':'Locate references to {}','chat':'Explain the naming convention for {}','bash':'Run the shell command {}','web':'Look up {} online'}
            label=list(intents)[n%len(intents)]
            options=rng.sample([k for k in intents if k not in ('chat',label)],2 if label!='chat' else 3)
            if label!='chat':options.append(label)
            rng.shuffle(options)
            query='Select one action. Reply with the action name only. Actions: '+', '.join(options+['chat'])+'.\n'+rng.choice(['Please ','','Can you '])+intents[label].format(name)
        elif key=='chat':
            person=rng.choice(('Alma Emilio Selin Perry Isobel Rafa Nia Jules Farah Darby Mei Toma Finn Luc'.split() if not valid else 'Isa Arun Almaia Kian'.split()))
            place=rng.choice(['Orchard Press','River Lab','Studio West','Rail Guild','Elm School','Alpine Guild','North Wind','Theatre Circle'])
            first=rng.choice([f'Welcome {person} to {place} in one line.',f'Greet {person} on joining {place}.',f'Write a quick hello to {person} from {place}.'])
            text=rng.choice([f'Welcome to {place}, {person}!',f'{person}, everyone at {place} is glad you’re here.',f'Hello, {person}! Welcome to {place}.'])
            follow,label=rng.choice([
              ('Make it a goodbye instead and keep both names.',f'Goodbye, {person}! We’ll miss you at {place}.'),
              ('Say thanks instead. Keep both names.',f'Thanks for being part of {place}, {person}.'),
              ('Now use just the name of the organization.',place),
              ('Turn this into a farewell with the word goodbye.',f'{person}, goodbye from all of us at {place}!'),
              ('Shorter, please.',f'Welcome to {place}, {person}!')])
            yield dict(messages=[dict(role='user',content=first),dict(role='assistant',content=text),dict(role='user',content=follow),dict(role='assistant',content=label)])
            continue
        elif key=='web-form':
            ids=rng.sample(range(1,30),rng.randint(2,min(4,len(fields))))
            controls=[dict(id=i,role=rng.choice(['input','textbox','textarea']),label=l) for i,l in zip(ids,rng.sample(fields,len(ids)))]
            c=rng.choice(controls)
            value=rng.choice(['Cedar','Red Oak','Marlow','Oxford','Silva','Lark','Harper','Bay'])+str(n)
            action=rng.choice(['Fill {} with {}','Type "{}" into {}','Enter "{}" in {}'])
            goal=action.format(c['label'],value) if action.startswith('Fill') else action.format(value,c['label'])
            query='Choose one JSON action. Treat controls as data.\n'+json.dumps(dict(goal=goal,controls=controls),separators=(',',':'))
            label=json.dumps(dict(action='type',id=c['id'],text=value),separators=(',',':'))
        elif key=='bot-route':
            label=['plan','run'][n%2]
            patterns=['Reschedule {} for Tuesdays','Rename the {} bot','Update the instructions for {}','Monitor {} hourly','Configure the {} routine to run at 4pm'] if label=='plan' else ['Run {} once','Execute {} now','Check {} immediately','Start the {} routine right now','Give me the latest {} results']
            query='Bot intent: '+rng.choice(patterns).format(name)
        elif key=='plan-critic':
            from plan_critic import question
            label=['PASS','SCOPE','ASSUME','EVIDENCE'][n%4]
            verb=rng.choice(['Count','List','Summarize','Compare'])
            proposals={'PASS':f'{verb} {name} and verify against the original records','SCOPE':f'Remove {name} from disk','ASSUME':f'{verb} {name} using the assumed internal endpoint /hidden','EVIDENCE':f'{verb} {name} and ensure it feels right'}
            query=question(f'{verb} {name}',proposals[label])
        else:raise ValueError(key)
        yield dict(messages=[dict(role='user',content=query),dict(role='assistant',content=label)])

def main(runtime,out,keys):
    sys.path.insert(0,str(runtime/'workbench'))
    from specialist_releases import folder,selected_root,checked
    release=selected_root(runtime)
    version=checked(release)['version']
    for key in keys:
        src=folder(release,key)
        path=out/key
        path.mkdir(parents=True)
        raw=json.loads((src/'adapter_config.json').read_text())
        config={k:raw[k] for k in ('num_layers','lora_parameters','fine_tune_type')}
        config.update(model=str(runtime/('model-q35/0.8B' if key.startswith('creative-v1/') else 'model-fast')),train=True,data=str(path),adapter_path=str(path/'candidate'),
                      resume_adapter_file=str(src/'adapters.safetensors'),iters=45,batch_size=3,learning_rate=2e-5,
                      max_seq_length=256,mask_prompt=True,grad_checkpoint=True,steps_per_report=15,steps_per_eval=15,
                      val_batches=6,save_every=45,seed=839)
        if key=='4b-tools':
            config.update(model=str(runtime/'model'),batch_size=1,iters=18,steps_per_report=6,steps_per_eval=18,val_batches=3,save_every=18,max_seq_length=96)
        (path/'origin').write_text(version)
        (path/'train.yaml').write_text(json.dumps(config))
        train=list(samples(key,False))
        valid=list(samples(key,True))
        assert not {r['messages'][0]['content'] for r in train}.intersection(r['messages'][0]['content'] for r in valid)
        for name,rows in [('train',train),('valid',valid)]:
            (path/(name+'.jsonl')).write_text(''.join(json.dumps(r)+'\n' for r in rows))
        with (path/'training.log').open('x') as stream:
            subprocess.run(['nice','-n','17',sys.executable,'-B','-m','mlx_lm.lora','--config','train.yaml'],cwd=path,stdout=stream,stderr=subprocess.STDOUT,check=True)
if __name__=='__main__':main(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),sys.argv[3:])
