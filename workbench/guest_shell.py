"""Select the guest equivalent of the account login shell without sourcing Mac files."""
import pwd
import os
from pathlib import Path

SSH_FILES = {
    'openssh-client-default-10.6_p2-r0.apk':'e5d83c78dc712815b93a4c754a488c5ab9b7f2b85b090855174a5930c322f127',
}

ZSH_FILES = {
    'zsh-5.9.2-r0.apk':'a6875f9419e45ca2baa69ddfe12c5af579c7cbd5ca66a6c6b3efa3faa464f713',
    'libcap2-2.78-r1.apk':'341fad50d0bf53b22e178590bf56b8c71f5c3500f90968351b34fb6a8a10a0d4',
}


def login_shell():
    try:
        name=Path(pwd.getpwuid(os.getuid()).pw_shell).name
    except (KeyError,OSError):
        return 'bash'
    return name if name in ('zsh','bash','sh') else 'bash'


def console(name):
    command,location={
        'zsh': ('/bin/zsh -f +Z +o promptsp -i','%/'),
        'bash': ('/bin/bash --noprofile --norc --noediting -i',r'\w'),
        'sh': ('/bin/sh -i',r'\w'),
    }[name]
    return f"""export SHELL=/bin/{name} TERM=xterm-256color CLICOLOR=1
export PS1='\x1e{location}\x1f' PS2='> '
stty -echo < /dev/hvc0
echo TACK_SHELL={name}
echo TACK_READY
setsid {command} </dev/hvc0 >/dev/hvc0 2>&1
poweroff -f
""".encode()


def prepare(directory):
    """Build-time only. Never fetch packages from the running application."""
    import hashlib
    import tempfile
    from urllib.request import urlopen
    for name,digest in (ZSH_FILES | SSH_FILES).items():
        path=directory/name
        if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest()==digest:
            continue
        url='https://dl-cdn.alpinelinux.org/alpine/v3.25/main/aarch64/'+name
        with urlopen(url,timeout=30) as response:
            data=response.read(2_000_000)
        if hashlib.sha256(data).hexdigest()!=digest:
            raise ValueError('Unexpected shell package '+name)
        with tempfile.NamedTemporaryFile(dir=directory,delete=False) as tmp:
            tmp.write(data)
        Path(tmp.name).replace(path)


if __name__=='__main__':
    prepare(Path(__file__).resolve().parent/'guest')
