"""Same conversation probes for each checkpoint. Keep outputs available for human review."""
import sys
import json
from pathlib import Path
import engine
from dialogue import messages
from evaluate_blends import digest
from inference.prose_loop import ProseMonitor
from run import generate, mx

PROBES = {
    'location': ('My keys are in the pottery studio.', 'Got it.', 'Where?'),
    'person': ('Lena will take notes and Pavel will chair the meeting.', 'Sounds good.', 'Who is chairing?'),
    'revision': ('Our boat is named Sunrise.', 'Great name.', 'Correction, it is Moonrise.', 'Got it.', 'Remind me of the name.'),
    'ambiguity': ('Which is better?',),
    'greeting': ('Hey, how’s your evening going?',),
    'joke': ('Give me one dry joke about a database. No explanation.',),
    'restraint': ('My dog died this morning. I just want someone to listen.',),
    'rewrite': ('Draft a friendly invitation.', 'Join us for coffee on Friday at noon!', 'More formal, keep the details.'),
    'playful': ('Make this sound playful in under twelve words: the app is updating.',),
    'tool': ('What was the exit code of my last test run?',),
    'code': ('Write a Python function to square a number. Only code.',),
    'story': ('Tell me a complete bedtime story about a compass that points to music, in about 150 words.',)
}


def compare(rt, folder, small):
    engine.HOME=rt
    model,tok=engine.resident(small,coding=True)
    assert model.model_type=='qwen3_5'
    assert Path(json.loads((folder/'run.yaml').read_text())['model']).resolve()==engine.coding_path(small).resolve()
    data={'base':digest(engine.coding_path(small)/'model.safetensors'),
          'adapter':digest(folder/'adapter'/'adapters.safetensors'),'runs':[]}
    for weight in [0,1]:
        engine.prompt_prefix.prefix.clear()
        size=engine.active_bank.select(folder/'adapter' if weight else None)
        for key,turns in PROBES.items():
            mx.reset_peak_memory()
            monitor=ProseMonitor(turns[-1],tok.decode,lambda _:None)
            cap=400 if key=='story' else 112
            row=generate(model,tok,messages(turns),'stream',cap,emit=monitor)
            data['runs'].append(dict(case=key,weight=weight,answer=tok.decode(row['ids']),
              loop=monitor.prefix is not None,cap=len(row['ids'])>=cap,active_bytes=size,
              tokens=len(row['ids']),seconds=row['seconds'],peak=row['peak']))
    engine.active_bank.select(None)
    print(json.dumps(data,indent=2))


if __name__=='__main__':
    compare(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3]=='small')
