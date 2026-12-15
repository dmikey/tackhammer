"""Provision the optional signed VM helper's pinned Alpine resources."""
import hashlib,subprocess,zlib
from guest_check import GUEST,DIGESTS,BASH_FILES,NETWORK_FILES,SHARE_FILES
base='https://dl-cdn.alpinelinux.org/alpine/v3.25/'
arm=base+'releases/aarch64/'
urls={'Image':arm+'netboot-3.25.0/vmlinuz-virt','rootfs.tar.gz':arm+'alpine-minirootfs-3.25.0-aarch64.tar.gz'}
GUEST.mkdir(exist_ok=True)
for name,expected in {**DIGESTS,**BASH_FILES}.items():
    target=GUEST/name
    if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest()==expected:continue
    raw=subprocess.check_output(['curl','-fsSL','--max-time','90',urls.get(name,base+'main/aarch64/'+name)])
    if name=='Image':
        raw=zlib.decompress(raw[raw.index(bytes.fromhex('1f8b08')):],31)
    if hashlib.sha256(raw).hexdigest()!=expected:raise RuntimeError('Unexpected content for '+name)
    target.write_bytes(raw)

# The Alpine virt kernel ships its guest driver separately.
if any(not (GUEST/name).is_file() or hashlib.sha256((GUEST/name).read_bytes()).hexdigest()!=digest
       for name,digest in {**NETWORK_FILES,**SHARE_FILES}.items()):
    raw=subprocess.check_output(['curl','-fsSL','--max-time','90',arm+'netboot-3.25.0/initramfs-virt'])
    if hashlib.sha256(raw).hexdigest()!='65ae5fdda5e87a355b0f7636aca3d0ca386e43947a64c8dd37230ac28e16f819':
        raise RuntimeError('Unexpected Alpine network image digest')
    for name,digest in {**NETWORK_FILES,**SHARE_FILES}.items():
        folder='fs/fuse' if name in SHARE_FILES else 'net/packet' if name=='af_packet.ko' else 'net/core' if name=='failover.ko' else 'drivers/net'
        path='usr/lib/modules/7.3.7-1-virt/kernel/'+folder+'/'+name
        data=subprocess.run(['/usr/bin/tar','-xOf','-',path],input=raw,capture_output=True,check=True).stdout
        if hashlib.sha256(data).hexdigest()!=digest:
            raise RuntimeError('Unexpected guest driver digest for '+name)
        (GUEST/name).write_bytes(data)
