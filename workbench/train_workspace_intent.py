"""Train a sparse local action recommender from synthetic task contrasts."""
import itertools,json,math,random,re
from collections import defaultdict
from pathlib import Path

def features(text):
    w=re.findall('[a-z0-9]+',text.lower())
    return sorted(set(w+[' '.join(pair) for pair in zip(w,w[1:])]+['_bias']))

def dataset():
    for subject,verb,target in itertools.product(
        ['search filters','the inventory service','a new checkout','mobile settings','a dashboard','the import pipeline','offline sync','a checkout page','payment reconciliation','this project','the bug','the release'],
        ['build','implement','fix','develop','deliver','repair','code','ship','wire up','edit'],
        ['split it into tasks','set up boards','create the tickets','put it on the board','track dependencies','have the team take it','assign bots','organize a sprint','use kanban','divide it into milestones','make separate boards','break it into phases']):
        yield 'start',f'{verb} {subject} and {target}'
        yield 'start',f'Please {target} then {verb} {subject}'
        yield 'other',f'How would you {verb} {subject} and {target}?'
        yield 'other',f'Just plan {subject}, do not {verb} anything'
    for x in ['the board','our boards','this project','my tickets','my tasks','the sprint','the team','the bots','my milestones','our kanban','the dependencies']:
        for t in ['show me {}','what is blocked on {}','where are we with {}','status of {}','how are {} doing','any updates on {}','what is left on {}','give me progress on {}','what needs approval on {}','review blockers on {}','what is happening with {}','who owns {}']:
            yield 'status',t.format(x)
        for t in ['how do you manage {}','can you coordinate {}','what can you do with {}','can Tackhammer run {}','does Tackhammer support {}','how does Tackhammer work with {}','tell me about your features for {}','what can Tackhammer do with {}','can you work with {} offline']:
            yield 'help',t.format(x)
        for t in ['start work on {}','queue {} for coding','create {} and start coding','have the bots implement {}','get {} moving and build it','execute {}','create {} and build the app']:
            yield 'start',t.format(x)
        for t in ['write an article about {}','explain {}','what is {}','plan {}','tell me a story about {}','make a mockup of {}','draft a message for {}','suggest changes to {}','design {}','create {}','wait for {}','research {}']:
            yield 'other',t.format(x)
    for t in ['what can Tackhammer do','what are your capabilities Tackhammer','can Tackhammer use tools','how does Tackhammer handle failures','how does Tackhammer work offline','what can you do in Tackhammer','what is Tackhammer','what can you do with my bots','can you access my boards']:
        yield 'help',t
    for t in ['what is blocked','show blockers','what is our progress','any blockers','which tasks are pending','what tasks are waiting','show my kanban','list the open tasks']:
        yield 'status',t
    for t in ['write a story','build a board game','draw a circuit board','give me a poem','hello','can you make a website','how do APIs work','fix the form','create a launch plan','teach me to code','make a list of tasks','write a memo about the team','design a kanban board component','create a board game','draft a brief','can we discuss a project','build a task board ui','build a dashboard for tracking tasks','what is the meaning of progress','why are my tasks slow']:
        yield 'other',t
    for obj in ['that work','the last item','this','those tickets','the remaining steps','the feature','them','the next milestone']:
        for q in ['who is assigned to','who owns','who is handling','who is working on','what happened to','what remains of','who picked up','any progress with']:
            yield 'status',q+' '+obj
        for q in ['can you explain','write me a note about','describe the process for','do not start','plan only']:
            yield 'other',q+' '+obj
    for q,state in itertools.product(['what is','anything','which ones are','is anything','which jobs are'],['still open','left','waiting for review','pending approval','blocked','waiting on us','done','unfinished']):
        yield 'status',q+' '+state
    for q in ['which tools can you use','what permissions do you have','what are your features','what can you access','tell me about yourself']:
        yield 'help',q
    for verb,obj,phase in itertools.product(['implement','deliver','create','ship','build','put together'],['a service','the backend','a desktop app','the website','a plugin','a user portal'],['in stages','in milestones','using separate boards','in phases','with multiple workstreams']):
        yield 'start',f'can you {verb} {obj} {phase}'
        yield 'start',f'get our team to {verb} {obj} {phase}'
        yield 'start',f'please {verb} {obj} {phase}'
        yield 'other',f'let us discuss whether to {verb} {obj} {phase}'
    for obj in ['a plant','the race','the storm','medicine','a download','the migration of birds','civilization']:
        for verb in ['describe','analyze','tell me about','explain','what is']:
            yield 'other',f'{verb} the progress of {obj}'
    for name in ['tools','project boards','automations','bots','features','permissions']:
        for question in ['how do I use your','can your bots help with','tell me about your','where can I find your','how do your bots work with']:
            yield 'help',question+' '+name
    for state in ['a blocker','any delays','anything stuck','blocked work','risks','any outstanding tasks']:
        for q in ['is there','are there','do we have','did we hit']:
            yield 'status',q+' '+state

def train():
    rows=sorted(set((label,tuple(features(text))) for label,text in dataset()))
    labels=sorted({label for label,_ in rows})
    w={label:defaultdict(float) for label in labels}
    rng=random.Random(62)
    for epoch in range(12):
        rng.shuffle(rows)
        for label,x in rows:
            logits={k:sum(w[k].get(t,0) for t in x) for k in labels}
            exp={k:math.exp(v-max(logits.values())) for k,v in logits.items()}
            total=sum(exp.values())
            for k in labels:
                rate=.10/(1+epoch*.18)*((label==k)-exp[k]/total)
                for t in x:w[k][t]+=rate
    output={k:{t:round(v,4) for t,v in row.items() if abs(v)>.014} for k,row in w.items()}
    dest=Path(__file__).with_name('workspace-intent.json')
    dest.write_text(json.dumps(output,sort_keys=True,separators=(',',':'))+'\n')
    print(len(rows),'distinct feature sets',dest.stat().st_size,'bytes')
if __name__=='__main__':train()
