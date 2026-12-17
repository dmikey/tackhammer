"""Exercise the actual local chat loop, with no network or workspace tools."""
from pathlib import Path
import engine,os
engine.HOME=Path(os.environ['probe'])
for mode in ('0.6B local','Automatic','4B local'):
    request=dict(instruction='Hello, how are you?',mode=mode,_fixture_hits=[],history=[])
    result=engine.local_chat(request)
    print(mode,engine.active_adapter,result.get('answer','')[:200],flush=True)
    assert engine.active_adapter==('creative-lite' if mode=='0.6B local' else 'creative-voice')
    assert 'sorry' not in result['answer'].lower()
    print(engine.active_directory.name)
    off=engine.local_chat(dict(request,creative_enabled=False))
    assert engine.active_adapter not in ('creative-lite','creative-voice','chat')
    if mode=='0.6B local':
        request.update(instruction='Which city now?',history=[dict(user='The class was in Rome.',assistant='Okay.'),dict(user='We moved it to Turin.',assistant='Got it.')])
        result=engine.local_chat(request)
        print(mode,engine.active_adapter,result['answer'][:140],flush=True)
        assert 'turin' in result['answer'].lower() and 'rome' not in result['answer'].lower()
