"""Pinned Linux aarch64 packages for offline project checks. No repository code runs on the host."""
from pathlib import Path
import os
import concurrent.futures, hashlib, json, subprocess, sys

CACHE = Path(os.environ.get('TACKHAMMER_WHEEL_CACHE', Path(__file__).resolve().parent/'data'/'wheels'))
web = 'markupsafe==2.1.5 jinja2==3.1.2 click==8.1.7 itsdangerous==2.1.2 werkzeug==2.3.7 blinker==1.6.3'
science = 'tzdata==2024.1'
plots = 'pillow==10.3.0 kiwisolver==1.4.5 contourpy==1.2.1 cycler==0.12.1 fonttools==4.51.0 pyparsing==3.1.2'
profiles = {
 'flask':web+' python-dotenv==1.0.0',
 'django':science+' asgiref==3.7.2 sqlparse==0.4.4 pillow==10.3.0 jinja2==3.1.2 markupsafe==2.1.5 docutils==0.20.1',
 'sympy':'py==1.11.0',
 'pytest':'importlib-metadata==4.13.0 zipp==3.15.0 atomicwrites==1.4.0 toml==0.10.2 py==1.11.0 pluggy==0.13.1 wcwidth==0.2.13',
 'sphinx':'html5lib==1.1 six==1.16.0 webencodings==0.5.1 '+web.replace('jinja2==3.1.2','jinja2==3.0.3')+' docutils==0.16 alabaster==0.7.13 babel==2.12.1 imagesize==1.4.1 snowballstemmer==2.2.0 requests==2.28.2 charset-normalizer==3.1.0 pygments==2.16.1 sphinxcontrib-applehelp==1.0.4 sphinxcontrib-devhelp==1.0.2 sphinxcontrib-htmlhelp==2.0.1 sphinxcontrib-jsmath==1.0.1 sphinxcontrib-qthelp==1.0.3 sphinxcontrib-serializinghtml==1.1.5',
 'pylint':'py==1.11.0 toml==0.10.2 astroid==2.13.5 lazy-object-proxy==1.10.0 wrapt==1.16.0 tomlkit==0.12.3 isort==5.12.0 platformdirs==3.11.0 mccabe==0.7.0 dill==0.3.7 typing-extensions==4.8.0',
 'xarray':science+' dask==2021.3.0 toolz==0.12.0 partd==1.4.1 locket==1.0.0 fsspec==2023.1.0 cloudpickle==2.2.1 pyyaml==6.0.2',
 'seaborn':science+' '+plots,
 'matplotlib':science+' '+plots+' setuptools-scm-git-archive==1.4.1 pybind11==2.10.4 setuptools-scm==7.1.0 tomli==2.0.1 typing-extensions==4.8.0',
 'scikit-learn':'cython==0.29.37 joblib==1.3.2 threadpoolctl==3.4.0',
 'astropy':'extension-helpers==1.1.1 pyyaml==6.0.2 pyerfa==2.0.1.5 astropy-iers-data==0.2024.5.27.0.30.8',
 'requests':'blinker==1.6.3 httpbin==0.7.0 flask==2.0.3 werkzeug==2.0.3 decorator==5.1.1 six==1.16.0 raven==6.10.0 itsdangerous==2.0.1 click==8.1.7 jinja2==3.0.3 markupsafe==2.1.5'
}

import gzip,tarfile,zipfile,shutil
common = 'py3-numpy libgcc libstdc++ libgfortran libgomp openblas'
graphics = common+' py3-pandas py3-matplotlib freetype libpng brotli-libs qhull'
legacy = 'legacy-python3 legacy-libffi legacy-gdbm legacy-libssl1.1 legacy-libcrypto1.1'
compiler = ' gcc g++ binutils musl-dev python-headers python3-dev cython py3-numpy-dev py3-setuptools gmp isl25 mpc1 mpfr4 libatomic libstdc++-dev'
native = {'flask':'modern-python3 modern-libcrypto3 modern-libssl3 modern-libexpat modern-libffi modern-mpdecimal modern-gdbm modern-sqlite-libs modern-xz-libs modern-libbz2 modern-zlib','requests':'py3-brotli brotli-libs libgcc libstdc++','pytest':legacy,'sphinx':legacy+' git libcurl libcrypto3 libssl3 libexpat pcre2 nghttp2-libs brotli-libs','seaborn':graphics,'matplotlib':common+compiler+' freetype libpng brotli-libs qhull build-qhull-dev build-freetype-dev build-libpng-dev build-zlib-dev build-linux-headers build-pkgconf','scikit-learn':common+' py3-scipy py3-pandas'+compiler,
          'astropy':common+compiler,'xarray':common+' py3-pandas'}
