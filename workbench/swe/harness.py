"""Isolated SWE-bench Lite adaptation. The solver never receives evaluator fields."""
import base64,gzip,hashlib,io,json,os,re,subprocess,sys,tarfile,tempfile,time,zipfile,zlib
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from guest_check import GUEST,DIGESTS,archive,append_files
from functools import lru_cache,wraps
from contextvars import ContextVar
from contextlib import contextmanager
import shutil
DATA=HERE/'data'
DEV=['marshmallow-code__marshmallow-'+i for i in ['1359','1343']]+['pydicom__pydicom-'+i for i in ['1694','1413','901','1139','1256']]
TEST=['sympy__sympy-'+i for i in ['21171','23262','21614','24909']]
def rows():
    for path in [HERE/'dev.json',*DATA.glob('test*.json')]:
        for entry in json.loads(path.read_text())['rows']:
            row=entry['row']
            if row['instance_id'] in DEV+TEST:
                assert not entry['truncated_cells']
                yield row
def extract(row,root):
    created=set()
    with tarfile.open(DATA/(row['instance_id']+'.tgz')) as tar:
        for entry in tar:
            # Only regular files are extracted, so no historical link targets are needed.
            tar.members.clear()
            if not entry.isfile(): continue
            base,_,name=entry.name.partition('/')
            parts = name.split('/')
            if not base.endswith(row['base_commit']) or not name or '..' in parts or name.startswith('/'):
                raise ValueError('Invalid archive path')
            if '.git' in parts: continue
            path=root/name
            if path.parent not in created:
                path.parent.mkdir(parents=True,exist_ok=True)
                created.add(path.parent)
            with tar.extractfile(entry) as src, path.open('wb') as dst:
                shutil.copyfileobj(src, dst, length=256*1024)

def apply(root,patch):
    subprocess.run(['/usr/bin/git','-c','core.hooksPath=/dev/null','apply','--whitespace=nowarn','-'],cwd=root,input=patch.encode(),check=True,capture_output=True)

def packages():
    output=DATA/'runtime2.tar'
    if output.exists():return
    with tarfile.open(output,'w') as dest:
        with tarfile.open(DATA/'simplejson.tar.gz') as src:
            for e in src:
                rel=e.name.partition('/')[2]
                if rel.startswith('simplejson/') and rel.endswith('.py') and '..' not in rel:
                    raw=src.extractfile(e)
                    e.name='deps/'+rel
                    dest.addfile(e,raw)
        for path in DATA.glob('*.apk'):
            with tarfile.open(path,'r:gz',ignore_zeros=True) as tar:
                for e in tar:
                    if not e.name.startswith(('usr/lib/','usr/bin/python','lib/')) or '__pycache__' in e.name:continue
                    if e.isfile():dest.addfile(e,tar.extractfile(e))
                    elif e.issym():dest.addfile(e)
        for path in DATA.glob('*none-any.whl'):
            with zipfile.ZipFile(path) as wheel:
                for n in wheel.namelist():
                    if n.endswith('/'): continue
                    raw=wheel.read(n)
                    e=tarfile.TarInfo('deps/'+n)
                    e.size=len(raw)
                    dest.addfile(e,io.BytesIO(raw))
