import json,subprocess,concurrent.futures as cf
from pathlib import Path
base='https://dl-cdn.alpinelinux.org/alpine/v3.17/main/aarch64/'
data=Path('data')
def get(pair):
    url,dest=pair
    if not dest.exists():subprocess.run(['curl','--retry','2','--max-time','80','-fsSL',url,'-o',dest],check=True)
    print(dest,flush=True)
jobs=[]
for block in (data/'index').read_text().split('\n\n'):
    d=dict(x.split(':',1) for x in block.splitlines() if ':' in x)
    if d.get('P') in 'python3 libexpat libbz2 libffi gdbm xz-libs mpdecimal ncurses-libs ncurses-terminfo-base readline sqlite-libs libgdbm'.split():
        file=d['P']+'-'+d['V']+'.apk'
        jobs.append((base+file,data/file))
for i in range(0,300,50):
    jobs.append((f'https://datasets-server.huggingface.co/rows?dataset=princeton-nlp%2FSWE-bench_Lite&config=default&split=test&offset={i}&length=50',data/f'test{i}.json'))
for item in json.load(open('dev.json'))['rows']:
    r=item['row']
    if r['repo'].split('/')[1] in ('marshmallow','pydicom'):
        jobs.append((f"https://codeload.github.com/{r['repo']}/tar.gz/{r['base_commit']}",data/(r['instance_id']+'.tgz')))
with cf.ThreadPoolExecutor(5) as pool:
    for f in cf.as_completed([pool.submit(get,j) for j in jobs]):
        if f.exception(): print(f.exception())
import hashlib
def wheel(spec):
    name,v=spec.split('==')
    files=json.loads(subprocess.check_output(['curl','-fsSL','--retry','2','https://pypi.org/pypi/'+name+'/'+v+'/json']))['urls']
    f=next(x for x in files if x['filename'].endswith('none-any.whl'))
    path=data/f['filename']
    get((f['url'],path))
    assert hashlib.sha256(path.read_bytes()).hexdigest()==f['digests']['sha256']
with cf.ThreadPoolExecutor(6) as pool:
    futures=[pool.submit(wheel,s) for s in 'pytest==7.4.4 pluggy==1.3.0 packaging==23.2 iniconfig==2.0.0 exceptiongroup==1.2.0 tomli==2.0.1 python-dateutil==2.8.2 six==1.16.0 pytz==2023.3 mock==4.0.3 mpmath==1.2.1 hypothesis==6.75.0 sortedcontainers==2.4.0 attrs==23.2.0 setuptools==65.5.1'.split()]
    for f in data.glob('test*.json'):
        for item in json.load(open(f))['rows']:
            r=item['row']
            if r['instance_id'] in ['sympy__sympy-'+n for n in ['21171','23262','21614','24909']]:
                futures.append(pool.submit(get,(f"https://codeload.github.com/{r['repo']}/tar.gz/{r['base_commit']}",data/(r['instance_id']+'.tgz'))))
    for fut in cf.as_completed(futures):
        if fut.exception(): print('FAIL',fut.exception())
s=json.loads(subprocess.check_output(['curl','-fsSL','https://pypi.org/pypi/simplejson/3.19.2/json']))
f=next(x for x in s['urls'] if x['packagetype']=='sdist')
get((f['url'],data/'simplejson.tar.gz'))
assert hashlib.sha256((data/'simplejson.tar.gz').read_bytes()).hexdigest()==f['digests']['sha256']
