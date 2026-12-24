"""Build and publish a signed, data-only specialist pack. Run from a trusted release checkout."""
from pathlib import Path
import argparse,base64,hashlib,json,shutil,subprocess,sys,tempfile,zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'workbench'))
import specialist_releases as sr

REPO='dmikey/tackhammer'
PREFIX='specialists/v1/'
PUBLIC='513hNPv1lb+GRNCgoSTSyfD0k/GbDpVCPGrYpmZERYE='

def assemble(runtime,signer,out,serial):
    if subprocess.check_output([signer,'public'],text=True).strip()!=PUBLIC:raise ValueError('Wrong signing key')
    source=sr.checked(runtime)
    out.mkdir(exist_ok=False)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        stage=Path(tmp)
        (stage/'workbench').mkdir()
        proofs={}
        for key in sorted(source['versions']):
            src=sr.folder(runtime,key)
            dest=sr.folder(stage,key)
            dest.mkdir(parents=True,exist_ok=True)
            cfg=json.loads((src/sr.FILES[0]).read_bytes())
            clean={k:cfg[k] for k in ('fine_tune_type','num_layers','domain','base_sha256','weights_sha256') if k in cfg}
            clean['lora_parameters']={k:cfg['lora_parameters'][k] for k in ('rank','scale','keys','dropout') if k in cfg['lora_parameters']}
            data=json.dumps(clean,sort_keys=True,indent=2).encode()
            if b'/Users/' in data or b'/Volumes/' in data:raise ValueError(key)
            (dest/sr.FILES[0]).write_bytes(data)
            shutil.copyfile(src/sr.FILES[1],dest/sr.FILES[1])
            if key.startswith('creative-v1/'):
                name=key.split('/')[1]
                proofs[name]=dict(json.loads((runtime/'workbench/creative-v1.json').read_bytes())[name])
                proofs[name][sr.FILES[0]]=hashlib.sha256(data).hexdigest()
        (stage/'workbench/creative-v1.json').write_text(json.dumps(proofs,sort_keys=True))
        (stage/sr.INDEX).write_text(json.dumps(sorted(source['versions'])))
        sr.seal(stage)
        release=sr.checked(stage)
        if release['compatibility']!=source['compatibility']:raise ValueError('Changed compatibility')
        archive=out/'pack.zip'
        with zipfile.ZipFile(archive,'w',zipfile.ZIP_STORED) as z:
            for p in sorted(stage.rglob('*')):
                if p.is_file():z.writestr(zipfile.ZipInfo(p.relative_to(stage).as_posix()),p.read_bytes())
        h=hashlib.sha256(archive.read_bytes()).hexdigest()
        archive.rename(out/(h+'.zip'))
        payload=dict(channel=REPO+'/specialists/v1',serial=serial,sha256=h,version=release['version'],compatibility=sr.digest(source['compatibility']))
        body=json.dumps(payload,sort_keys=True).encode()
        raw=stage/'payload'
        raw.write_bytes(body)
        signature=subprocess.check_output([signer,'sign',raw],text=True).strip()
        (out/'latest.json').write_text(json.dumps(dict(payload=base64.b64encode(body).decode(),signature=signature)))
        print(payload)

def publish(out,expected_head):
    from huggingface_hub import HfApi,CommitOperationAdd,hf_hub_download
    api=HfApi()
    info=api.model_info(REPO)
    if info.sha!=expected_head:raise ValueError('Feed changed during evaluation')
    meta=out/'latest.json'
    def read(p):return json.loads(base64.b64decode(json.loads(p.read_bytes())['payload']))
    item=read(meta)
    if any(s.rfilename==PREFIX+meta.name for s in info.siblings):
        old=read(Path(hf_hub_download(REPO,PREFIX+meta.name,revision=info.sha)))
        if old['serial']>=item['serial']:raise ValueError('Release sequence must increase')
    archive=out/(item['sha256']+'.zip')
    if hashlib.sha256(archive.read_bytes()).hexdigest()!=item['sha256']:raise ValueError('Archive changed')
    ops=[CommitOperationAdd(path_in_repo=PREFIX+p.name,path_or_fileobj=str(p)) for p in (archive,meta)]
    print(api.create_commit(repo_id=REPO,operations=ops,parent_commit=info.sha,commit_message='Publish signed Tackhammer specialist pack '+str(item['serial'])).oid)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('release',type=Path)
    ap.add_argument('--runtime',type=Path)
    ap.add_argument('--signer',type=Path)
    ap.add_argument('--serial',type=int)
    a=ap.parse_args()
    if a.runtime:assemble(a.runtime.resolve(),a.signer.resolve(),a.release,a.serial)
