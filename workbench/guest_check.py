"""Deliver one candidate to a stateless networkless Linux VM."""
import argparse
import gzip
import shutil
import os
import hashlib
from pathlib import Path
import subprocess
import tarfile
import tempfile

HERE=Path(__file__).resolve().parent
GUEST=HERE/'guest'
DIGESTS={
    'Image':'7c3f53f69a82a471f3d84284fdd1af2da9c0b14507b92b54db90430da0b672b3',
    'rootfs.tar.gz':'d5b86450b26f7c28fd3a9384615e5b7054d1fb16addcabd8444478598dfb7672',
}
BOOT=b'''#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
if grep -q "$(sha256sum /candidate | cut -d ' ' -f 1)" /expected &&
    { [ ! -e /shell ] || sh -n /candidate; }; then
    echo IMPULSE_GUEST_OK
else
    echo IMPULSE_GUEST_FAILED
fi
poweroff -f
'''

BASH_BOOT=b"""#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin
cd /tmp || exit 1
[ -e /dev/null ] || mknod -m 666 /dev/null c 1 3
echo IMPULSE_BASH_BEGIN
(ulimit -f 16; timeout -k 2 12 /bin/bash --noprofile --norc /command > /output 2>&1)
status=$?
head -c 8192 /output
printf '\nIMPULSE_BASH_EXIT=%s\n' "$status"
echo IMPULSE_GUEST_OK
poweroff -f
"""
BASH_FILES={
 'bash-5.3.9-r2.apk':'f66ab988732e7c6bcf2c109515be8ea88b36fa78b496a1b84aa014a2da774569',
 'readline-8.3.3-r1.apk':'cb6835c250e155df7dc6a183e676a01c7e8858c08119769c167dd64a397e79da',
 'libncursesw-6.6_p20261114-r0.apk':'33a6a5597ced274e2db7de049b19a186444e166b405037646bf69e2280caa170',
}

SHARE_FILES = {
    'fuse.ko':'9048f0b4c46ec59086fb19fed0444fb6af1d6b8928b87bb145c021951f708bd3',
    'virtiofs.ko':'1c6ee0834e1f56e121522d955c49db99c0bf42167e4937d93f029090af7ee232',
}
SHARE_BOOT = b"""
share_error() {
    echo TACK_SHARE_FAILED
    echo IMPULSE_GUEST_FAILED
    poweroff -f
    exit 1
}
mount -t sysfs sysfs /sys || share_error
insmod /fuse.ko && insmod /virtiofs.ko || share_error
mkdir /shared && mount -t virtiofs -o ro,nosuid,nodev,noexec tackhammer /shared || share_error
cd /shared || share_error
"""

WORKSPACE_BOOT = SHARE_BOOT.replace(b'-o ro,', b'-o rw,')


def share_files(path):
    folder = Path(path)
    if (not folder.is_absolute() or folder.resolve(strict=True) != folder or not folder.is_dir()
            or folder in (Path('/'),Path.home())):
        raise ValueError('Select a specific local folder for sharing.')
    files = {name:(GUEST/name).read_bytes() for name in SHARE_FILES}
    if any(hashlib.sha256(data).hexdigest()!=SHARE_FILES[name] for name,data in files.items()):
        raise ValueError('Damaged shared folder driver.')
    return files


NETWORK_FILES = {
    "af_packet.ko":"1bbda3064b8276c45af6e493d8d4a6e31dd5bff8ef8143303dad181819507a06",
    'failover.ko':'cbaaaa5c2bea223675f32714bbae93c4c687231caffe28e0d8d2b6b801a4ce50',
    'net_failover.ko':'e628d39f5cbe12ade95c1bc544f6f52c57cedb09ff14f031836d0f7c2227f479',
    'virtio_net.ko':'536aa844f0481d4924166760ba27cb59408666e1a0f8d01ed96ef58f0e647b40',
}
NETWORK_BOOT = b"""
network_error() {
    echo TACK_NETWORK_FAILED
    echo IMPULSE_GUEST_FAILED
    poweroff -f
    exit 1
}
mount -t sysfs sysfs /sys || network_error
for driver in af_packet failover net_failover virtio_net; do
    insmod /$driver.ko || network_error
done
ip link set lo up
ip link set eth0 up || network_error
timeout 10 udhcpc -n -q -i eth0 -t 4 -T 2 || network_error
"""


