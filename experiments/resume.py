import concurrent.futures as cf, pathlib, subprocess, hashlib, os
root=pathlib.Path('model')
dest=root/'model.safetensors'
src=next((root/'.cache/huggingface/download').glob('*incomplete'))
digest='2a73c6c248601ab904e035548abd8e6abb65ea27dcb5f342fb0a8910eb44173f'
assert digest in src.name
size=2263022417
url='https://huggingface.co/mlx-community/Qwen3-4B-Instruct-2507-4bit/resolve/main/model.safetensors'
def fetch(start):
    end=min(size,start+16*1024**2)
    data=subprocess.check_output(['curl','-fsSL','--max-time','90','--retry','3','--range',f'{start}-{end-1}',url])
    assert len(data)==end-start
    assert os.pwrite(fd,data,start)==len(data)
    print(start,flush=True)
with open(root/'partial','wb') as f:
    fd=f.fileno()
    with open(src,'rb') as inp:
        import shutil
        shutil.copyfileobj(inp,f)
    f.flush()
    with cf.ThreadPoolExecutor(6) as pool:
        list(pool.map(fetch,range(f.tell(),size,16*1024**2)))
with open(root/'partial','rb') as f:
    assert hashlib.file_digest(f,'sha256').hexdigest()==digest
os.replace(root/'partial',dest)