BOOT=b"""#!/bin/sh
export PATH=/usr/bin:/bin:/usr/sbin:/sbin HOME=/tmp PYTHONPATH=/repo:/repo/src:/deps PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
mount -t proc proc /proc
mount -t devtmpfs devtmpfs /dev
mkdir -p /dev/shm
mount -t tmpfs -o size=32m,mode=1777 tmpfs /dev/shm
tar xf /runtime.tar
rm /runtime.tar
mkdir /repo
cd /repo
tar xf /case.tar
rm /case.tar
timeout 22 python3 /check.py >/out 2>&1
if [ -s /receipt ]; then
echo START_RESULT
cat /receipt
echo END_RESULT
else
tail -c 2400 /out
fi
echo IMPULSE_GUEST_OK
poweroff -f
"""
CHECK=b"""
import pytest,sys,json,base64,zlib,os
# Old dependencies imported ABCs directly before Python 3.10.
import collections,collections.abc
for name in collections.abc.__all__:
    if not hasattr(collections,name):setattr(collections,name,getattr(collections.abc,name))
os.chdir('/repo')
results={}
notes=[]
class Record:
 def pytest_runtest_logreport(self,report):
    if report.when=='call' or report.outcome!='passed':
        results[report.nodeid]=report.outcome
    if report.failed and len(notes)<6:notes.append(str(report.longrepr)[-420:])
 def pytest_collectreport(self,report):
    if report.failed:notes.append(str(report.longrepr)[-580:])
status=pytest.main(['-c','/repo/empty.ini','--rootdir=/repo','--disable-warnings','-q','--tb=short']+json.load(open('/targets')),plugins=[Record()])
if status in (3,4):sys.stdout.flush();sys.stderr.flush();notes.append(open('/out').read()[-600:])
with open('/receipt','w') as f:print(base64.b64encode(zlib.compress(json.dumps([int(status),results,notes]).encode())).decode(),file=f)
"""
@lru_cache(maxsize=1)
def _runtime_image(runtime, identity, boot):
    """Cache only the immutable VM prefix for this verifier process."""
    with tempfile.TemporaryDirectory() as tmp:
        image = Path(tmp)/'runtime.gz'
        archive(b'',False,image,extra={'runtime.tar':runtime},boot=boot)
        return image.read_bytes()


def _identity(path):
    stat = path.stat()
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns


