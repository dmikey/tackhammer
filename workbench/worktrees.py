"""Create a detached worktree under a user-selected directory."""
from pathlib import Path
import shutil
import subprocess

def create(root,directory,*,task_id=None,revision="HEAD"):
    base=Path(directory).resolve(strict=True)
    project=Path(root).resolve(strict=True)
    if base.is_relative_to(project) or not base.is_dir():
        raise ValueError('Choose a destination outside the current project.')
    def git(*args, allowed=(0,)):
        result=subprocess.run(['/usr/bin/git',*args],cwd=project,capture_output=True)
        if result.returncode not in allowed:
            raise RuntimeError(result.stderr.decode(errors='replace').strip())
        return result.stdout
    if task_id is not None:
        import re
        if not re.fullmatch('[0-9a-f]{32}',task_id):
            raise ValueError('Invalid task ID')
    commit=git('rev-parse','--verify','--end-of-options',revision+'^{commit}').decode().strip()
    tracked=git('ls-tree','-r','-l','-z',commit)
    size=sum(int(line.split(b'\t',1)[0].split()[-1]) for line in tracked.split(b'\0')
             if line and line.split(b'\t',1)[0].split()[-1].isdigit())
    available=shutil.disk_usage(base).free
    needed=max(256*1024**2,2*size+64*1024**2)
    if available<needed:
        raise ValueError(f'Only {available/1e6:.0f} MB available. Choose an external volume with at least {needed/1e6:.0f} MB free.')
    import uuid
    destination=base/f'{project.name}-edit-{uuid.uuid4().hex[:8]}'
    if task_id is not None:
        destination=base/task_id
    settings=['-c','core.hooksPath=/dev/null']
    configured=git('config','--name-only','--get-regexp',r'^filter\..*\.(smudge|process|required)$',allowed=(0,1))
    for key in configured.decode().splitlines():
        settings.extend(('-c',key+'='+('false' if key.endswith('.required') else '')))
    mode=['--detach'] if task_id is None else ['-b','codex/'+task_id]
    git(*settings,'worktree','add',*mode,str(destination),commit)
    return str(destination)
