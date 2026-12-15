import tempfile
from pathlib import Path
import subprocess
from unittest.mock import patch
from worktrees import create

with tempfile.TemporaryDirectory() as temp:
    parent=Path(temp)
    root=parent/'repository'
    root.mkdir()
    (root/'a.txt').write_text('tracked')
    git=lambda *a: subprocess.run(['/usr/bin/git',*a],cwd=root,check=True,capture_output=True)
    git('init','-q')
    git('add','a.txt')
    git('-c','user.name=Smoke Test','-c','user.email=smoke@example.invalid','commit','-qm','fixture')
    for free in (0,):
        with patch('worktrees.shutil.disk_usage') as disk:
            disk.return_value.free=free
            try: create(root,parent)
            except ValueError as error: assert 'external volume' in str(error)
            else: raise AssertionError('low storage was accepted')
    path=Path(create(root,parent))
    assert (path/'a.txt').read_text()=='tracked'
    assert (path/'.git').is_file()
    git('worktree','remove',str(path))
print('Detached worktree, shared Git metadata and low-space guard passed.')