def compact_runtime(runtime, prefix, *, project=None):
    """Mount the runtime directly from initramfs without a second in-guest copy."""
    from guest_check import _cpio_writer
    boot = BOOT.replace(b'tar xf /runtime.tar\nrm /runtime.tar\n',b'')
    boot = boot.replace(b'mkdir /repo\ncd /repo\ntar xf /case.tar\nrm /case.tar',b'cd /repo || exit 1')
    if project:
        boot=boot.replace(b'/repo:/repo/src:/deps',b'/repo:/repo/src:/repo/lib:/extra:/deps')
        if project == 'flask':
            boot=boot.replace(b'python3 /check.py',b'/usr/bin/python3.11 /check.py')
        if project == 'astropy-legacy':
            boot=boot.replace(b'timeout 22',br'''(
set -e
inc=$(python3 -c 'import numpy; print(numpy.get_include())')
cc() { gcc -O0 -g0 -fPIC -shared -I/usr/include/python3.10 -I"$inc" "$@" -lm; }
if [ -f astropy/_erfa/ufunc.c.templ ]; then
    python3 -c 'import runpy; runpy.run_path("astropy/_erfa/erfa_generator.py")["main"](verbose=False)'
    cc -Icextern/erfa astropy/_erfa/ufunc.c astropy/_erfa/pav2pv.c astropy/_erfa/pv2pav.c cextern/erfa/*.c -o astropy/_erfa/ufunc.so
    if [ -f astropy/wcs/setup_package.py ]; then
        SETUPTOOLS_USE_DISTUTILS=stdlib CFLAGS="-O0 -g0" python3 - <<'PYBUILD' || exit 1
import collections,collections.abc
for k in collections.abc.__all__:
    if not hasattr(collections,k):setattr(collections,k,getattr(collections.abc,k))
import builtins, numpy, runpy, setuptools
from pathlib import Path
from astropy_helpers.version_helpers import generate_version_py
builtins._ASTROPY_SETUP_=True
from astropy_helpers.setup_helpers import register_commands
import ast
module=ast.parse(Path('setup.py').read_text())
version=next((n.value.value for n in module.body if isinstance(n,ast.Assign)
              and isinstance(n.value,ast.Constant) and getattr(n.targets[0],'id','')=='VERSION'),None)
register_commands('astropy', version)
if not Path('astropy/version.py').exists():
    generate_version_py('astropy',version=version,debug=False,uses_git=False)
ext=runpy.run_path("astropy/wcs/setup_package.py")["get_extensions"]()
setuptools.setup(name="astropy",packages=[],include_dirs=[numpy.get_include()],ext_modules=ext,script_args=["build_ext","--inplace","-j","2"])
PYBUILD
        ls astropy/wcs/_wcs*.so || exit 1
    fi
else
    python3 -c 'import runpy; g=runpy.run_path("astropy/_erfa/erfa_generator.py"); g["main"](g["DEFAULT_ERFA_LOC"], "astropy/_erfa/core.py", g["DEFAULT_TEMPLATE_LOC"], verbose=False)'
cc -Icextern/erfa astropy/_erfa/core.c cextern/erfa/*.c -o astropy/_erfa/_core.so
fi
if [ -f astropy/utils/src/compiler.c ]; then cc astropy/utils/src/compiler.c -o astropy/utils/_compiler.so; fi
if [ -f astropy/io/fits/src/compressionmodule.c ]; then
    cc -Icextern/cfitsio/lib -Icextern/cfitsio/zlib astropy/io/fits/src/compressionmodule.c cextern/cfitsio/lib/*.c cextern/cfitsio/zlib/*.c -o astropy/io/fits/compression.so
fi
for file in astropy/table/*.pyx astropy/io/fits/_utils.pyx; do
    if [ -f "$file" ]; then
        python3 -m cython -3 "$file" -o /tmp/module.c
        cc /tmp/module.c -o "${file%.pyx}.so"
    fi
done
if [ -f astropy/io/ascii/cparser.pyx ]; then
    python3 -m cython -3 astropy/io/ascii/cparser.pyx
    cc -Iastropy/io/ascii astropy/io/ascii/cparser.c astropy/io/ascii/src/tokenizer.c -o astropy/io/ascii/cparser.so
fi
) >/build.log 2>&1 || { tail -c 1400 /build.log; echo IMPULSE_GUEST_OK; poweroff -f; exit 1; }
timeout 22''')
            if os.environ.get('SWE_NUMPY118')=='1':
                boot=boot.replace(b'python3 -m cython',b'/usr/bin/python3.10 -m cython')
                # Cython stays on the compiler runtime. Build against the target ABI.
                boot=boot.replace(b'include/python3.10',b'include/python3.8').replace(b'python3 -c',b'python3.8 -c')
                boot=boot.replace(b'python3 /check.py',b'python3.8 /check.py').replace(b'python3 - <<',b'python3.8 - <<')
        if project == 'astropy':
            boot=boot.replace(b'timeout 22',br'''(
set -e
src=/extra/liberfa/erfa/src
inc=$(python3 -c 'import numpy; print(numpy.get_include())')
cc() { gcc -O0 -g0 -fPIC -shared -I/usr/include/python3.10 -I"$inc" "$@" -lm; }
cc -I"$src" -DPACKAGE_VERSION='"2.0.1"' -DPACKAGE_VERSION_MAJOR=2 -DPACKAGE_VERSION_MINOR=0 -DPACKAGE_VERSION_MICRO=1 -DSOFA_VERSION='"20231011"' /extra/erfa/ufunc.c $(find "$src" -name '*.c' ! -name 't_*') -o /extra/erfa/ufunc.so
if [ -f astropy/time/src/parse_times.c ]; then cc astropy/time/src/parse_times.c -o astropy/time/_parse_times.so; fi
if [ -f astropy/utils/src/compiler.c ]; then cc astropy/utils/src/compiler.c -o astropy/utils/_compiler.so; fi
for file in astropy/table/*.pyx astropy/io/fits/_utils.pyx astropy/stats/_stats.pyx astropy/cosmology/scalar_inv_efuncs.pyx; do
    if [ -f "$file" ]; then
        python3 -m cython -3 "$file" -o /tmp/module.c
        cc /tmp/module.c -o "${file%.pyx}.so"
    fi
done
if [ -f astropy/io/ascii/cparser.pyx ]; then
    python3 -m cython -3 astropy/io/ascii/cparser.pyx
    cc -Iastropy/io/ascii astropy/io/ascii/cparser.c astropy/io/ascii/src/tokenizer.c -o astropy/io/ascii/cparser.so
fi
for setup in astropy/wcs/setup_package.py astropy/io/fits/_tiled_compression/setup_package.py; do
    [ -f "$setup" ] || continue
    SETUPTOOLS_USE_DISTUTILS=stdlib CFLAGS="-O0 -g0" python3 -c 'import runpy,setuptools,sys; ext=runpy.run_path(sys.argv[1])["get_extensions"](); setuptools.setup(name="astropy",packages=[],ext_modules=ext,script_args=["build_ext","--inplace","-j","2"])' "$setup"
done
python3 -c 'import erfa'
) >/build.log 2>&1 || { tail -c 1600 /build.log; echo IMPULSE_GUEST_OK; poweroff -f; exit 1; }
timeout 22''')
        if project == 'matplotlib':
            boot=boot.replace(b'timeout 22',b"""mkdir -p build
tar -xzf /extra/freetype-2.6.1.tar.gz -C build
tar -xzf /extra/contourpy-1.0.1.tar.gz -C /tmp
cpdir=/tmp/contourpy-1.0.1
export GS_OPTIONS=-dNEWPDF=false
export PYTHONPATH="$cpdir/lib:$PYTHONPATH"
g++ -std=c++17 -shared -fPIC -O0 -g0 -ffp-contract=off -DNDEBUG -DCONTOURPY_CXX11=0 -DCONTOURPY_DEBUG=0 -DCONTOURPY_VERSION=1.0.1 -I/usr/include/python3.10 -I/extra/pybind11/include "$cpdir"/src/*.cpp -o "$cpdir/lib/contourpy/_contourpy.so" >/contour.log 2>&1 || { tail -c 1200 /contour.log; echo IMPULSE_GUEST_OK; poweroff -f; exit 1; }
export CFLAGS="-O0 -g0 -ffp-contract=off" CXXFLAGS="-O0 -g0 -ffp-contract=off" MPLSETUPCFG=/tmp/mpl.cfg
printf '[libs]\\nsystem_freetype=false\\nsystem_qhull=true\\n' >"$MPLSETUPCFG"
timeout 180 python3 setup.py build_ext --inplace -j 2 >/build.log 2>&1 || { tail -c 1500 /build.log; echo IMPULSE_GUEST_OK; poweroff -f; exit 1; }
timeout 22""")
        if project == 'scikit-learn':
            boot=boot.replace(b'timeout 22',b"""export SKLEARN_SITE_JOBLIB=1 CFLAGS="-O0 -g0" CXXFLAGS="-O0 -g0" SETUPTOOLS_USE_DISTUTILS=stdlib
# Some numpy.distutils releases append -O2 after CFLAGS. Keep build
# optimization bounded for this offline verification job.
mkdir -p /tmp/cc
for tool in gcc g++; do
    printf '#!/bin/sh\\nexec /usr/bin/%s "$@" -O0 -g0\\n' "$tool" > /tmp/cc/"$tool"
    chmod +x /tmp/cc/"$tool"
done
export PATH=/tmp/cc:$PATH CC=gcc CXX=g++
timeout 240 python3 setup.py build_ext --inplace -j 2 >/build.log 2>&1 || { tail -c 1700 /build.log; echo IMPULSE_GUEST_OK; poweroff -f; exit 1; }
timeout 22""")
        if project == 'requests':
            boot=boot.replace(b'timeout 22', b"""ip link set lo up
export HTTPBIN_URL=http://127.0.0.1:8080/
(cd /tmp && PYTHONPATH=/extra:/deps python3 -c 'from httpbin import app; app.run(host="127.0.0.1", port=8080, threaded=True)') >/httpbin.log 2>&1 &
server=$!
python3 -c 'import socket,time
for _ in range(100):
    try:
        socket.create_connection(("127.0.0.1",8080),.2).close()
        break
    except OSError: time.sleep(.05)
else: raise SystemExit(1)' || { tail /httpbin.log; echo IMPULSE_GUEST_OK; poweroff -f; exit 1; }
timeout 22""")
            boot=boot.replace(b'if [ -s /receipt ]',b'kill "$server" 2>/dev/null\nif [ -s /receipt ]')
        if project == 'sympy' and os.environ.get('SWE_PY37')=='1':
            boot=boot.replace(b'python3 /check.py',b'/usr/bin/python3.7 /check.py')
        if project in ('sphinx','pytest'):
            boot=boot.replace(b'python3 /check.py',b'/usr/bin/python3.8 /check.py')
        if project.startswith('sphinx'):
            # newc archive entries use epoch zero. EPUB uses ZIP timestamps,
            # which cannot represent dates before 1980.
            boot=boot.replace(b'timeout 22',b'find /repo -type f -exec touch -t 200001010000 {} +\ntimeout 22')
        if project == 'django':
            boot=boot.replace(b'timeout 22',b"""export PYTHONPATH=/repo/tests:$PYTHONPATH DJANGO_SETTINGS_MODULE=test_sqlite
# Management-command subprocesses may reset PYTHONPATH.
mkdir -p /usr/lib/python3.10/site-packages
printf '/extra\\n/deps\\n/repo\\n' > /usr/lib/python3.10/site-packages/guest.pth
timeout 22""")
        boot=boot.replace(b'timeout 22',b'export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MPLBACKEND=Agg LC_ALL=C.UTF-8\ntimeout 100')
        if project=='matplotlib':
            boot=boot.replace(b'timeout 100 python3 /check.py',b'timeout 200 python3 /check.py')
    archive(b'',False,prefix,boot=boot)
    with tarfile.open(runtime) as tar, gzip.open(prefix,'ab',compresslevel=1) as out:
        entry = _cpio_writer(out)
        dirs = set()
        for item in tar:
            path = Path(item.name)
            if path.is_absolute() or '..' in path.parts or path.parts[0] not in ('usr','lib','deps'):
                raise ValueError('Invalid runtime path')
            for parent in reversed(path.parents):
                if parent.parts and parent not in dirs:
                    entry(str(parent),0o040755)
                    dirs.add(parent)
            if item.issym():
                entry(str(path),0o120777,item.linkname.encode())
            elif item.isfile():
                entry(str(path),0o100000|item.mode,tar.extractfile(item).read())
            else:
                raise ValueError('Unexpected runtime entry')
        entry('TRAILER!!!',0)


