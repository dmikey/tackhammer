"""Provision the optional signed VM helper's pinned Alpine resources."""
import hashlib,subprocess,zlib
from guest_check import GUEST,DIGESTS,BASH_FILES
base='https://dl-cdn.alpinelinux.org/alpine/v3.25/'
arm=base+'releases/aarch64/'
urls={'Image':arm+'netboot/vmlinuz-virt','rootfs.tar.gz':arm+'alpine-minirootfs-3.25.0-aarch64.tar.gz'}
GUEST.mkdir(exist_ok=True)
for name,expected in {**DIGESTS,**BASH_FILES}.items():
    target=GUEST/name
    if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest()==expected:continue
    raw=subprocess.check_output(['curl','-fsSL','--max-time','90',urls.get(name,base+'main/aarch64/'+name)])
    if name=='Image':
        raw=zlib.decompress(raw[raw.index(bytes.fromhex('1f8b08')):],31)
    if hashlib.sha256(raw).hexdigest()!=expected:raise RuntimeError('Unexpected content for '+name)
    target.write_bytes(raw)
