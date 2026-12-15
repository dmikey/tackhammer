"""One-time online cache preparation for offline.py after the app build."""
import concurrent.futures,hashlib,json,subprocess,sys,tarfile
from cohort import cohort,download
from harness import DATA,HERE,packages
from offline import preflight

def ensure(file,url,digest=None):
    dest=DATA/file
    if dest.exists():
        if digest and hashlib.sha256(dest.read_bytes()).hexdigest()!=digest:
            raise ValueError('Cached package failed verification: '+file)
        return
    tmp=dest.with_suffix(dest.suffix+'.part')
    subprocess.run(['curl','--max-time','90','--retry','2','-fsSL',url(),'-o',tmp],check=True)
    if digest and hashlib.sha256(tmp.read_bytes()).hexdigest()!=digest:
        raise ValueError('Downloaded package failed verification: '+file)
    tmp.replace(dest)

def upstream(file):
    if file.endswith('.apk'):
        return 'https://dl-cdn.alpinelinux.org/alpine/v3.17/main/aarch64/'+file
    name,version=('simplejson','3.19.2') if file=='simplejson.tar.gz' else file.split('-')[:2]
    response=subprocess.check_output(['curl','--retry','2','--max-time','60','-fsSL',f'https://pypi.org/pypi/{name}/{version}/json'])
    expected='simplejson-3.19.2.tar.gz' if name=='simplejson' else file
    return next(record['url'] for record in json.loads(response)['urls'] if record['filename']==expected)

def task_page(i):
    ensure(f'test{i}.json',lambda:f'https://datasets-server.huggingface.co/rows?dataset=princeton-nlp%2FSWE-bench_Lite&config=default&split=test&offset={i}&length=50')

def main():
    DATA.mkdir(exist_ok=True)
    subprocess.run([sys.executable,HERE.parent/'setup_guest.py'],check=True)
    pinned=json.loads((HERE/'guest-packages.json').read_text())
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        list(pool.map(lambda f:ensure(f,lambda:upstream(f),pinned[f]),pinned))
        list(pool.map(task_page,range(0,300,50)))
        list(pool.map(download,cohort().items()))
    packages()
    preflight()

if __name__=='__main__':main()
