"""Start a login shell in a local Apple VM."""
import hashlib
import os
from pathlib import Path
import sys
from guest_shell import login_shell, console
from guest_check import archive, DIGESTS, GUEST, network_files, NETWORK_BOOT


def launch(directory, project, online, shared=None, workspace=None, approval=None):
    if workspace:
        if online or project or shared:
            raise ValueError('A live workspace requires an offline terminal with no other share.')
        if approval not in ('Auto','confirmed'):
            raise ValueError('Approve terminal workspace access first.')
        shared=workspace
    if shared and (online or project):
        raise ValueError('Read-only sharing requires an isolated offline session.')
    for name,digest in DIGESTS.items():
        if hashlib.sha256((GUEST/name).read_bytes()).hexdigest()!=digest:
            raise ValueError('Unexpected VM image digest.')
    extra=network_files() if online else {}
    boot=b'''#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin HOME=/root TERM=dumb
mount -t proc proc /proc
mount -t devtmpfs devtmpfs /dev
'''
    if online:
        boot+=NETWORK_BOOT
    if shared:
        from guest_check import share_files, SHARE_BOOT, WORKSPACE_BOOT
        extra.update(share_files(shared))
        boot+=WORKSPACE_BOOT if workspace else SHARE_BOOT
    elif project:
        from project_agent import project_files,snapshot
        extra['project.tar']=snapshot(project_files(Path(project).resolve(strict=True)))
        boot+=b'mkdir /project && cd /project && tar -xf /project.tar || poweroff -f\nrm -f /project.tar\n'
    else:
        boot+=b'cd /tmp\n'
    shell=login_shell()
    boot+=console(shell)
    image=Path(directory)/'console.gz'
    archive(b'',False,image,bash=True,boot=boot,extra=extra,zsh=shell=="zsh")
    helper=os.environ['TACKHAMMER_GUEST']
    os.execv(helper,[helper,str(GUEST/'Image'),str(image),'-','--terminal']+(['--network'] if online else ['--approved-workspace' if workspace else '--share-readonly',shared] if shared else []))


if __name__=='__main__':
    try:
        if len(sys.argv)==7 and sys.argv[3:5]==['offline','--workspace'] and sys.argv[5]:
            launch(sys.argv[1],sys.argv[2],False,workspace=sys.argv[5],approval=sys.argv[6])
        elif len(sys.argv) in (4,5) and sys.argv[3] in ('online','offline'):
            launch(sys.argv[1],sys.argv[2],sys.argv[3]=='online',sys.argv[4] if len(sys.argv)>4 else None)
        else:
            raise ValueError('Invalid terminal configuration.')
    except Exception as exc:
        print('Cannot start terminal:',exc,flush=True)
        sys.exit(1)
