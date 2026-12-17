"""Diagnostic replay only. Translate old literal AST nodes equally in both checkouts."""
import json,sys,tempfile
from pathlib import Path
import harness, unseen, cohort
from lite300 import read,sha,freeze,outcome,encode

def replay(current,folder):
    harness.DATA=cohort.DATA=unseen.DATA=current/'data'
    batch=read(folder/'batch.json')
    assert sha(folder/'batch.json')==read(folder/'seal.json')['batch']
    assert sha(current/'manifest.json')==batch['source']
    meta=read(current/'manifest.json')
    db=unseen.rows()
    import hashlib
    assert hashlib.sha256(encode(db)).hexdigest()==meta['dataset']
    item,=batch['rows']
    key=item['id']
    assert sha(harness.DATA/(key+'.tgz'))==meta['archives'][key]
    row=db[key]
    assert row['repo']=='sympy/sympy'
    src='sympy/parsing/sympy_parser.py'
    assert src not in item['patch'] and src not in row['test_patch']
    values=[]
    for patch in ('',item['patch']):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            harness.extract(row,root)
            p=root/src
            before=sha(p)
            text=p.read_text()
            needle="ast.Name(id='False', ctx=ast.Load())"
            assert needle in text
            p.write_text(text.replace(needle,'ast.Constant(value=False)'))
            values.append((before,sha(p),harness.evaluate(row,root,patch)))
    assert values[0][:2]==values[1][:2]
    base,receipt=[v[2] for v in values]
    result=dict(compatibility='legacy Python literal AST',before=before,after=values[0][1],
                batch=sha(folder/'batch.json'),base=base,receipt=receipt,status=outcome(base,item,receipt))
    freeze(folder/'compatibility.json',result)
    print(result['status'],base['fail'],receipt['fail'],receipt['regression'])

if __name__=='__main__':replay(*map(Path,sys.argv[1:]))
