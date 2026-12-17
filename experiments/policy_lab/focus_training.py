"""Separate compact evidence retrieval adapters for engineering roles."""
from pathlib import Path
import random,json,sys
import dialogue
from role_training import FEATURES
ROUTES={
'implementation':{
 'definition':'definition|function body|class definition|actual implementation|symbol declaration|where is it defined|locate the method|which module implements',
 'caller':'who invokes|trace the call chain|entry point|find callers|follow execution|who calls|where does execution start|trace the route',
 'state':'where is it saved|persistence|state updates|storage|where is data written|cached value|changing state|trace mutations',
 'failure':'exception path|why does it fail|root cause|investigate a crash|trace an error|debug failure|throw site|failure handling'},
'tests':{
 'unit':'unit test|assertion|expected result|focused check|verify the function|smallest test|test method|coverage',
 'integration':'end to end|integration test|through the whole stack|API request|workflow test|smoke test|full system|across components',
 'fixture':'fixtures|sample inputs|mocks|stubs|setup data|test helpers|test doubles|teardown',
 'regression':'regression test|reproduce the bug|previous failure|red test|prevent recurrence|failing case|test a fix|failure reproduction'},
'review':{
 'bounds':'off by one|empty inputs|boundary condition|index limits|range error|edge values|upper limit|out of bounds',
 'concurrency':'race condition|thread safety|async safety|parallel operations|deadlock|concurrent changes|locks|simultaneous updates',
 'cleanup':'resource leaks|cleanup|release memory|file handles|teardown|lifetime|disposal|resource usage',
 'errors':'failed requests|error handling|unexpected failures|retry policy|exceptions|invalid input|fallback|malformed data'}}
def prepare(dest,rt):
    for name,groups in ROUTES.items():
        path=dest/name
        dialogue.prepare(path,rt/'model-fast')
        for split in ['train','valid']:
            pairs=[]
            for key,phrases in groups.items():
                for phrase in phrases.split('|')[:-1] if split=='train' else phrases.split('|')[-1:]:
                    for subject in FEATURES if split=='train' else ['export process','article pipeline']:
                        for pattern in ['Inspect {} for {}','Look for {} in {}','What about {} in {}?','{}: check {}']:
                            q=pattern.format(subject,phrase) if pattern.startswith(('Inspect','{}')) else pattern.format(phrase,subject)
                            pairs.append(('Evidence focus: '+q,key))
            random.Random(371).shuffle(pairs)
            with (path/(split+'.jsonl')).open('w') as f:
                for q,a in pairs:
                    print(json.dumps(dict(messages=[dict(role='user',content=q),dict(role='assistant',content=a)])),file=f)
        cfg=json.loads((path/'run.yaml').read_text())
        cfg.update(batch_size=3,iters=88,steps_per_eval=88,save_every=88,max_seq_length=72,learning_rate=.00012)
        (path/'run.yaml').write_text(json.dumps(cfg))
if __name__=='__main__':prepare(*map(Path,sys.argv[1:]))
