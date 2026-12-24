"""Verified bundled and independent specialist releases."""
import base64,subprocess,time,zipfile
from pathlib import Path
import fcntl
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile

STORE = Path.home()/'Library/Application Support/Tackhammer/Specialist packs'
INDEX = 'adapter-inventory.json'
MANIFEST = 'specialist-release.json'
FILES = ('adapter_config.json','adapters.safetensors')


def folder(root, key):
    if not re.fullmatch(r'(creative-v1/)?[A-Za-z0-9_-]+', key):
        raise ValueError('Invalid specialist identifier')
    if key.startswith('creative-v1/'):
        return root/key
    if key == 'edit':
        return root/'exact-edit/adapter'
    return root/'workbench'/('lora-'+key)/'adapter'


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()


def inspect(root):
    ids=json.loads((root/INDEX).read_bytes())
    if not isinstance(ids,list) or not ids or len(set(ids))!=len(ids):
        raise ValueError('Missing or duplicate specialists')
    versions={}
    compatibility={}
    total=0
    for key in ids:
        directory=folder(root,key)
        hashes={}
        for name in FILES:
            path=directory/name
            if path.is_symlink() or path.resolve()!=path or not 0<path.stat().st_size<=256*1024**2:
                raise ValueError('Unsafe or incomplete specialist')
            data=path.read_bytes()
            total+=len(data)
            hashes[name]=hashlib.sha256(data).hexdigest()
            if name==FILES[0]:
                cfg=json.loads(data)
                if not 0<int(cfg['lora_parameters']['rank'])<=32:
                    raise ValueError('Invalid rank')
        if cfg.get('weights_sha256',hashes[FILES[1]])!=hashes[FILES[1]]:
            raise ValueError('Invalid weights')
        header_size=int.from_bytes(data[:8],'little')
        if not 0<header_size<min(len(data)-8,4*1024**2):
            raise ValueError('Invalid tensor file')
        header=json.loads(data[8:8+header_size])
        shapes={k:[v['shape'],v['dtype']] for k,v in header.items() if k!='__metadata__'}
        if not shapes:raise ValueError('Empty layer')
        base=cfg.get('base_sha256')
        if key.startswith('creative-v1/'):
            proof=json.loads((root/'workbench/creative-v1.json').read_bytes())[key.split('/')[1]]
            if any(proof[k]!=v for k,v in hashes.items()):raise ValueError('Invalid creative layer')
            base=proof['base']
        compatibility[key]=digest([shapes,base,cfg.get('fine_tune_type','lora')])
        versions[key]=digest(hashes)
    return dict(versions=versions,compatibility=compatibility,bytes=total,
                version=digest([versions,compatibility]))


def seal(root):
    (root/MANIFEST).write_text(json.dumps(inspect(root.resolve()),sort_keys=True))


def checked(root):
    pack=inspect(root)
    if json.loads((root/MANIFEST).read_bytes())!=pack:
        raise ValueError('Specialist release mismatch')
    return pack


def valid_version(value):
    return isinstance(value,str) and re.fullmatch('[0-9a-f]{64}',value)


def snapshot(root,store,pack):
    target=store/pack['version']
    if target.exists():
        if checked(target)!=pack:raise ValueError('Invalid snapshot')
        return
    with tempfile.TemporaryDirectory(dir=store) as tmp:
        stage=Path(tmp)/'release'
        stage.mkdir()
        for key in pack['versions']:
            dest=folder(stage,key)
            dest.mkdir(parents=True,exist_ok=True)
            for name in FILES:
                shutil.copyfile(folder(root,key)/name,dest/name)
        for name in [INDEX,MANIFEST,'workbench/creative-v1.json']:
            if (root/name).is_file():
                (stage/name).parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(root/name,stage/name)
        if checked(stage)!=pack:raise ValueError('Incomplete copy')
        stage.rename(target)


def compatible(store,version,current):
    if not valid_version(version):return False
    try:
        older=checked(store/version)
        return older['version']==version and older['compatibility']==current['compatibility']
    except (OSError,ValueError,KeyError,TypeError):
        return False


CHANNEL='dmikey/tackhammer/specialists/v1'
FEED='https://huggingface.co/dmikey/tackhammer/resolve/main/specialists/v1/'
LIMIT=150*1024**2


def download(name,path,limit):
    subprocess.run(['/usr/bin/curl','-q','-fsSL','--proto','=https','--proto-redir','=https',
                    '--connect-timeout','10','--max-time','150','--max-filesize',str(limit),
                    '-o',str(path),FEED+name],check=True,timeout=155,stderr=subprocess.DEVNULL)
    if path.stat().st_size>limit:raise ValueError('Download too large')


def verify(root,raw,current,state):
    if len(raw)>=16384:raise ValueError('Invalid envelope')
    envelope=json.loads(raw)
    body=base64.b64decode(envelope['payload'],validate=True)
    binary=root.parents[1]/'MacOS/Tackhammer'
    subprocess.run([binary,'--verify-specialist-signature'],input=json.dumps(envelope).encode(),
                   capture_output=True,timeout=15,check=True)
    item=json.loads(body)
    if (item['channel']!=CHANNEL or type(item['serial'])!=int or item['serial']<=0
        or not all(valid_version(item[k]) for k in ('sha256','version'))
        or item['compatibility']!=digest(current['compatibility'])):
        raise ValueError('Incompatible release')
    last=state.get('remote',{})
    if item['serial']<last.get('serial',0) or (item['serial']==last.get('serial') and item!=last):
        raise ValueError('Stale release')
    return item


