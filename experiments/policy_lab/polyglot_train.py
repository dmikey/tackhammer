"""Train a separate low-rank editor without altering Python adapters."""
import json,random,sys
from pathlib import Path
from polyglot_line import LANGUAGES,prompt

def examples(held=False):
    names='requests quota pending credit'.split() if held else 'price count amount distance score height age total size balance length time'.split()
    for language in dict.fromkeys(LANGUAGES.values()):
        for i,name in enumerate(names):
            for j,(wrong,right,goal) in enumerate([
                ('>','>=','Include equality at the lower limit.'),('<','<=','Include equality at the upper limit.'),
                ('>=','>','Require strictly greater than the threshold.'),('<=','<','Require strictly less than the threshold.'),
                ('+','-','Subtract the adjustment.'),('-','+','Add the adjustment.'),
                ('/','*','Multiply by the factor.'),('*','/','Divide by the factor.')]):
                value=(('limit','threshold','cap')[i%3] if j<4 else ('delta' if j<6 else 'factor'))
                expr=f'{name} {wrong} {value}'
                line={'Rust':expr,'Go':'return '+expr}.get(language,'return '+expr+';')
                if j<4 and i%2:
                    line={'Solidity':'require('+expr+');','Rust':'if '+expr+' {','Go':'if '+expr+' {'}.get(language,'if ('+expr+') {')
                yield language,goal,line,line.replace(wrong,right)

if __name__=='__main__':
    out,model=map(Path,sys.argv[1:])
    out.mkdir(parents=True,exist_ok=True)
    for split,held in [('train',False),('valid',True)]:
        rows=[dict(messages=[dict(role='user',content=prompt(lang,g,l)),dict(role='assistant',content=a)]) for lang,g,l,a in examples(held)]
        random.Random(87).shuffle(rows)
        (out/(split+'.jsonl')).write_text(''.join(json.dumps(row)+'\n' for row in rows))
    config=Path('lora-line/train.yaml').read_text().replace('model: model-fast','model: '+str(model)).replace('workbench/lora-line',str(out)).replace('240','120').replace('steps_per_eval: 35','steps_per_eval: 60')
    (out/'train.yaml').write_text(config)
