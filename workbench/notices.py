"""Assemble notices from the exact staged artifacts, offline."""
from pathlib import Path
from importlib.metadata import distributions
import tarfile,sys

ROOT=Path(__file__).resolve().parents[1]

def notices(app):
    resources=app/'Contents/Resources'
    runtime=resources/'Runtime'
    guest=runtime/'workbench/guest'
    parts=['''Tackhammer
Powered by ImpulseAI
https://github.com/dmikey/tackhammer

Tackhammer, its LoRA adapters and Qwen3 / Qwen3.5 models — Apache License 2.0
Qwen3-0.6B and Qwen3-4B-Instruct-2507, quantized by mlx-community.
Qwen3.5-0.8B and Qwen3.5-4B by Qwen, quantized by mlx-community.
https://huggingface.co/mlx-community/Qwen3.5-0.8B-4bit
https://huggingface.co/mlx-community/Qwen3.5-4B-4bit
See coding-model.json for revisions and digests.
Potion Base 8M · minishlab — MIT
Apple system frameworks and Git are provided by the host.

Python and the native libraries below are packaged with relative loader paths.
SQLite · public domain · https://sqlite.org/copyright.html
Linux kernel · GPL-2.0-only · Alpine Linux v3.25 aarch64
Bash and Readline · GPL-3.0-or-later
Zsh · MIT-Modern-Variant and GPL-2.0-only · https://www.zsh.org/
libcap · BSD-3-Clause or GPL-2.0-only · https://sites.google.com/site/fullycapable/
ncurses · MIT-style · https://invisible-island.net/ncurses/
Alpine package sources and build recipes
https://gitlab.alpinelinux.org/alpine/aports/-/tree/3.25-stable/main
https://dl-cdn.alpinelinux.org/alpine/v3.25/
MPL 2.0 · https://mozilla.org/MPL/2.0/
''']
    def add(name,text):
        parts.append('\n'+name+'\n'+'─'*55+'\n'+text.strip())
    add('React and TanStack Query',(ROOT/'workbench/web-runtime/LICENSES.txt').read_text())
    for file in ['LICENSE','POTION-LICENSE','model/README.md','model-fast/README.md']:
        add(file,(ROOT/file).read_text())
    for name in ['python@3.12/LICENSE','openssl@3/LICENSE.txt','mpdecimal/COPYRIGHT.txt','xz/COPYING.0BSD','xz/COPYING.GPLv2','xz/COPYING.GPLv3']:
        add(name,(Path('/opt/homebrew/opt')/name).read_text())
    with tarfile.open(guest/'rootfs.tar.gz') as tar:
        db=tar.extractfile(next(m for m in tar if m.name.endswith('lib/apk/db/installed'))).read().decode()
    records=[]
    for entry in db.split('\n\n'):
        fields={s[0]:s[2:] for s in entry.splitlines() if len(s)>1 and s[0] in 'PVLU'}
        if 'P' in fields:records.append(' · '.join(fields.get(k,'') for k in 'PVLU'))
    records.extend(sorted(f.name for f in guest.glob('*.apk')))
    records.extend(f.name+' · Linux 7.3.7 virt · GPL-2.0-only · https://gitlab.alpinelinux.org/alpine/aports/-/tree/3.25-stable/main/linux-lts' for f in sorted(guest.glob('*.ko')))
    add('Alpine guest', '\n'.join(records))
    site=runtime/'.venv/lib/python3.12/site-packages'
    packages=sorted(distributions(path=[str(site),str(runtime/"MCP")]),key=lambda x:x.name.lower())
    for dist in packages:
        meta=dist.metadata
        licenses=[meta.get('License-Expression') or meta.get('License') or '']
        licenses.extend(c for c in meta.get_all('Classifier',[]) if c.startswith('License ::'))
        texts=[]
        for f in dist.files or []:
            if not f.name.upper().startswith(('LICENSE','LICENCE','NOTICE','COPYING','COPYRIGHT')):continue
            path=Path(dist.locate_file(f))
            if path.is_file() and path.resolve().is_relative_to(runtime.resolve()):
                texts.append(str(f)+'\n'+path.read_text(errors='replace'))
        if not texts:print('Metadata only:',dist.name,licenses[0][:48])
        add(dist.name+' '+dist.version,'\n'.join(licenses+texts))
    print(len(packages),'Python distributions,',len(records),'guest entries')
    (resources/'Licenses.txt').write_text('\n\n'.join(parts)+'\n')

if __name__=='__main__':notices(Path(sys.argv[1]))