def network_files():
    files = {}
    for name, digest in NETWORK_FILES.items():
        path = GUEST/name
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError('Missing or damaged VM network driver. Repair the runtime or select Offline.')
        files[name] = path.read_bytes()
    return files


def _cpio_writer(out):
    """Write one newc archive. Large tar members can be streamed from disk."""
    offset=0
    count=0
    def pad():
        nonlocal offset
        n=(-offset)%4
        out.write(bytes(n))
        offset+=n
    def entry(name,mode,data=b''):
        nonlocal offset,count
        count+=1
        filename=name.encode()+b'\0'
        size=data.stat().st_size if isinstance(data,Path) else len(data)
        fields=[count,mode,0,0,1,0,size,0,0,0,0,len(filename),0]
        header=('070701'+''.join(f'{part:08x}' for part in fields)).encode()
        out.write(header+filename)
        offset+=len(header)+len(filename)
        pad()
        if isinstance(data,Path):
            with data.open('rb') as stream:
                shutil.copyfileobj(stream,out,256*1024)
        else:
            out.write(data)
        offset+=size
        pad()
    return entry


def append_files(destination, files):
    """Linux initramfs accepts consecutive, independent compressed archives."""
    with gzip.open(destination,'ab',compresslevel=1) as out:
        entry = _cpio_writer(out)
        for name, contents in files.items():
            entry(name,0o100644,contents)
        entry('TRAILER!!!',0)


def archive(candidate, shell, destination, *, bash=False, extra=None, boot=None, compression=1, zsh=False):
    with tarfile.open(GUEST/'rootfs.tar.gz') as root, gzip.open(destination,'wb',compresslevel=compression) as out:
        entry = _cpio_writer(out)
        for item in root:
            name=item.name.removeprefix('./').strip('/')
            if name in ('','init'): continue
            if item.isdir(): entry(name,0o040000|item.mode)
            elif item.issym(): entry(name,0o120777,item.linkname.encode())
            elif item.isfile() or item.islnk(): entry(name,0o100000|item.mode,root.extractfile(item).read())
        if bash:
            from guest_shell import ZSH_FILES, SSH_FILES
            packages=BASH_FILES | SSH_FILES | (ZSH_FILES if zsh else {})
            for name,digest in packages.items():
                if hashlib.sha256((GUEST/name).read_bytes()).hexdigest()!=digest:
                    raise ValueError('Unexpected shell package digest.')
                with tarfile.open(GUEST/name,'r:gz',ignore_zeros=True) as package:
                    for item in package:
                        name=item.name.removeprefix('./').strip('/')
                        if zsh and name.startswith('usr/lib/zsh') and item.isdir():
                            entry(name,0o040000|item.mode)
                            continue
                        if zsh and (name=='bin/zsh' or name.startswith(('usr/lib/zsh/','usr/lib/libcap.so'))):
                            if item.issym(): entry(name,0o120777,item.linkname.encode())
                            elif item.isfile(): entry(name,0o100000|item.mode,package.extractfile(item).read())
                            continue
                        if name not in ('bin/bash','usr/bin/ssh') and not name.startswith(('usr/lib/libreadline.so','usr/lib/libhistory.so','usr/lib/libncurses','usr/lib/libtinfo')):
                            continue
                        if item.issym(): entry(name,0o120777,item.linkname.encode())
                        elif item.isfile() or item.islnk(): entry(name,0o100000|item.mode,package.extractfile(item).read())
            entry('command',0o100644,candidate)
        for name,contents in (extra or {}).items(): entry(name,0o100644,contents)
        entry('init',0o100755,boot or (BASH_BOOT if bash else BOOT))
        entry('candidate',0o100644,candidate)
        entry('expected',0o100644,hashlib.sha256(candidate).hexdigest().encode()+b'\n')
        if shell: entry('shell',0o100644)
        entry('TRAILER!!!',0)

