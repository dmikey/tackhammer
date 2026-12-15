from pathlib import Path
import json,sys,tempfile,time
from workspace import SourceIndex
from engine import HOME
from run import generate,load,mx
from experiments.science_bench import cases
model,tok=load(sys.argv[1])
generate(model,tok,'Hello','stream',5)
with tempfile.TemporaryDirectory() as d:
    root=Path(d)
    for case,body,_ in cases():
        if not case.startswith('key'): continue
        code,query=body.rsplit('\n',1)
        path=root/'cache.ts'
        if not path.exists():
            path.write_text(code)
            idx=SourceIndex(root)
        start=time.perf_counter()
        hits=idx.search(query,gate=True)
        assert len(hits)==1 and hits[0]['start']==int(case[3:])+1,hits
        mx.reset_peak_memory()
        row=generate(model,tok,hits[0]['text']+'\n'+query,'stream',10)
        print(json.dumps(dict(key=case,model=sys.argv[1],answer=tok.decode(row['ids']),target=str(1201+31*int(case[3:])),seconds=time.perf_counter()-start,peak=row['peak'],prompt=row['prompt'])),flush=True)
