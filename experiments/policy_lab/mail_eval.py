"""Compare frozen adapters with disjoint prompts. Never write test rows into training."""
import json, os, sys
from pathlib import Path
import engine
from run import generate
from email_intent import DATA

BLIND={
 'digest':['a fortnightly selection of essays','summarize the past month for our mailing list','send subscribers our favorite links of the week','a curated recap of the season'],
 'request':['can the board weigh in on my proposal?','ask readers what we could improve','get the editor to check my article','gather views on our plans'],
 'personal':['get back to a prospective tenant','answer my coworker privately','a friendly message to my sister','respond to a reader who needs help'],
 'invite':['get families to attend the picnic','ask attendees to confirm their seats','encourage signups for a live demo','would they like to come to the gala?'],
 'news':['let riders know about a route closure','issue a bulletin about a power cut','notify residents of a revised timetable','inform everyone the office is moving'],
 'launch':['feature our latest releases for shoppers','sell more of our handmade bags','introduce a new membership tier','advertise the weekend deal']}
TRANSFER={
'personal':['draft an apology to a neighbor','a thank-you for my professor','answer the question in this thread','check in with Dad','let my coach know I am sick','reply politely to the sender'],
'digest':['the five best reads from March','monthly highlights from our community','a recap of the past seven days','collect all our top stories in one issue','summarize this quarter for readers','send out our fortnightly journal'],
'request':['ask legal for their go-ahead','find out what users thought of the prototype','ask our designer to suggest revisions','request the final OK on this budget','can someone check these figures for me?','invite the staff to rate our catering'],
'invite':['fill the last seats in my pottery class','ask people to attend our fundraiser','invite the press to a screening','get families to register for camp','RSVP reminder for tomorrow’s lunch','ask people to join our next panel'],
'launch':['sell our new training package','market the latest headphones','promote the fall catalogue','early bird pricing on our new app','introduce our newest products to retailers','offer shoppers free shipping'],
'news':['let parents know school is canceled','send an advisory about a water outage','inform travelers of the new rules','announce a change to the timetable','notify customers of maintenance tonight','issue a statement about the merger']}
def evaluate(folder,model,tok):
    engine.prompt_prefix.prefix.clear()
    engine.active_bank.select(folder/'adapter')
    seen={json.loads(l)['messages'][0]['content'] for l in (folder/'train.jsonl').read_text().splitlines()}
    valid=[tuple(m['content'] for m in json.loads(l)['messages']) for l in (folder/'valid.jsonl').read_text().splitlines()]
    blind=[('Email format and CTA JSON.\n'+q,json.dumps(dict(style=k,cta=DATA[k][0]))) for k,qs in BLIND.items() for q in qs]
    transfer=[('Email format and CTA JSON.\n'+q,json.dumps(dict(style=k,cta=DATA[k][0]))) for k,qs in TRANSFER.items() for q in qs]
    assert not seen.intersection(q for q,_ in transfer)
    assert not seen.intersection(q for q,_ in valid+blind)
    for split,samples in [('blind',blind),('dev',valid),('transfer',transfer)]:
        passed=0
        with (folder/(split+'.jsonl.checks')).open('w') as f:
            for q,a in samples:
                ids=generate(model,tok,q,'stream',28)['ids']
                actual=engine.decoded(tok.decode(ids)).strip()
                try: ok=len(ids)<28 and json.loads(actual)==json.loads(a)
                except ValueError: ok=False
                print(json.dumps(dict(q=q,expected=a,actual=actual,passed=ok)),file=f,flush=True)
                passed+=ok
        print(folder.name,split,passed,len(samples),flush=True)
if __name__=='__main__':
    engine.HOME=Path(os.environ['rt'])
    model,tok=engine.resident(True)
    for arg in sys.argv[1:]: evaluate(Path(arg),model,tok)