def check(candidate,suffix,*,bash=False,network=False,shared=None,workspace=None):
    if workspace:
        if shared or network or not bash:
            raise ValueError('Live workspaces require exclusive offline Bash.')
        shared=workspace
    if shared and (network or not bash):
        raise ValueError('Shared folders require offline Bash.')
    if len(candidate)>64000: raise ValueError('Candidate exceeds VM input limit.')
    for name,digest in DIGESTS.items():
        if hashlib.sha256((GUEST/name).read_bytes()).hexdigest()!=digest:
            raise ValueError('Unexpected VM image digest for '+name)
    helper = HERE.parent/'Tackhammer.app/Contents/MacOS/ImpulseGuest'
    if not helper.exists():
        helper = Path.home()/'Applications/Tackhammer.app/Contents/MacOS/ImpulseGuest'
    runner=Path(os.environ.get('TACKHAMMER_GUEST', helper))
    with tempfile.TemporaryDirectory() as path:
        init=Path(path)/'initramfs.gz'
        log=Path(path)/'serial.log'
        if network and not bash:
            raise ValueError('Candidate verification always runs offline.')
        args = [runner,GUEST/'Image',init,log]
        if shared:
            boot = BASH_BOOT.replace(b'cd /tmp || exit 1', b'mount -t proc proc /proc\nmount -t devtmpfs devtmpfs /dev\n' + (WORKSPACE_BOOT if workspace else SHARE_BOOT))
            archive(candidate,False,init,bash=True,boot=boot,extra=share_files(shared))
            args.extend(['--approved-workspace' if workspace else '--share-readonly',shared])
        elif network:
            boot = BASH_BOOT.replace(b'cd /tmp', b"mount -t proc proc /proc\nmount -t devtmpfs devtmpfs /dev\n" + NETWORK_BOOT + b'cd /tmp', 1)
            archive(candidate,False,init,bash=True,boot=boot,extra=network_files())
            args.append('--network')
        else:
            archive(candidate,suffix=='.sh',init,bash=bash)
        process=subprocess.run(args,capture_output=True,text=True,timeout=38)
        if process.returncode:
            if shared and log.exists() and 'TACK_SHARE_FAILED' in log.read_text(errors='replace'):
                raise RuntimeError('Unable to mount the selected folder.')
            if network and log.exists() and 'TACK_NETWORK_FAILED' in log.read_text(errors='replace'):
                raise RuntimeError('VM network setup failed. Check your connection or choose Offline.')
            if log.exists() and 'IMPULSE_GUEST_FAILED' in log.read_text(errors='replace'):
                raise ValueError('The offline guest rejected the file. Check its shell syntax.')
            raise RuntimeError(process.stderr.strip() or 'Guest failed.')
        if bash:
            import re
            text=log.read_text(errors='replace')
            # Output is untrusted and may itself contain an exit marker.
            # Only accept the last exit status followed by the guest trailer.
            answer=re.search(r'IMPULSE_BASH_BEGIN[ \t]*\n(.*)\nIMPULSE_BASH_EXIT=(\d+)\nIMPULSE_GUEST_OK(?:\n|$)',text,re.S)
            if not answer:
                raise RuntimeError('The Bash guest returned no command receipt.')
            if 'not found' in answer[1] and answer[2]=='127':
                raise RuntimeError(answer[1])
            return dict(answer=f'Exit {answer[2]}\n{answer[1].strip()}',route='Bash · online Apple VM' if network else 'Bash · offline Apple VM')
    return 'Apple VM · shell syntax and digest' if suffix=='.sh' else 'Apple VM · content digest'

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('file',type=Path)
    args=parser.parse_args()
    print(check(args.file.read_bytes(),args.file.suffix))
