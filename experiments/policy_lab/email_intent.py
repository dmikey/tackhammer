"""Email intent and CTA training. Hold out entire phrasings and audiences."""
import json,random,sys
from pathlib import Path
import dialogue

DATA={
'personal':('reply','Gmail draft|personal email|write back to a customer|reply in Gmail|send a thank you note|email a colleague|follow up after the interview|write a cover letter|reply to a question','a note to my friend|thank the recruiter|reply to an inquiry'),
'digest':('read','newsletter|monthly newsletter|community digest|weekly roundup|write an email bulletin|subscriber update|curated reading list|send a weekly recap','monthly news digest|share this week’s highlights|our quarterly roundup'),
'news':('details','news blast|breaking news|email announcement|public notice|press release|product update|service notice|urgent alert|important change','announce the new hours|send a news alert|policy change notice'),
'launch':('explore','campaign|product launch|marketing campaign|promotional email|new collection|launch email|announce a new product|a sales email|promote our spring sale','showcase new arrivals|tell customers about our new release|offer a discount'),
'invite':('register','event invitation|invite customers|invite subscribers to an event|open house invitation|webinar signup|registration reminder|send an RSVP request|invite my team','invite guests to the opening|request RSVPs|workshop invitation'),
'request':('review','request approval|ask for feedback|review the proposal|request comments|ask for a document review|collect feedback|survey invitation','get input on a draft|ask the team to review|feedback request')}
EXTRA={
'personal':'answer their email|respond to a support ticket|write a quick answer|respond to a pricing question|email my manager privately|acknowledge receipt|send a one-to-one message|follow up with the client|respond to a booking query|thank a mentor',
'digest':'weekly summary|best links this month|newsletter edition|recap the latest events|monthly reading recommendations|round up the top stories|this week in science|a selection of articles|a week in review|highlights from last month',
'news':'advise of a schedule update|notify everyone about closing early|post a change in opening times|announce revised guidelines|inform members of a cancellation|share a maintenance advisory|issue an outage notice|announce a relocation|report a delay|share an important deadline change',
'launch':'promote a new line|advertise a special offer|introduce our newest range|show off our latest product|tease an upcoming release|pitch a subscription|share a coupon|drive sales|market a new feature|present a limited edition',
'invite':'join us for a conference|save the date|sign up for a class|reserve a seat|encourage attendance|request attendance confirmation|gather registrations|invite people to a seminar|RSVP for dinner|book a place at our meetup',
'request':'solicit opinions|seek input on the proposal|collect comments on a design|request edits to my report|critique a manuscript|ask for suggestions|gather reactions|ask someone to proofread|get signoff on a plan|request a second opinion'}
EXTENDED={
'personal':'send a private note|write to a close relative|a quick hello to a pal|follow up with a contact|answer my pen pal|private correspondence|personal letter|a warm check-in with a former colleague|wish my teammate well|send a message to an old classmate',
'launch':'introduce the latest version to buyers|announce our new line of shoes|market this release|promote a featured item|announce a fresh collection|our new model goes on sale|launch our newest service|highlight the new catalogue|offer a trial|advertise a product demo video',
'invite':'register for a demonstration|book tickets for the show|sign up to attend|invite people to a walkthrough|reserve a spot at a live session|join a product tour|invite people to a product launch event|register for training|attend a talk|secure a seat at the preview',
'request':'ask for notes on a first version|seek feedback on unfinished copy|solicit comments from reviewers|collect ideas for a prototype|ask for input on a sketch|request editorial input|seek suggestions on a document|share a proof for corrections|review my first pass|invite critique',
'news':'service disruption|closure announcement|send a public advisory|share a change of plans|announce a new location|share a revised calendar|updated terms of service|notify of a delay|report an interruption|circulate a warning',
'digest':'recap recent news|a monthly selection of updates|a regular column of stories|summarize recent happenings|collection of staff picks|annual recap|pull together top links|a weekly selection|Friday roundup|a curated bulletin'}
def rows(held,extended=False):
    audiences=['alumni','museum patrons','coffee club'] if held else ['neighbors','volunteers','new users','teachers','developers','donors','designers','students','local shops','staff']
    for k,(cta,train,test) in DATA.items():
        for phrase in (test if held else train+"|"+EXTRA[k]+("|"+EXTENDED[k] if extended else "")).split('|'):
            for audience in audiences:
                for fmt in (['{} for {}'] if held else ['{}','{} for {}','Please prepare a {} for {}','Draft an HTML email: {} for {}']):
                    yield 'Email format and CTA JSON.\n'+fmt.format(phrase,audience),json.dumps(dict(style=k,cta=cta),separators=(',',':'))
if __name__=='__main__':
    folder,model=map(Path,sys.argv[1:3])
    resume=sys.argv[3] if len(sys.argv)>3 else None
    dialogue.prepare(folder,model)
    for split in ['train','valid']:
        pairs=list(dict.fromkeys(rows(split=='valid',bool(resume))))
        random.Random(714).shuffle(pairs)
        with (folder/(split+'.jsonl')).open('w') as f:
            for q,a in pairs: print(json.dumps(dict(messages=[dict(role='user',content=q),dict(role='assistant',content=a)])),file=f)
    cfg=json.loads((folder/'run.yaml').read_text())
    cfg.update(iters=300,batch_size=3,save_every=300,steps_per_eval=150,learning_rate=.0001,max_seq_length=96)
    if resume: cfg.update(resume_adapter_file=resume,iters=160,save_every=160,steps_per_eval=80,learning_rate=.000045)
    (folder/'run.yaml').write_text(json.dumps(cfg))