@lru_cache(maxsize=1)
def environment_cache():
    return tempfile.TemporaryDirectory(prefix='tackhammer-verifier-')

def persistent_layer(project, runtime, directory):
    """Cache only the trusted boot prefix. Never persist a checkout or test state."""
    import guest_profiles as profiles
    from guest_check import __file__ as guest_module
    directory.mkdir(parents=True,exist_ok=True,mode=0o700)
    stat = directory.stat()
    if directory.is_symlink() or stat.st_uid != os.getuid() or stat.st_mode & 0o077:
        raise ValueError('Use a private VM cache directory (mode 0700).')
    inputs = [runtime, Path(__file__), Path(guest_module), Path(profiles.__file__), GUEST/'rootfs.tar.gz']
    spec = [project,profiles.packages(project),[profiles.checksum(path) for path in inputs]]
    key = hashlib.sha256(json.dumps(spec).encode()).hexdigest()
    image = directory/(key+'.gz')
    seal = directory/(key+'.sha256')
    if (image.is_file() and not image.is_symlink() and seal.is_file() and not seal.is_symlink()
            and profiles.checksum(image)==seal.read_text()):
        return image
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        fresh = Path(tmp)/'boot.gz'
        compact_runtime(runtime,fresh,project=project)
        profiles.layer(project,fresh)
        stamp = Path(tmp)/'digest'
        stamp.write_text(profiles.checksum(fresh))
        fresh.replace(image)
        stamp.replace(seal)
    return image


