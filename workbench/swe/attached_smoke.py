"""Exercise approval-preserving repair previews via the actual worker path."""
from pathlib import Path
import tempfile
import harness
from engine import handle
from swe.attached import preview
with tempfile.TemporaryDirectory() as tmp:
    f=Path(tmp)/'stream.py'
    src='def stream():\n    records = {}\n    for k in range(10):\n        records[k] = k\n        yield records\n'
    f.write_text(src)
    r=handle(dict(root=tmp,relative=f.name,instruction='stream() reuses mutable state',mode='Automatic',needle='',replacement=''))
    assert 'repair LoRA' in r.get('route','') and 'yield records.copy()' in r['candidate'],str(r)[:300]
    assert f.read_text()==src
    for task in ['do not copy stream()', 'copy other()', 'change stream()']:
        assert preview(src,task,f.name,None) is None
    print(r['route'],r['validation'],r['seconds'],r['peak'])
