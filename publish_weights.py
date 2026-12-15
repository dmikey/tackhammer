"""Update only the reviewed model assets on the existing public snapshot."""
import hashlib
from huggingface_hub import HfApi, CommitOperationAdd
from workbench.model_bundle import ROOT, MANIFEST, assets, verify

REPO = 'dmikey/tackhammer'


def publish():
    api = HfApi()
    previous = api.model_info(REPO).sha
    files = {'coding-model.json': MANIFEST, 'README.md': ROOT / 'WEIGHTS.md'}
    for src, rel, digest in assets():
        verify(src, digest)
        files[str(rel)] = src
    for specialist in ('intent', 'line'):
        for name in ('adapter_config.json', 'adapters.safetensors'):
            path = ROOT / 'workbench' / ('lora-' + specialist) / 'adapter' / name
            if path.is_symlink() or not path.resolve().is_relative_to(ROOT):
                raise ValueError(path)
            files[str(path.relative_to(ROOT))] = path
    ops = [CommitOperationAdd(path_in_repo=k, path_or_fileobj=p) for k,p in files.items()]
    result = api.create_commit(repo_id=REPO, operations=ops, parent_commit=previous,
                               commit_message='Bundle pinned Qwen3.5 MLX models and Qwen3 intent and line adapters')
    print(result.commit_url, flush=True)
    remote = {f.rfilename:f for f in api.model_info(REPO,revision=result.oid,files_metadata=True,token=False).siblings}
    for name,path in files.items():
        info = remote[name]
        if info.size != path.stat().st_size:
            raise ValueError(name)
        if info.lfs:
            verify(path, info.lfs.sha256)
        else:
            blob = b'blob %d\0' % info.size + path.read_bytes()
            if hashlib.sha1(blob).hexdigest() != info.blob_id:
                raise ValueError(name)
    print('Verified', len(files), result.oid)


if __name__ == '__main__':
    publish()