@lru_cache(maxsize=16)
def environment(project):
    # Only the read-only boot layer is reused. Each checkout and VM stays isolated.
    if folder := os.environ.get('TACKHAMMER_VM_CACHE'):
        return persistent_layer(project,DATA/'runtime2.tar',Path(folder))
    from guest_profiles import layer
    with tempfile.NamedTemporaryFile(dir=environment_cache().name,delete=False) as f:
        image=Path(f.name)
    compact_runtime(DATA/'runtime2.tar',image,project=project)
    layer(project,image)
    return image

_prediction_owner=ContextVar('prediction_owner',default=None)

@contextmanager
def prediction_owner(slot,unload):
    token=_prediction_owner.set((slot,unload))
    try:
        yield
    finally:
        _prediction_owner.reset(token)

def without_residency(run):
    """Blocking VM work must not reserve a model. Only the slot owner may yield."""
    @wraps(run)
    def invoke(*args,**kwargs):
        owner=_prediction_owner.get()
        if not owner or owner[0].active is None:
            return run(*args,**kwargs)
        slot,unload=owner
        unload()
        slot.release()
        started=time.monotonic()
        try:
            return run(*args,**kwargs)
        finally:
            if hasattr(slot,'vm_seconds'):
                slot.vm_seconds += time.monotonic()-started
            slot.acquire()
    return invoke

