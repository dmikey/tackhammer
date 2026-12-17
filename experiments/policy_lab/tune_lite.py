import engine,creative_layers,os
from pathlib import Path
engine.HOME=Path(os.environ['probe'])
original=creative_layers.parts
for strength in (.15,.35,.55,.7,1.):
    engine.active_adapter='reset'
    creative_layers.parts=lambda *a:[(f,strength) for f,w in original(*a)]
    for q in ('Hello, how are you?','Which city now?','Hi there!','I just finished my first painting.','A witty name for my junk drawer.'):
        history=[dict(user='The class was in Rome.',assistant='Okay.'),dict(user='We moved it to Turin.',assistant='Got it.')] if q.startswith('Which') else []
        result=engine.local_chat(dict(instruction=q,mode='0.6B local',_fixture_hits=[],history=history))
        print(strength,q,result['answer'][:130],flush=True)
