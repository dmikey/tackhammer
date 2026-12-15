"""Run each read-only specialist and a final grounded answer."""
import json
import subprocess
import tempfile
from pathlib import Path
from engine import handle

with tempfile.TemporaryDirectory() as directory:
    root=Path(directory)
    subprocess.run(['/usr/bin/git','init','-q'],cwd=root,check=True)
    (root/'billing.py').write_text('def invoice_total(amount):\n    return amount + 17\n')
    (root/'test_billing.py').write_text('def test_invoice_total():\n    assert invoice_total(3) == 20\n')
    result=handle(dict(root=directory,relative='',mode='4B local',operation='chat',
                       handoffs=['Earlier session found an added fee in billing.py.'],
                       instruction='Explain invoice_total, identify its test and review edge cases. Include the fee and source file.'))
    assert 'error' not in result,result
    assert len(result['agents'])==3 and all(a['status']=='Done' for a in result['agents']),result
    assert '17' in result['answer'] and any(h['path']=='billing.py' for h in result['sources']),result
    print(json.dumps(result))
