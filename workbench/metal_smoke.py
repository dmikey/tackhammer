from engine import handle
import engine
from inference.metal_attention import DirectAttention
from tempfile import TemporaryDirectory
from pathlib import Path
with TemporaryDirectory() as folder:
    root=Path(folder)
    (root/'demo.ts').write_text(''.join(f'const cacheKey{i} = "{1201+31*i}";\n' for i in range(72)))
    def ask(text,mode):
        result=handle(dict(operation='chat',root=folder,instruction=text,mode=mode,session_id='gpu-check'))
        assert result.get('answer'),result
        print(result['route'],result['answer'][:140],result.get('sources'),flush=True)
        return result
    q='Return only the numeric value of cacheKey7.'
    engine.resident(True)
    a=ask(q,'0.6B local')
    assert a['sources'][0]['start']==8
    assert type(engine.active_runtime[0].layers[0].self_attn) is DirectAttention
    engine.resident(False)
    b=ask(q,'4B local')
    assert type(engine.active_runtime[0].layers[0].self_attn) is not DirectAttention
    c=ask(q,'Automatic')
    assert all(r['answer'].strip()=='1418' for r in [a,b,c])
    assert c['sources'][0]['start']==8