profiles['sphinx-modern'] = profiles['sphinx'].replace('docutils==0.16','docutils==0.20.1').replace('jinja2==3.0.3','jinja2==3.1.2')
native['sphinx-modern'] = native['sphinx'].removeprefix(legacy).strip()
profiles['astropy-legacy'] = profiles['astropy']+' astropy-helpers==4.0.1 jinja2==3.1.2 markupsafe==2.1.5'
native['astropy-legacy'] = native['astropy']
LOCK = Path(__file__).with_name('linux-packages.json')

def packages(project):
    db=json.loads(LOCK.read_text())
    names=profiles[project].split()+native.get(project,'').split()
    # Opt-in isolated runtimes for repositories predating Python 3.8 / pytest 7.2.
    if project=='sympy' and os.environ.get('SWE_PY37')=='1':
        names += 'python3-3.7.10-r0 libffi-3.2.1-r6 gdbm-1.13-r1 libssl1.1-1.1.1k-r0 libcrypto1.1-1.1.1k-r0 pluggy==1.2.0 importlib-metadata==4.13.0 zipp==3.15.0 typing-extensions==4.7.1 exceptiongroup==1.1.3'.split()
    if project=='astropy-legacy' and os.environ.get('SWE_PYTEST71')=='1':
        names += ['pytest==7.1.3','py==1.11.0']
    if project=='astropy-legacy' and os.environ.get('SWE_NUMPY118')=='1':
        names=[n for n in names if n not in ('py3-numpy','py3-numpy-dev','openblas')]
        names+=legacy.split()+'py3-numpy-1.18.4-r0 py3-numpy-dev-1.18.4-r0 python3-dev-3.8.10-r0 openblas-0.3.9-r2'.split()
    if project=='matplotlib':
        names = [n for n in names if not n.startswith(('contourpy==','pillow=='))]
        names += ['py3-pandas'] + [key for key in db if key.startswith('render-')]
    return [db[key] for key in names]

def checksum(path):
    with path.open('rb') as stream:
        sha = hashlib.sha256()
        for block in iter(lambda: stream.read(262144),b''):
            sha.update(block)
        return sha.hexdigest()

def fetch(item):
    url,name,digest=item
    if not url.startswith(('https://download.savannah.gnu.org/releases/freetype/freetype-old/','https://files.pythonhosted.org/','https://dl-cdn.alpinelinux.org/')) or Path(name).name!=name:
        raise ValueError(name)
    target=CACHE/name
    if not target.exists():
        subprocess.run(['curl','-fsSL','--max-time','120','--retry','2',url,'-o',target],check=True)
    if checksum(target)!=digest:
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
            if checksum(package)!=digest:raise ValueError(name)
            if name in ('freetype-2.6.1.tar.gz','contourpy-1.0.1.tar.gz'):
                put('extra/'+name,0o100644,package.read_bytes())
            elif name.endswith('.whl'):
                with zipfile.ZipFile(package) as wheel:
                    for f in wheel.namelist():
                        if not f.endswith('/'):put('extra/'+f,0o100644,wheel.read(f))
            else:
                with tarfile.open(package,'r:gz',ignore_zeros=True) as tar:
                    for obj in tar:
                        f=obj.name
                        if name.startswith('astropy-helpers-'):
                            source=f.partition('/')[2]
                            if obj.isfile() and source.startswith('astropy_helpers/') and source.endswith('.py'):
                                put('extra/'+source,0o100644,tar.extractfile(obj).read())
                            continue
                        if name.startswith('pyerfa-'):
                            source=f.partition('/')[2]
                            if obj.isfile() and source.startswith(('erfa/','liberfa/erfa/src/')) and source.endswith(('.c','.h','.py')):
                                put('extra/'+source,0o100644,tar.extractfile(obj).read())
                            continue
                        if name.startswith('python3-3.10.') and not f.startswith('usr/include/'):continue
                        if not f.startswith(('usr/lib/','lib/','usr/bin/','usr/include/','usr/libexec/','usr/share/ghostscript/','usr/share/fonts/','etc/fonts/')) or '__pycache__' in f:continue
                        if obj.isfile() or obj.islnk():put(f,0o100000|(tar.getmember(obj.linkname).mode if obj.islnk() else obj.mode),tar.extractfile(obj).read())
                        elif obj.issym():put(f,0o120777,obj.linkname.encode())
        entry('TRAILER!!!',0)

if __name__=='__main__':
    CACHE.mkdir(exist_ok=True,parents=True)
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        for name in pool.map(fetch,json.loads(LOCK.read_text()).values()):print(name)
