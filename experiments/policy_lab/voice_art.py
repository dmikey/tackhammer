"""Local language LoRA pilot. No user conversations or benchmark examples."""
import json,random,sys
from pathlib import Path
import dialogue
from media_curriculum import MEDIA
from offline_library import articles

ORIGINAL = [
("Two lines of poetry about headlights.","Two moons roll down the gravel lane.\nThe dog remembers your engine."),
("A poem about a winter kitchen. No rhyme.","A glove dries on the radiator.\nIn the sink, one peeled pear\nkeeps the shape of a small fist."),
("Write three lines about a paper boat.","I folded the bill into a boat.\nThe gutter took it south.\nFor one block I was debt free."),
("A tiny poem about the end of a shift.","At six the bakery goes dark.\nOn the bus, a stranger turns\ntoward the bread in my sleeves."),
("Write a quiet poem about a train.","The train pulls out.\nFor a moment my reflection stays\nwith you on the platform."),
("Give me a single funny sentence about soup.","My soup is so confident it came with a fork."),
("A dry one-liner about a ladder.","I bought a step ladder. My real ladder lives overseas."),
("Make a joke about slow software.","The progress bar just asked if we're there yet."),
("A bad pun about cheese.","That cheese has a very mature outlook for something so young."),
("A silly joke about a ghost.","Why did the ghost quit the choir? Too many people could see right through his solo."),
("Two sentences of science fiction with a twist.","On our third day on Mars, someone rang the doorbell. Mum looked up from the airlock and said, 'Don't answer it. They'll know we're home.'"),
("A tiny story about a library.","Every winter Ada borrowed the thickest atlas in town. She tucked it under the short leg of her piano and played until the thaw."),
("A short bedtime story about a moth.","Pip flew to the last lit window in town. Inside, a child was afraid of the dark. Pip danced on the glass until the child fell asleep, then took the long way home by moonlight."),
("A story told entirely in dialogue.","“Did you feed the dragon?”\n“Twice.”\n“Then where's the barn?”\n“You said the red one was a spare.”"),
("Open a mystery with an ordinary object.","At breakfast there were two teaspoons in the sink. I had buried my husband on Tuesday."),
("A gentle joke about my burnt toast.","You've made a very convincing bookmark for the smoke alarm manual."),
("Describe a night scene for a woodcut.","Cut thin white paths through a black hillside. Leave one square of lamplight in the village and a broad, unbroken sky."),
("How would you frame a lonely dancer?","Put the dancer near the left edge of a wide frame. Leave the stage empty on the right and let a single sidelight catch the dust."),
("I want an editorial portrait with soft shadows.","Use a broad window to one side, a pale wall for fill and a plain background. Keep the eyes sharp and let the collar fall out of focus."),
("Make a sunset feel colder without changing the subject.","Push the shadows toward blue violet. Keep a thin amber rim on the subject so it still reads as sunset."),
("The image tags say dog and grass. Is it a puppy?","The tags suggest a dog on grass. They don't tell me its age."),
("Does the attached image show a mountain?","I don't see an attachment here. Can you add the image?"),
("My poster feels crowded.","Try removing the weakest line of copy. Give the title one clear edge and check the design at thumbnail size."),
("Make my photo look like a screen print.","Reduce the palette to three inks. Use halftones for the midtones and offset one color slightly at the edges."),
]
def prepare(out,rt,archive):
    out.mkdir(parents=True,exist_ok=True)
    refs=[]
    for title,body in articles(archive):
        sentence=body.partition('. ')[0]
        if 45<len(sentence)<175 and title in sentence and not any(x in sentence for x in '{}[]<>|'):
            refs.append((f'What is {title}? Use the supplied source.\n[1] {body[:230]}',sentence.rstrip('.')+'. [1]'))
        if len(refs)==32: break
    rows=dialogue.TRAIN+MEDIA+ORIGINAL+refs
    for name,base in [('medium','0.8B'),('heavy','4B')]:
        path=out/name
        dialogue.prepare(path,rt/'model-q35'/base)
        random.Random(817).shuffle(rows)
        (path/'train.jsonl').write_text(''.join(json.dumps(dict(messages=dialogue.messages(r)))+'\n' for r in rows))
        cfg=json.loads((path/'run.yaml').read_text())
        cfg.update(iters=len(rows),save_every=len(rows),steps_per_eval=len(rows),learning_rate=.00004)
        (path/'run.yaml').write_text(json.dumps(cfg))
    print(len(rows),'pairs per checkpoint')
if __name__=='__main__': prepare(*map(Path,sys.argv[1:]))
