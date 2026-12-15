"""Three small software changes through the installed mini-SWE-agent loop."""
import json
from pathlib import Path
import subprocess
import tempfile
from mini_bridge import run

CASES=[
    ('double.py','def double(value):\n    return value + 2\n',
     'Fix double to return value multiplied by 2; use value * 2.',
     'def double(value):\n    return value * 2'),
    ('settings.py','DEFAULT_PORT = 8000\nTIMEOUT = 10\n',
     'Set DEFAULT_PORT to 9000 and keep TIMEOUT unchanged.',
     'DEFAULT_PORT = 9000\nTIMEOUT = 10'),
    ('math_ops.py','def is_even(value):\n    return value % 2 == 1\n',
     'Correct is_even so even integers return True. Change the comparison to == 0.',
     'def is_even(value):\n    return value % 2 == 0'),
]
for name,source,instruction,expected in CASES:
    with tempfile.TemporaryDirectory() as directory:
        path=Path(directory)/name
        path.write_text(source)
        row=run(dict(root=directory,relative=name,instruction=instruction,mode='Automatic',needle='',replacement=''))
        assert path.read_text()==source
        subprocess.run(['/usr/bin/git','apply','-'],cwd=directory,input=row['patch'],text=True,check=True)
        print(json.dumps(dict(file=name,expected_match=path.read_text().removesuffix('\n')==expected,
                   seconds=row['seconds'],peak_mb=row['peak']/1e6,tps=row['tps'],route=row['route'],
                   attempts=row['attempts'],patch=row['patch'])),flush=True)