@without_residency
def guest(root,targets,*,timings=None,script=CHECK, prefix=None, compact=False, project=None):
    start=time.perf_counter()
    packages()
    for n,d in DIGESTS.items():
        with (GUEST/n).open('rb') as stream:
            if hashlib.file_digest(stream,'sha256').hexdigest()!=d:
                raise ValueError('Unexpected guest image digest')
    helper=HERE.parents[1]/'Tackhammer.app/Contents/MacOS/ImpulseGuest'
    if not helper.exists():helper=Path.home()/'Applications/Tackhammer.app/Contents/MacOS/ImpulseGuest'
    with tempfile.TemporaryDirectory() as d:
        base=Path(d)
        if project:
            compact=True
            prefix=environment(project)
        case=base/'case.tar'
        if not compact:
            with tarfile.open(case,'w') as tar:
                for folder,dirs,names in os.walk(root):
                    dirs[:] = [d for d in dirs if d!='.git']
                    relative = os.path.relpath(folder,root)
                    for name in names:
                        if name=='.git':
                            continue
                        path = os.path.join(folder,name)
                        arcname = name if relative=='.' else os.path.join(relative,name)
                        info = tar.gettarinfo(path,arcname)
                        if info and info.isfile():
                            with open(path,'rb') as stream:
                                tar.addfile(info,stream)
                tar.addfile(tarfile.TarInfo('empty.ini'))
        image=base/'init.gz'
        packed=time.perf_counter()
        runtime = DATA/'runtime2.tar'
        key = (_identity(runtime), _identity(GUEST/'rootfs.tar.gz'))
        hits = _runtime_image.cache_info().hits
        if prefix is None:
            image.write_bytes(_runtime_image(runtime,key,BOOT))
            cached = _runtime_image.cache_info().hits > hits
        else:
            # Keep the probe image on disk while model weights are resident.
            cached = prefix.exists()
            if not cached:
                archive(b'',False,prefix,extra={'runtime.tar':runtime},boot=BOOT)
            shutil.copyfile(prefix,image)
        ready=time.perf_counter()
        if compact:
            from guest_check import _cpio_writer
            with gzip.open(image,'ab',compresslevel=1) as out:
                entry = _cpio_writer(out)
                for folder,dirs,names in os.walk(root):
                    dirs[:] = [d for d in dirs if d!='.git']
                    relative = Path('repo')/Path(folder).relative_to(root)
                    entry(str(relative),0o040755)
                    for name in names:
                        p = Path(folder)/name
                        if name not in ('.git',) and not p.is_symlink() and p.is_file():
                            entry(str(relative/name),0o100000 | (p.stat().st_mode & 0o777),p)
                entry('repo/empty.ini',0o100644)
                entry('check.py',0o100644,script)
                entry('targets',0o100644,json.dumps(targets).encode())
                entry('TRAILER!!!',0)
        else:
            append_files(image,{'case.tar':case,'check.py':script,'targets':json.dumps(targets).encode()})
        launched=time.perf_counter()
        serial=base/'log'
        result=subprocess.run([helper,GUEST/'Image',image,serial]+(['--build'] if project else ['--verify-compact'] if compact else []),timeout=420 if project in ("matplotlib","scikit-learn") else 175 if project else 40,capture_output=True)
        if timings is not None:
            timings.update(pack_s=packed-start,runtime_s=ready-packed,runtime_cached=cached,
                           overlay_s=launched-ready,vm_s=time.perf_counter()-launched)
        s=serial.read_text(errors='replace') if serial.exists() else ''
        m=re.search('START_RESULT\\s+([A-Za-z0-9+/=]+)\\s+END_RESULT',s)
        if not m: raise RuntimeError(result.stderr.decode()[-200:]+s[-1000:])
        decoder = zlib.decompressobj()
        data = decoder.decompress(base64.b64decode(m[1]), 8*1024*1024)
        if not decoder.eof:
            raise ValueError('Invalid or oversized VM receipt')
        return json.loads(data)

