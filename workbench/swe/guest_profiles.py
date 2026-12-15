"""Pinned Linux aarch64 packages for offline project checks. No repository code runs on the host."""
from pathlib import Path
import concurrent.futures, hashlib, json, subprocess, sys

CACHE = Path(__file__).resolve().parent/'data'/'wheels'
web = 'markupsafe==2.1.5 jinja2==3.1.2 click==8.1.7 itsdangerous==2.1.2 werkzeug==2.3.7 blinker==1.6.3'
science = 'tzdata==2024.1'
plots = 'pillow==10.3.0 kiwisolver==1.4.5 contourpy==1.2.1 cycler==0.12.1 fonttools==4.51.0 pyparsing==3.1.2'
profiles = {
 'flask':web+' python-dotenv==1.0.0',
 'django':'asgiref==3.7.2 sqlparse==0.4.4',
 'pytest':'toml==0.10.2 py==1.11.0 pluggy==0.13.1 wcwidth==0.2.13',
 'sphinx':web.replace('jinja2==3.1.2','jinja2==3.0.3')+' docutils==0.16 alabaster==0.7.13 babel==2.12.1 imagesize==1.4.1 snowballstemmer==2.2.0 requests==2.28.2 charset-normalizer==3.1.0 pygments==2.16.1 sphinxcontrib-applehelp==1.0.4 sphinxcontrib-devhelp==1.0.2 sphinxcontrib-htmlhelp==2.0.1 sphinxcontrib-jsmath==1.0.1 sphinxcontrib-qthelp==1.0.3 sphinxcontrib-serializinghtml==1.1.5',
 'pylint':'astroid==2.13.5 lazy-object-proxy==1.10.0 wrapt==1.16.0 tomlkit==0.12.3 isort==5.12.0 platformdirs==3.11.0 mccabe==0.7.0 dill==0.3.7 typing-extensions==4.8.0',
 'xarray':science+' dask==2021.3.0 toolz==0.12.0 partd==1.4.1 locket==1.0.0 fsspec==2023.1.0 cloudpickle==2.2.1 pyyaml==6.0.2',
 'seaborn':science+' '+plots,
 'matplotlib':science+' '+plots,
 'scikit-learn':'joblib==1.3.2 threadpoolctl==3.4.0',
 'astropy':''
}

import gzip,tarfile,zipfile,shutil
common = 'py3-numpy libgcc libstdc++ libgfortran libgomp openblas'
graphics = common+' py3-pandas py3-matplotlib freetype libpng brotli-libs qhull'
legacy = 'legacy-python3 legacy-libffi legacy-gdbm legacy-libssl1.1 legacy-libcrypto1.1'
native = {'pytest':legacy,'sphinx':legacy,'seaborn':graphics,'matplotlib':graphics,'scikit-learn':common+' py3-scipy py3-scikit-learn',
          'astropy':common,'xarray':common+' py3-pandas'}
LOCK = Path(__file__).with_name('linux-packages.json')

def packages(project):
    db=json.loads(LOCK.read_text())
    names=profiles[project].split()+native.get(project,'').split()
    return [db[key] for key in names]

def fetch(item):
    url,name,digest=item
    if not url.startswith(('https://files.pythonhosted.org/','https://dl-cdn.alpinelinux.org/')) or Path(name).name!=name:
        raise ValueError(name)
    target=CACHE/name
    if not target.exists():
        subprocess.run(['curl','-fsSL','--max-time','120','--retry','2',url,'-o',target],check=True)
    if hashlib.sha256(target.read_bytes()).hexdigest()!=digest:
        raise ValueError('Package checksum mismatch '+name)
    return name

def layer(project, image):
    from guest_check import _cpio_writer
    added=set()
    with gzip.open(image,'ab',compresslevel=1) as out:
        entry=_cpio_writer(out)
        def put(name,mode,data):
            path=Path(name)
            if path.is_absolute() or '..' in path.parts:raise ValueError(name)
            for parent in reversed(path.parents):
                if parent.parts and parent not in added:
                    entry(str(parent),0o040755)
                    added.add(parent)
            entry(str(path),mode,data)
        for _,name,digest in packages(project):
            package=CACHE/name
            if hashlib.sha256(package.read_bytes()).hexdigest()!=digest:raise ValueError(name)
            if name.endswith('.whl'):
                with zipfile.ZipFile(package) as wheel:
                    for f in wheel.namelist():
                        if not f.endswith('/'):put('extra/'+f,0o100644,wheel.read(f))
            else:
                with tarfile.open(package,'r:gz',ignore_zeros=True) as tar:
                    for obj in tar:
                        f=obj.name
                        if not f.startswith(('usr/lib/','lib/','usr/bin/python3.8')) or '__pycache__' in f:continue
                        if obj.isfile():put(f,0o100000|obj.mode,tar.extractfile(obj).read())
                        elif obj.issym():put(f,0o120777,obj.linkname.encode())
        entry('TRAILER!!!',0)

if __name__=='__main__':
    CACHE.mkdir(exist_ok=True,parents=True)
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        for name in pool.map(fetch,json.loads(LOCK.read_text()).values()):print(name)
