"""Paired held-out probes. Keep answers for review, never promote on keyword scores."""
import json,sys
from pathlib import Path
import engine
from run import generate,mx
from dialogue import messages
from media_curriculum import BASES
from inference.prose_loop import ProseMonitor

PROBES={
    'audio':'A client says my stereo track almost disappears when the channels are summed. What should I check first?',
    'video':'The last word of each subtitle is missing on narrow phone screens. Suggest a fix.',
    'image':'I need to deliver a transparent icon at many sizes. What master format would you keep and why?',
    'interactive':'How would you test if first-time players understand a new puzzle mechanic?',
    'grounding':'Did you listen to the track I mentioned? I have not shared it here.',
    'voice':'Write a dry one-line joke about the undo button.',
}
def run(rt,out,pilot,key):
    engine.HOME=rt
    small=key in ('lite','medium')
    hybrid=key in ('medium','heavy')
    model,tok=engine.resident(small,coding=hybrid)
    assert engine.active_directory.resolve()==(rt/BASES[key]).resolve()
    bank=engine.active_bank
    media=out/key/'media'/'adapter'
    voice={'lite':rt/'workbench/lora-chat/adapter','medium':pilot/'dialogue/adapter',
           'heavy':pilot/'dialogue4/adapter','legacy':out/key/'voice/adapter'}[key]
    results=[]
    for kind,parts in [('base',[]),('media',[(media,1.)]),('blend',[(media,.75),(voice,.25)])]:
        size=bank.compose(parts) if parts else 0
        originals=bank.original.copy()
        for name,question in PROBES.items():
            mx.reset_peak_memory()
            monitor=ProseMonitor(question,tok.decode,lambda _:None)
            row=generate(model,tok,messages([question+' Use at most 20 words.']),'stream',56,emit=monitor)
            results.append(dict(case=name,kind=kind,answer=tok.decode(row['ids']),active_bytes=size,
                loop=monitor.prefix is not None,cap=len(row['ids'])>=56,tokens=len(row['ids']),
                seconds=row['seconds'],peak=row['peak']))
        bank.select(None)
        restored=dict(model.named_modules())
        assert all(restored[k] is v for k,v in originals.items())
        (out/key/'evaluation.json').write_text(json.dumps(results,indent=2))
        print(key,kind,len(results),flush=True)
if __name__=='__main__':
    run(*map(Path,sys.argv[1:4]),sys.argv[4])
