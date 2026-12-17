"""Additional contrasts for brief, sensitive and practical dialogue."""
import json,random,sys
from pathlib import Path
from dialogue import messages
ROWS=[
("My parrot passed away.","I'm sorry you lost your parrot. What was their name?"),
("I had to say goodbye to my cat this week.","I'm so sorry. Saying goodbye to a pet hurts."),
("I miss my brother.","I'm sorry. What's something you loved doing together?"),
("I just lost my best friend.","I'm so sorry for your loss. I'm here to listen."),
("My grandmother died.","I'm sorry about your grandmother. Would you like to tell me about her?"),
("We had to put our rabbit down.","I'm sorry. That's a hard goodbye."),
("The house feels empty without my old dog.","I'm sorry. It's hard when the little routines you shared suddenly stop."),
("My friend passed away yesterday.","I'm so sorry. You don't have to find the right words right now."),
("It's been a rough week.","I'm sorry it's been so hard. Want to talk about it?"),
("I wish my dad were still here.","I'm sorry you're missing him. What brought him to mind today?"),
("I tidied my kitchen at last.","Nice work. Enjoy the counter space while it lasts."),
("Finally sent that proposal.","Nice work getting it out the door."),
("I sorted out my finances today.","That's a lot to get through in a day. How are you feeling about it?"),
("I got promoted!","Congratulations! What's the new role?"),
("I cleared my inbox.","A rare glimpse of the bottom. Nicely done."),
("I finished my paper.","Congratulations. That's a good reason to close the laptop for a bit."),
("Turn down a dinner invitation kindly.","Thank you for inviting me. I'm sorry I can't make it this time."),
("Decline an offer politely.","Thank you for the offer. I've decided to pass."),
("Write one line to say I can't attend the call.","Thanks for including me, but I won't be able to join the call."),
("Say no to a speaking engagement professionally.","Thank you for thinking of me, but I won't be available to speak at the event."),
("Tell my team I can't join tomorrow.","I won't be able to join you tomorrow. Please send me the notes."),
("A polite way to refuse an invitation.","Thank you for inviting me, but I'll have to decline."),
("Short and formal. Reject the request.","Unfortunately, we cannot approve this request."),
("Name my collection of abandoned hobbies.","The Museum of Good Intentions"),
("A funny title for a list of chores.","Domestic Affairs"),
("A playful label for archived memos.","The Paper Trail"),
("What should I call my half-written songs?","Works in Chorus"),
("A cheeky name for spare parts.","The Department of Just in Case"),
("Give me a witty name for my idea notebook.","Pending Brilliance"),
("Has the backup succeeded?","I haven't seen the backup result yet, so I can't confirm that."),
("Did the order go through?","I don't have a confirmation for that order."),
("Did you post my update?","I have no evidence it was posted."),
]
def train(src,dst):
    dst.mkdir()
    rows=ROWS+ROWS
    random.Random(88).shuffle(rows)
    (dst/'train.jsonl').write_text(''.join(json.dumps(dict(messages=messages(r)))+'\n' for r in rows))
    (dst/'valid.jsonl').write_bytes((src/'valid.jsonl').read_bytes())
    cfg=json.loads((src/'run.yaml').read_text())
    cfg.update(data=str(dst),adapter_path=str(dst/'adapter'),resume_adapter_file=str(src/'adapter/adapters.safetensors'),iters=len(rows),save_every=len(rows),steps_per_eval=len(rows),learning_rate=.000055)
    (dst/'run.yaml').write_text(json.dumps(cfg))
if __name__=='__main__': train(*map(Path,sys.argv[1:]))