def match_parameter_ids(results, expected):
    """Resolve whitespace-truncated pytest parameter IDs only on a unique token."""
    tokens={}
    for node in results:
        token=node.partition(' ')[0]
        if token in tokens:
            tokens[token]=None
        else:
            tokens[token]=node
    matched=dict(results)
    for label in expected:
        node=tokens.get(label)
        if (node and label not in results and node not in expected
                and '[' in label and node.endswith(']')):
            matched[label]=results[node]
    return matched


def compare_baseline(results, failing, passing, status):
    """Extra diagnostic only. Never relax strict baseline or post-patch criteria."""
    if status != 1 or not failing or any(results.get(k)!='passed' for k in passing):
        return False
    seen={results.get(k) for k in failing}
    return bool(seen & {'failed','body_error'}) and seen <= {'failed','body_error','passed'}


def runtime_profile(root, project=None):
    """Choose dependencies from checkout layout before any test is selected."""
    from guest_profiles import profiles
    if project is None:
        packages={name:name.replace('-', '_') for name in profiles if not name.endswith(('-legacy','-modern'))}
        packages.update({'scikit-learn':'sklearn','pytest':'_pytest'})
        project=next((name for name,package in packages.items() if
                      any((root/parent/package/'__init__.py').is_file() for parent in ('.','src','lib'))),None)
    if project=='astropy' and any((root/'astropy/_erfa'/name).is_file() for name in ('core.c.templ','ufunc.c.templ')) and (root/'cextern/erfa/erfa.h').is_file():
        project='astropy-legacy'
    if project=='sphinx':
        for name in ('setup.py','setup.cfg','pyproject.toml'):
            file=root/name
            if file.is_file() and re.search(r'docutils\s*>=\s*0\.(?:18|19|20)\b',file.read_text(errors='replace')):
                project='sphinx-modern'
                break
    return project


