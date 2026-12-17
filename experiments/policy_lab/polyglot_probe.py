import engine,os,sys,json
from pathlib import Path
from run import generate
from polyglot_line import prompt,LANGUAGES
engine.HOME=Path(os.environ['rt'])
model,tok=engine.resident(True)
path=Path(sys.argv[1])
samples=[('Accept the threshold itself too.','rate > minimum','rate >= minimum'),('Use a strict upper bound.','depth <= maxDepth','depth < maxDepth'),('Multiply instead of dividing.','units / scale','units * scale'),('Subtract the fee.','gross + fee','gross - fee'),('Include equality at the upper limit.','duration < cutoff','duration <= cutoff'),('Require strictly greater than the threshold.','stake >= floor','stake > floor')]
for active in [False, True]:
    if active:
        engine.prompt_prefix.prefix.clear()
        engine.active_bank.select(path/'adapter')
    for lang in dict.fromkeys(LANGUAGES.values()):
        def wrap(x):
            return x if lang=='Rust' else 'return '+x+('' if lang=='Go' else ';')
        for goal,src,dst in samples:
            row=generate(model,tok,prompt(lang,goal,wrap(src)),'stream',32)
            result=engine.decoded(tok.decode(row['ids'])).strip()
            print(json.dumps(dict(lora=active,language=lang,source=src,answer=result,passed=result==wrap(dst))),flush=True)
