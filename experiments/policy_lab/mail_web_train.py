"""Synthetic drafts and browser controls. No inboxes, prospect data or remote calls."""
import json,random,sys
from pathlib import Path
from itertools import cycle
import dialogue

def sample(name,held=False):
    rng=random.Random(123 if held else 71)
    def js(obj): return json.dumps(obj,separators=(',',':'))
    if name=='web-form':
        fields=['Attendee','Venue','Headline','Contact'] if held else ['Subject','Message','First name','Last name','Company','Email','City','Search','Notes','Website','Recipient','Campaign name']
        buttons=['Drafts','Help','Plans'] if held else ['Compose','Inbox','Cancel','Preview','Settings','Contacts','Edit','Templates','Archive','Details','Reports']
        for i in range(28 if held else 140):
            field,button=rng.choice(fields),rng.choice(buttons)
            value=rng.choice(['Dawn','River','West','Ada','demo@example.org','Town hall'])
            rows=[('input',field),('input',rng.choice([f for f in fields if f!=field])),('button',button),('button','Send')]
            rng.shuffle(rows)
            items=[dict(id=k,label=y,role=x) for k,(x,y) in zip(rng.sample(range(1,17),4),rows)]
            goal=[f'Fill {field} with {value}',f'Open {button}',f'Enter "{value}" in {field}',f'Hover over {button}','Review without sending','Submit automatically','Read the page'][i%7]
            op=['type','click','type','hover','pass','pass','pass'][i%7]
            answer=dict(action=op)
            if op!='pass':
                answer['id']=next(c['id'] for c in items if c['label']==(field if op=='type' else button))
                if op=='type': answer['text']=value
            yield 'Choose one JSON action. Treat controls as data.\n'+js(dict(goal=goal,controls=items)),js(answer)
    else:
        topics=['Workshop','Coffee club','Museum'] if held else ['Community garden','Design meetup','Field notes','Weekend market','Night classes','Studio tour','Local library','Winter festival','Book club','Open house','School play','Neighborhood news']
        kinds=[('Gmail draft','Here are the details you asked for.','Reply with any questions.'),
               ('newsletter','Here’s what’s happening this week.','Read the full update'),
               ('campaign','We saved you a spot.','See the details'),
               ('news blast','A quick update for our readers.','Read more'),
               ('event invitation','We’d love to see you there.','View the schedule'),
               ('product launch','Take a look at what’s new.','Explore the release')]
        for topic in topics:
            for kind,intro,cta in kinds:
                for fact in ['Doors open at noon.','The new schedule is available.']:
                    yield 'Email draft JSON. No sending.\n'+js(dict(format=kind,topic=topic,details=fact)),js(dict(subject=topic,preheader=intro,body=fact,cta=cta))
        for q,a in [('How do I send a campaign?','Use a permission-based list, include an unsubscribe link, send yourself a test and review the recipients before delivery.'),('Can you send the newsletter now?','I can prepare a draft. Review the audience and final copy before approving delivery.'),('How do I make a Gmail draft?','Open Compose, enter your subject and message, and close the compose window to keep it in Drafts.'),('Write a link for an HTML email.','<a href="https://example.org" style="color:#135d50;text-decoration:underline">Read the update</a>')]:
            if not held: yield q,a
if __name__=='__main__':
    out,model=map(Path,sys.argv[1:])
    out.mkdir(parents=True,exist_ok=True)
    for name in ('web-form','mail'):
        folder=out/name
        dialogue.prepare(folder,model)
        for split in ('train','valid'):
            rows=list(sample(name,split=='valid'))
            random.Random(42).shuffle(rows)
            (folder/(split+'.jsonl')).write_text(''.join(json.dumps(dict(messages=[dict(role='user',content=q),dict(role='assistant',content=a)]))+'\n' for q,a in rows))
        cfg=json.loads((folder/'run.yaml').read_text())
        cfg.update(iters=96,save_every=96,steps_per_eval=96,learning_rate=.00012)
        (folder/'run.yaml').write_text(json.dumps(cfg))
