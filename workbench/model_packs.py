"""Build a signed-in-app inventory, then fetch only verified data outside the bundle."""
import concurrent.futures
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

CHUNK = 16 * 1024**2
INDEX = 'model-packs.json'
CACHE = Path.home() / 'Library/Application Support/Tackhammer/Models'
LEGACY = 'dmikey/tackhammer/resolve/699ffbbc475975e5c7943b7caafb0b5543feb0d4/model'
ORDER = ('model-q35/0.8B', 'model-q35/2B', 'model-q35/4B', 'model')


def location(home, key):
    """Full portable installs continue to work without an external cache."""
    if not (home / INDEX).is_file() or key not in ORDER:
        return home / key
    pack = json.loads((home / INDEX).read_text())[key]
    return CACHE / pack['version'] / key


def validated_legacy(home, verify):
    path = location(home, 'model')
    files = json.loads((home / INDEX).read_text())['model']['files']
    if path.is_symlink() or not path.is_dir() or set(files) != {f.name for f in path.iterdir()}:
        return False
    for name, spec in files.items():
        f = path / name
        if f.is_symlink() or not f.is_file():
            return False
        st = f.stat()
        if not verify(f,spec['sha256'],(st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns)):
            return False
    return True


def describe(path):
    digest = hashlib.sha256()
    parts = []
    with path.open('rb') as stream:
        while data := stream.read(CHUNK):
            digest.update(data)
            parts.append(hashlib.sha256(data).hexdigest())
    return dict(size=path.stat().st_size, sha256=digest.hexdigest(), parts=parts)


def prepare(home):
    """Run only on the disposable release stage before signing."""
    home = home.resolve()
    if home.parts[-4:] != ('Tackhammer.app','Contents','Resources','Runtime'):
        raise ValueError('Expected a staged Tackhammer application')
    spec = json.loads((home / 'coding-model.json').read_text())
    packs = {}
    for key in ORDER:
        folder = home / key
        if folder.is_symlink() or folder.parent.is_symlink():
            raise ValueError('Unexpected model link')
        model = spec.get(folder.name)
        remote = LEGACY if key=='model' else 'mlx-community/Qwen3.5-'+folder.name+'-4bit/resolve/'+model['revision']
        files = {}
        for path in sorted(folder.iterdir()):
            if path.name.startswith('.') or path.name=='README.md':
                continue
            if path.is_symlink() or not path.is_file() or path.suffix not in ('.safetensors','.json','.jinja','.txt'):
                raise ValueError(path)
            files[path.name] = describe(path)
        if model and {name:f['sha256'] for name,f in files.items()} != model['sha256']:
            raise ValueError('Unexpected weights for '+key)
        if not {'config.json','model.safetensors','tokenizer.json'} <= files.keys():
            raise ValueError('Missing weights for '+key)
        version = hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()
        packs[key] = dict(version=version, remote='https://huggingface.co/'+remote+'/', files=files)
    (home / INDEX).write_text(json.dumps(packs,indent=1))
    # Only remove the checked data on the temporary packaging copy.
    for key in ORDER:
        shutil.rmtree(home / key)


def fetch(url, start, count):
    # Bound memory and refuse servers ignoring ranges on large transfers.
    for attempt in range(3):
        result = subprocess.run(['/usr/bin/curl','-q','--silent','--fail','--location',
            '--proto','=https','--proto-redir','=https','--connect-timeout','12',
            '--max-time','150','--max-filesize',str(count),'--range',f'{start}-{start+count-1}',
            '--write-out','%{http_code}',url], stdout=subprocess.PIPE)
        data, status = result.stdout[:-3], result.stdout[-3:]
        if not result.returncode and len(data)==count and (status==b'206' or (start==0 and status==b'200')):
            return data
        if attempt<2:
            time.sleep(2**attempt)
    raise OSError('Download interrupted. Retry to resume.')


def verified(path, spec):
    if path.is_symlink() or not path.is_file() or path.stat().st_size!=spec['size']:
        return False
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()==spec['sha256']


def install(home, progress, read=fetch):
    packs = json.loads((home / INDEX).read_text())
    total = sum(f['size'] for pack in packs.values() for f in pack['files'].values())
    done = 0
    CACHE.mkdir(parents=True,exist_ok=True,mode=0o700)
    if CACHE.is_symlink():
        raise ValueError('Invalid model cache')
    reusable = {}
    with (CACHE / '.download.lock').open('a') as lock, concurrent.futures.ThreadPoolExecutor(3) as pool:
        fcntl.flock(lock,fcntl.LOCK_EX)
        for key in ORDER:
            pack = packs[key]
            destination = location(home,key)
            if any(p.is_symlink() for p in (destination,destination.parent,CACHE/pack['version'])):
                raise ValueError('Invalid model folder')
            destination.parent.mkdir(parents=True,exist_ok=True)
            stage = destination.with_name(destination.name+'.partial')
            if stage.is_symlink():
                raise ValueError('Invalid download folder')
            files=pack['files']
            progress(key,done,total)
            if destination.exists():
                if set(files)!={p.name for p in destination.iterdir()} or not all(verified(destination/n,f) for n,f in files.items()):
                    raise ValueError('Cached model failed verification. Check the Models folder.')
                done+=sum(f['size'] for f in files.values())
            else:
                stage.mkdir(exist_ok=True,mode=0o700)
                if any(p.name not in files or not p.is_file() or p.is_symlink() or p.stat().st_nlink!=1 for p in stage.iterdir()):
                    raise ValueError('Unexpected partial download')
                for name, info in files.items():
                    if Path(name).name!=name or name.startswith('.'):
                        raise ValueError('Invalid file name')
                    path=stage/name
                    if info['sha256'] in reusable and not path.exists():
                        shutil.copyfile(reusable[info['sha256']], path)
                    with path.open('r+b' if path.exists() else 'w+b') as stream:
                        fd=stream.fileno()
                        if info['size']-path.stat().st_size+256*1024**2>shutil.disk_usage(stage).free:
                            raise OSError('Free disk space to finish this model.')
                        stream.truncate(info['size'])
                        def part(index):
                            offset=index*CHUNK
                            length=min(CHUNK,info['size']-offset)
                            digest=info['parts'][index]
                            if hashlib.sha256(os.pread(fd,length,offset)).hexdigest()!=digest:
                                data=read(pack['remote']+name,offset,length)
                                if len(data)!=length or hashlib.sha256(data).hexdigest()!=digest:
                                    raise ValueError('A model chunk failed verification. Retry to resume.')
                                if os.pwrite(fd,data,offset)!=length:
                                    raise OSError('Incomplete write')
                            return length
                        # Finish all writes before closing or reusing a file descriptor.
                        jobs=[pool.submit(part,i) for i in range(len(info['parts']))]
                        try:
                            for job in concurrent.futures.as_completed(jobs):
                                done+=job.result()
                                progress(key,done,total)
                        finally:
                            for job in jobs:
                                job.cancel()
                            concurrent.futures.wait(jobs)
                    if not verified(path,info):
                        raise ValueError('Incomplete model. Retry to resume.')
                stage.rename(destination)
            for name,info in files.items():
                reusable[info['sha256']]=destination/name
            progress(key,done,total)


if __name__=='__main__':
    if sys.argv[1:2]==['--prepare']:
        prepare(Path(sys.argv[2]))
    else:
        def report(key,done,total):
            print(json.dumps(dict(key=key,done=done,total=total)),flush=True)
        try:
            install(Path(__file__).resolve().parents[1],report)
        except (OSError,ValueError) as error:
            print(json.dumps(dict(error=str(error)[:220])),flush=True)
            sys.exit(1)
