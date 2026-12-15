"""Create a detached worktree under a user-selected directory."""
from pathlib import Path
import shutil
import subprocess

def create(root,directory):
    base=Path(directory).resolve(strict=True)
    project=Path(root).resolve(strict=True)
    if base.is_relative_to(project) or not base.is_dir():
        raise ValueError('Choose a destination outside the current project.')
    def git(*args, allowed=(0,)):
        result=subprocess.run(['/usr/bin/git',*args],cwd=project,capture_output=True)
        if result.returncode not in allowed:
            raise RuntimeError(result.stderr.decode(errors='replace').strip())
        return result.stdout
    tracked=git('ls-tree','-r','-l','-z','HEAD')
    size=sum(int(line.split(b'\t',1)[0].split()[-1]) for line in tracked.split(b'\0')
             if line and line.split(b'\t',1)[0].split()[-1].isdigit())
    available=shutil.disk_usage(base).free
    needed=max(256*1024**2,2*size+64*1024**2)
    if available<needed:
        raise ValueError(f'Only {available/1e6:.0f} MB available. Choose an external volume with at least {needed/1e6:.0f} MB free.')
    import uuid
    destination=base/f'{project.name}-edit-{uuid.uuid4().hex[:8]}'
    settings=['-c','core.hooksPath=/dev/null']
    configured=git('config','--name-only','--get-regexp',r'^filter\..*\.(smudge|process|required)$',allowed=(0,1))
    for key in configured.decode().splitlines():
        settings.extend(('-c',key+'='+('false' if key.endswith('.required') else '')))
    git(*settings,'worktree','add','--detach',str(destination),'HEAD')
    return str(destination)
