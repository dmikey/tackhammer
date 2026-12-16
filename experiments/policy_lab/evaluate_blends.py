"""Evaluate matched one-line proposals. Commands are compared as data and never executed."""
import hashlib
import json
from pathlib import Path
import sys
import time

import engine
from run import generate, mx
from adapter_curriculum import TASKS, samples

NEIGHBOR={'coding':'sre','sre':'coding','docker':'devops','devops':'docker','bash':'devops'}
THIRD={'coding':'bash','sre':'devops','docker':'bash','devops':'sre','bash':'docker'}
# Withhold entire operations as well as testing unseen operands of trained families.
NOVEL={
    'coding':[('Return the first element','return records[-1]','return records[0]'),
              ('Use UTF-8 when decoding','return raw.decode("ascii")','return raw.decode("utf-8")')],
    'bash':[('Append to the file instead of overwriting','report > log.txt','report >> log.txt'),
            ('Mark this variable for child processes','COLOR=blue','export COLOR=blue')],
    'docker':[('Expose the TCP port 8080','EXPOSE 3000','EXPOSE 8080'),
              ('Use the exec form of ENTRYPOINT','ENTRYPOINT /bin/start','ENTRYPOINT ["/bin/start"]')],
    'devops':[('Include all namespaces in the list','kubectl get pods','kubectl get pods --all-namespaces'),
              ('Show the rendered configuration','docker compose up','docker compose config')],
    'sre':[('Use the maximum over five minutes','min_over_time(depth[5m])','max_over_time(depth[5m])'),
           ('Report the 95th percentile','histogram_quantile(0.5, buckets)','histogram_quantile(0.95, buckets)')]
}


def digest(file):
    with file.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def exercise(domain):
    for row in samples(domain,'test'):
        q,a=row['messages']
        yield 'variants',q['content'],a['content']
    for task,source,expected in NOVEL[domain]:
        yield 'novel',f'Repair one {domain} line. Output only the corrected line.\nTask: {task}\nSource: {source}',expected


def evaluate(root):
    base=digest(engine.HOME/'model-fast'/'model.safetensors')
    if base!=(root/'base.sha256').read_text():
        raise ValueError('Base changed')
    dirs={d:root/d/'adapter' for d in TASKS}
    manifest={d:{f:digest(folder/f) for f in ('adapter_config.json','adapters.safetensors')} for d,folder in dirs.items()}
    model,tok=engine.resident(True)
    with (root/'proposals.jsonl').open('x') as log:
        for idx,d in enumerate(TASKS):
            arms=[('base',[]),('single',[(d,1.)]),('pair',[(d,.75),(NEIGHBOR[d],.25)]),
                  ('triple',[(d,.6),(NEIGHBOR[d],.2),(THIRD[d],.2)])]
            for name,parts in arms[idx%4:]+arms[:idx%4]:
                engine.prompt_prefix.prefix.clear()
                engine.active_bank.select(None)
                mx.clear_cache()
                mx.reset_peak_memory()
                start=time.monotonic()
                size=engine.active_bank.compose([(dirs[k],w) for k,w in parts]) if parts else 0
                hits={'variants':0,'novel':0}
                for i,(split,q,target) in enumerate(exercise(d)):
                    row=generate(model,tok,q,'stream',48)
                    answer=tok.decode(row['ids']).strip()
                    passed=answer==target and len(row['ids'])<48
                    hits[split]+=int(passed)
                    print(json.dumps(dict(domain=d,arm=name,split=split,index=i,answer=answer,
                                        match=passed,generated=len(row['ids']),seconds=row['seconds'])),file=log)
                log.flush()
                print(json.dumps(dict(domain=d,arm=name,weights=parts,hits=hits,elapsed=time.monotonic()-start,
                        peak=mx.get_peak_memory(),adapter_bytes=size)),flush=True)
    engine.active_bank.select(None)
    (root/'identity.json').write_text(json.dumps(dict(base=base,adapters=manifest),indent=2))


if __name__=='__main__':
    engine.HOME=Path(sys.argv[1]).resolve()
    evaluate(Path(sys.argv[2]))
