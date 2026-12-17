"""Development review only. Compare fixed prompts and the same quantized base."""
import json,sys
from pathlib import Path
import engine
from dialogue import messages
from run import generate,mx
from inference.prose_loop import ProseMonitor

cases={
'greeting':('I just got home after a long shift. Say hi in one sentence.',),
'followup':('The spare cable is in the blue drawer.','Got it.','Actually, I moved it to the attic.','Okay.','Where is it now?',),
'joke':('Give me a single original one-line joke about a calculator.',),
'poem':('Write two lines of free verse about a kettle at dawn.',),
'story':('Write a complete story about a lost glove in exactly two short sentences.',),
'tools':('Did the deployment finish? You have no logs or tool output.',),
'ground':('What is the name of this island? Use the source.\n[1] The island of Rakiura lies south of New Zealand.',),
'palette':('What is the average color?\nMeasured mean sRGB #D1A977, luma standard deviation 52/255.',)
}
def run(rt,out,size,scale=False):
    engine.HOME=rt
    model,tok=engine.resident(size=='medium',coding=True)
    assert model.model_type=='qwen3_5'
    bank=engine.active_bank
    voice=out/size/'adapter'
    recipes={'base':[],'voice':[(voice,1.)]}
    if size=='medium' and (out/'palette/adapter/adapters.safetensors').exists():
        recipes['art']=[(voice,.25),(out/'palette/adapter',.75)]
    if scale:
        recipes={'gentle':[(voice,.35)],'half':[(voice,.55)]}
    with (out/(size+('-scaled' if scale else '')+'.jsonl')).open('w') as f:
        for key,parts in recipes.items():
            engine.prompt_prefix.prefix.clear()
            active=bank.compose(parts) if parts else bank.select()
            for name,turns in cases.items():
                if key=='art' and name!='palette': continue
                monitor=ProseMonitor(turns[-1],tok.decode,lambda _:None)
                mx.reset_peak_memory()
                row=generate(model,tok,messages(turns),'stream',66,emit=monitor)
                print(json.dumps(dict(key=key,case=name,text=tok.decode(row['ids']),loop=monitor.prefix is not None,
                     capped=len(row['ids'])==66,seconds=row['seconds'],peak=row['peak'],active=active)),file=f,flush=True)
            bank.select()
if __name__=='__main__':run(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3], '--scale' in sys.argv)
