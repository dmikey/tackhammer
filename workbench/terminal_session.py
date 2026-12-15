"""Start a single Bash console in a private ephemeral Apple VM."""
import hashlib
import os
from pathlib import Path
import sys
from guest_check import archive, DIGESTS, GUEST, network_files, NETWORK_BOOT


def launch(directory, project, online, shared=None):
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
        from guest_check import share_files, SHARE_BOOT
        extra.update(share_files(shared))
        boot+=SHARE_BOOT
    elif project:
        from project_agent import project_files,snapshot
        extra['project.tar']=snapshot(project_files(Path(project).resolve(strict=True)))
        boot+=b'mkdir /project && cd /project && tar -xf /project.tar || poweroff -f\nrm -f /project.tar\n'
    else:
        boot+=b'cd /tmp\n'
    boot+=b'''export PS1='' PS2='> '
stty -echo < /dev/hvc0
echo TACK_READY
setsid /bin/bash --noprofile --norc --noediting -i </dev/hvc0 >/dev/hvc0 2>&1
poweroff -f
'''
    image=Path(directory)/'console.gz'
    archive(b'',False,image,bash=True,boot=boot,extra=extra)
    helper=os.environ['TACKHAMMER_GUEST']
    os.execv(helper,[helper,str(GUEST/'Image'),str(image),'-','--terminal']+(['--network'] if online else ['--share-readonly',shared] if shared else []))


if __name__=='__main__':
    try:
        launch(sys.argv[1],sys.argv[2],sys.argv[3]=='online',sys.argv[4] if len(sys.argv)>4 else None)
    except Exception as exc:
        print('Cannot start terminal:',exc,flush=True)
        sys.exit(1)
