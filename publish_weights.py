"""Publish only the runtime tensors, tokenizer assets and model configurations."""
from pathlib import Path
import hashlib
from huggingface_hub import HfApi,CommitOperationAdd
repo='dmikey/tackhammer'
root=Path(__file__).resolve().parent
paths=[]
for folder in ['model','model-fast','workbench/embedding']:
    paths.extend(p for p in (root/folder).iterdir() if p.suffix in ('.json','.txt','.jinja','.safetensors','.md'))
for folder in ['exact-edit','workbench/lora-repair','workbench/lora-chat','workbench/lora-code','workbench/lora-code-v2','workbench/lora-tools','workbench/lora-tools-v2']:
    paths.extend(root/folder/'adapter'/n for n in ('adapters.safetensors','adapter_config.json'))
assert all(p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(root) for p in paths)
files={str(p.relative_to(root)):p for p in paths}
files['README.md']=root/'WEIGHTS.md'
api=HfApi()
api.create_repo(repo,private=True,exist_ok=True)
for name in ('LICENSE','POTION-LICENSE'):files[name]=root/name
ops=[CommitOperationAdd(path_in_repo=k,path_or_fileobj=p) for k,p in files.items()]
result=api.create_commit(repo_id=repo,operations=ops,commit_message='Bundle Tackhammer MLX checkpoints, embeddings and seven final adapters')
print(result.commit_url,flush=True)
remote={r.rfilename:r for r in api.model_info(repo,revision=result.oid,files_metadata=True).siblings}
for name,p in files.items():
    assert remote[name].size==p.stat().st_size,name
    if name.endswith('.safetensors'):
        with p.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==remote[name].lfs.sha256,name
print('verified',len(files),sum(p.stat().st_size for p in files.values()),flush=True)
