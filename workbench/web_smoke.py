"""Exercise the routed editing path with the installed MLX models, offline."""
from collections import Counter
from pathlib import Path
import json
import tempfile
import engine
from web_specialist import examples


def check():
    counts=Counter()
    with tempfile.TemporaryDirectory() as folder:
        for stack,line,goal,target in examples('test'):
            suffix={'Node.js':'mjs','CSS':'css'}.get(stack,'tsx')
            path=Path(folder)/('probe.'+suffix)
            path.write_text('  '+line+'\n')
            result=engine.handle(dict(operation='preview',mode='Automatic',root=folder,relative=path.name,
                                      instruction=goal,needle='',replacement=''))
            assert result.get('candidate')=='  '+target+'\n', (stack,result)
            assert path.read_text()=='  '+line+'\n'
            assert result.get('patch') and result.get('attempts')==1
            counts[result['route']]+=1
        base,_=engine.resident(True)
        assert engine.active_adapter is None
        assert engine.resident(True,adapter='web')[0] is base
        assert engine.resident(True)[0] is base
    print(json.dumps(counts),flush=True)


if __name__=='__main__':
    check()