def fetch(root,store,tmp,current,state):
    meta=tmp/'latest.json'
    download(meta.name,meta,16383)
    item=verify(root,meta.read_bytes(),current,state)
    if compatible(store,item['version'],current):return item,None
    archive=tmp/(item['sha256']+'.zip')
    download(archive.name,archive,LIMIT)
    if hashlib.sha256(archive.read_bytes()).hexdigest()!=item['sha256']:
        raise ValueError('Archive mismatch')
    stage=tmp/'pack'
    paths={INDEX,MANIFEST,'workbench/creative-v1.json'}
    paths.update(str(folder(Path('.'),k)/f) for k in current['versions'] for f in FILES)
    with zipfile.ZipFile(archive) as z:
        if (len(z.namelist())!=len(paths) or set(z.namelist())!=paths
            or sum(i.file_size for i in z.infolist())>LIMIT
            or any(i.compress_type!=zipfile.ZIP_STORED for i in z.infolist())):
            raise ValueError('Unexpected contents')
        for name in paths:
            (stage/name).parent.mkdir(parents=True,exist_ok=True)
            (stage/name).write_bytes(z.read(name))
    pack=checked(stage)
    if pack['version']!=item['version'] or pack['compatibility']!=current['compatibility']:
        raise ValueError('Unexpected pack')
    return item,stage


def manage(root,action='sync',store=STORE):
    if action not in ('auto','check'):return local(root,action,store)
    state=local(root,'sync',store)
    if action=='auto' and (not state['automatic'] or 0<=time.time()-state.get('lastCheck',0)<21600):
        return state
    with (store/'download.lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return dict(state,notice='Already checking for updates.')
        try:
            with tempfile.TemporaryDirectory(dir=store.resolve()) as tmp:
                result=fetch(root.resolve(),store.resolve(),Path(tmp),checked(root.resolve()),state)
                return local(root,action,store,result)
        except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError,zipfile.BadZipFile):
            return dict(local(root,'sync',store),notice='Couldn’t verify an update. Your current version is still available.')


def local(root,action,store,result=None):
    root=root.resolve()
    store.mkdir(mode=0o700,parents=True,exist_ok=True)
    store=store.resolve()
    with (store/'lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        pointer=store/'selection.json'
        state=json.loads(pointer.read_bytes()) if pointer.exists() else {}
        current=checked(root)
        latest=current['version']
        snapshot(root,store,current)
        remote=state.get('remote')
        last=state.get('lastCheck',0)
        notice='You’re offline. Updates will wait.' if action=='offline' else None
        if result:
            remote,stage=result
            if stage:
                target=store/remote['version']
                if target.exists() and not compatible(store,target.name,current):
                    target.rename(stage.parent/'damaged')
                if not target.exists():stage.rename(target)
            last=time.time()
            notice='Specialists are up to date.' if remote['version']==state.get('active') else 'Verified update available.'
        if remote and remote['compatibility']==digest(current['compatibility']) and compatible(store,remote['version'],current):
            latest=remote['version']
        active=state.get('active',latest)
        previous=state.get('previous')
        automatic=state.get('automatic',True)
        if action in ('enable','disable'):automatic=action=='enable'
        if active!=latest and not compatible(store,active,current):
            active,previous=latest,None
        if active!=latest and (automatic or action=='apply'):
            previous,active=active,latest
        if previous==active or not compatible(store,previous,current):previous=None
        if action=='rollback':
            if not previous or active!=latest:raise ValueError('No compatible previous version')
            previous,active,automatic=active,previous,False
        chosen=root if active==current['version'] else store/active
        selected=current if chosen==root else checked(chosen)
        updated=dict(active=active,available=latest,previous=previous,automatic=automatic,remote=remote or {},lastCheck=last)
        if state!=updated:
            with tempfile.NamedTemporaryFile(mode='w',dir=store,delete=False) as f:
                json.dump(updated,f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(f.name,pointer)
        # Only retire snapshots previously tracked by this app.
        for old in (state.get('previous'),state.get('active'),state.get('available')):
            if valid_version(old) and old not in (previous,active,latest) and (store/old/MANIFEST).is_file():
                shutil.rmtree(store/old,ignore_errors=True)
        stored=sum((p.stat().st_size for d in store.iterdir() if valid_version(d.name)
                    for p in d.rglob('*') if p.is_file()))
        return dict(**updated,notice=notice,versions=selected['versions'],root=str(chosen),stored=stored)


def selected_root(runtime,store=STORE):
    """Pin one validated pack for the lifetime of an inference worker."""
    runtime=runtime.resolve()
    if not (runtime/MANIFEST).is_file():return runtime
    try:
        state=json.loads((store/'selection.json').read_bytes())
        current=json.loads((runtime/MANIFEST).read_bytes())
        active=state['active']
        if active!=current['version'] and compatible(store,active,current):
            return store/active
    except (OSError,ValueError,KeyError,TypeError):
        pass
    return runtime


if __name__=='__main__':
    print(json.dumps(manage(Path(__file__).resolve().parents[1],sys.argv[1])))