def evaluate(row,root,patch='',*,timings=None,prefix=None,compact=False,original=False,details=None):
    if patch:apply(root,patch)
    if not original:apply(root,row['test_patch'])
    files=re.findall(r'^\+\+\+ b/(.*\.py)$',row['test_patch'],re.M)
    assert files
    from guest_profiles import profiles
    project=row['repo'].split('/')[-1]
    script=CHECK
    project=runtime_profile(root,project)
    if project=='matplotlib':
        version=root/'lib/matplotlib/_version.py'
        if not version.exists():
            version.write_text('version = '+repr(row['version'])+'\n')
    if project=='django':
        # Use Django's own discovery and suite lifecycle. Pytest can collect
        # imported views as functions and bypass Django's test database setup.
        script=CHECK.split(b'os.chdir')[0]+b'''import runtests, inspect, unittest
labels=[p.removeprefix("tests/")[:-3].replace("/",".") for p in json.load(open("/targets"))]
setup=getattr(runtests,'setup_run_tests',None) or runtests.setup
options=dict(verbosity=0,test_labels=labels,parallel=1,start_at=None,start_after=None)
setup(**{k:options[k] for k in inspect.signature(setup).parameters if k in options})
from django.test.runner import DiscoverRunner
os.chdir('/repo')
results, descriptions, notes = {}, {}, []
class Record(unittest.TextTestResult):
    def record(self,test,value):
        parts=test.id().rsplit('.',2)
        if len(parts)!=3:
            return
        module,cls,method=parts
        key='tests/'+module.replace('.','/')+'.py::'+cls+'::'+method
        if key in results and results[key]!=value:
            value='inconsistent'
        results[key]=value
        label=test.shortDescription()
        if label:
            descriptions.setdefault(label,set()).add(key)
    def addSuccess(self,test):
        self.record(test,'passed')
        super().addSuccess(test)
    def addFailure(self,test,err):
        self.record(test,'failed')
        super().addFailure(test,err)
    def addError(self,test,err):
        # Separate exceptions in a running test from setup/import errors.
        method=getattr(test,getattr(test,'_testMethodName',''),None)
        code=getattr(method,'__code__',None)
        tb=err[2]
        while tb and tb.tb_frame.f_code is not code:
            tb=tb.tb_next
        self.record(test,'body_error' if tb else 'error')
        super().addError(test,err)
    def addSkip(self,test,reason):
        self.record(test,'skipped')
        super().addSkip(test,reason)
    def addSubTest(self,test,subtest,err):
        if err:
            self.record(test,'failed' if issubclass(err[0],test.failureException) else 'error')
        super().addSubTest(test,subtest,err)
class Runner(DiscoverRunner):
    def get_resultclass(self):
        return Record
    def suite_result(self,suite,result,**kwargs):
        notes.extend(msg[-420:] for _,msg in (result.errors+result.failures)[:6])
        return super().suite_result(suite,result,**kwargs)
status=int(bool(Runner(verbosity=0,interactive=False,parallel=1).run_tests(labels)))
for label,members in descriptions.items():
    outcomes={results[node] for node in members}
    results['description:'+label]=outcomes.pop() if len(outcomes)==1 else 'inconsistent'
'''+CHECK[CHECK.index(b"with open('/receipt'"):]
    if project=='pytest':
        script=script.replace(b'pytest.main([',b'pytest.main(["-p","pytester",')
        # The isolated runner bypasses tox.ini. Restore the fixture search path.
        if (root/'testing/example_scripts').is_dir():
            script=script.replace(b'pytest.main([',b'pytest.main(["-o","pytester_example_dir=testing/example_scripts",')
        version=root/'src/_pytest/_version.py'
        if version.parent.exists() and not version.exists():
            version.write_text('version = '+repr(row['version'])+'\n')
    status,results,notes=guest(root,files,script=script,timings=timings,prefix=prefix,compact=compact,
                               project=project if project in profiles else None)
    if details is not None:details.update(results)
    collected=len(results)
    if project=='django':
        descriptions={k[12:]:v for k,v in results.items() if k.startswith('description:')}
        collected-=len(descriptions)
        def label(node,qualified):
            module,cls,method=node.split('::')
            return f"{method} ({module.removeprefix('tests/')[:-3].replace('/','.')}.{cls}{'.'+method if qualified else ''})"
        # unittest reports either the class or the full method ID depending on Python version.
        results={label(k,qualified):v for k,v in results.items()
                 if k.count('::')==2 and not k.startswith('description:')
                 for qualified in (False,True)}
        for key,value in descriptions.items():
            if key not in results:
                results[key]=value
    if row['repo']=='sympy/sympy':
        results={k.split('::')[-1]:v for k,v in results.items()}
    f,p=[json.loads(row[k]) for k in ('FAIL_TO_PASS','PASS_TO_PASS')]
    if project not in ('django','sympy'):
        results=match_parameter_ids(results,set(f+p))
    supplemental=compare_baseline(results,f,p,status)
    missing=[k for k in f+p if k not in results]
    return dict(supplemental=supplemental,nonpassing=[(k,results.get(k)) for k in p if results.get(k)!='passed'][:5],status=status,n=collected,fail=[results.get(k) for k in f],regression=sum(results.get(k)!='passed' for k in p),p=len(p),missing=missing[:2],notes=notes,
        baseline=bool(f) and all(results.get(k)=='failed' for k in f) and all(results.get(k)=='passed' for k in p),
        resolved=bool(f) and all(results.get(k)=='passed' for k in f+p))
if __name__=='__main__':
    db={r['instance_id']:r for r in rows()}
    for id in sys.argv[1:] or DEV+TEST:
        with tempfile.TemporaryDirectory() as d:
            row=db[id]
            try:
                extract(row,Path(d))
                print(json.dumps(dict(id=id,**evaluate(row,Path(d)))),flush=True)
            except Exception as e: print(json.dumps(dict(id=id,error=str(e))),flush=True)
