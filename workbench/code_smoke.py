"""Exercise automatic patch generation across the supported file types."""
import json,tempfile,time
from pathlib import Path
from engine import handle
cases=[
 ('limit.py','def ok(n):\n    return n > 40\n','Allow at least 40.','>','>='),
 ('limit.js','function ok(n) { return n > 40; }\n','Require a minimum of 40.','>','>='),
 ('limit.ts','const ok = (n: number) => n < 40;\n','Allow at most 40.','<','<='),
 ('limit.rb','def ok(n)\n  n >= 40\nend\n','Require more than 40.','>=','>'),
 ('limit.sol','function check(uint n) pure { require(n > 40); }\n','Allow at least 40.','>','>='),
 ('limit.rs','fn ok(n: u8) -> bool { n <= 40 }\n','Allow less than 40.','<=','<'),
 ('span.py','span.set_attribute("old.status", status)\n','Record the HTTP status code attribute.','old.status','http.response.status_code')]
for name,body,task,old,new in cases:
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/name
        path.write_text(body)
        start=time.perf_counter()
        r=handle(dict(root=d,relative=name,mode='Automatic',instruction=task,needle='',replacement=''))
        assert path.read_text()==body
        if 'patch' in r:
            result=handle(dict(operation='apply',root=d,relative=name,instruction=r['candidate'],reviewed_patch=r['patch'],source_hash=r['source_hash']))
            assert not result.get('error'),result
        print(json.dumps(dict(file=name,correct=path.read_text()==body.replace(old,new),time=time.perf_counter()-start,route=r.get('route'),error=r.get('error'))),flush=True)
