"""Check known source edits and patch applicability without running generated code."""
import tempfile
from pathlib import Path
import subprocess
from engine import change

with tempfile.TemporaryDirectory() as scratch:
    root=Path(scratch)
    path=root/'math_ops.py'
    path.write_text('def double(value):\n    return value + 2\n')
    response=change(scratch,path.name,'','Literal','value + 2','value * 2')
    assert response['route']=='Exact replacement'
    assert 'value + 2' in path.read_text()
    subprocess.run(['/usr/bin/git','apply','-'],cwd=scratch,input=response['patch'],text=True,check=True)
    assert path.read_text()=='def double(value):\n    return value * 2\n'
    for bad in ('../math_ops.py','/etc/passwd','.git/config'):
        try: change(scratch,bad,'','Literal','x','y')
        except (ValueError,OSError): pass
        else: raise AssertionError(bad)
    try: change(scratch,path.name,'','Literal','return value * 2','return (')
    except SyntaxError: pass
    else: raise AssertionError('syntax regression')
    with_blanks=root/'two words.txt'
    with_blanks.write_text('one')
    response=change(scratch,with_blanks.name,'','Literal','one','two')
    assert 'No newline at end of file' in response['patch']
    subprocess.run(['/usr/bin/git','apply','-'],cwd=scratch,input=response['patch'],text=True,check=True)
    assert with_blanks.read_bytes()==b'two'
print('Patch review, Git apply, whitespace, path boundaries and syntax checks passed.')
