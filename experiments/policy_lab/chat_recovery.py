"""Offline fault injection. Only the repetitive first decode is synthetic."""
from pathlib import Path
import json
import sys
from unittest.mock import patch
import engine
import run


def check(inject):
    calls=[]
    generate=run.generate

    def tracked(model,tok,messages,mode,limit,**kw):
        calls.append(getattr(model,'model_type',None))
        if not inject or len(calls)>1:
            return generate(model,tok,messages,mode,limit,**kw)
        lead=tok.encode('A child found a curious object in the garden. The light in its center grew brighter.\n',add_special_tokens=False)
        repeat=tok.encode('It spun in the air and glowed softly as the child watched. '*5,add_special_tokens=False)
        assert 48<len(repeat)<=192
        tokens=lead+repeat*6
        for i in range(1,len(tokens)+1):
            if kw['emit'](tokens[:i]) is False:
                return {'ids':tokens[:i]}
        raise AssertionError('Runaway generation was not stopped')

    with patch.object(run,'generate',tracked):
        result=engine.local_chat(dict(instruction='Write a complete short bedtime story in four sentences about a glowing ball.',
                                      mode='Automatic',session_id='story-check',root='',history=[],network_allowed=False))
    assert len(calls)==1+int(inject) and calls[0]=='qwen3_5'
    assert result['answer'] and not result['truncated'] and 'Generation stopped' not in result['answer']
    if inject:
        assert result['route']=='Qwen3 4B' and 'spun in the air' not in result['answer']
    return dict(injected=inject,models=calls,route=result['route'],answer=result['answer'],seconds=result['seconds'])


if __name__=='__main__':
    engine.HOME=Path(sys.argv[1]).resolve()
    print(json.dumps([check(False),check(True)],indent=2))
