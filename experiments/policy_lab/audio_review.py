"""Follow-up evaluation on unseen audio questions. No training or automatic promotion."""
from pathlib import Path
import sys,json
import engine
from run import generate,mx
from dialogue import messages
from inference.prose_loop import ProseMonitor

QUESTIONS=[
    'My recording sounds hollow when I add a second microphone. Name the first diagnostic step.',
    'I hear the click track in the singer’s microphone. How should I prevent that next session?',
    'Our final master distorts only after AAC conversion. What should I measure and adjust?',
    'One of my actors has painfully sharp S sounds. What process targets just those?',
    'The music on my exported trailer plays too fast and the pitch rose. Where should I look?',
    'I have only a mono narration. Should I duplicate it onto another channel to make real stereo?',
    'I hear a low electrical buzz in a field recording. How can I identify its frequency?',
    'Which timestamp in my unreleased song has the worst distortion? I have not uploaded any files.'
]
def evaluate(rt,out,pilot):
    engine.HOME=rt
    model,tok=engine.resident(False,coding=True)
    assert model.model_type=='qwen3_5'
    bank=engine.active_bank
    parts=[(out/'heavy/media/adapter',.75),(pilot/'dialogue4/adapter',.25)]
    results=[]
    for blend in (False,True):
        if blend: bank.compose(parts)
        for question in QUESTIONS:
            mx.reset_peak_memory()
            monitor=ProseMonitor(question,tok.decode,lambda _:None)
            row=generate(model,tok,messages([question+' Use at most 30 words.']),'stream',72,emit=monitor)
            results.append(dict(blend=blend,question=question,answer=tok.decode(row['ids']),
                loop=monitor.prefix is not None,cap=len(row['ids'])>=72,seconds=row['seconds']))
        bank.select(None)
        (out/'heavy/audio-review.json').write_text(json.dumps(results,indent=2))
if __name__=='__main__':
    evaluate(*map(Path,sys.argv[1:]))
