"""Tackhammer-owned APK cache. Dependency resolution and compilation run only in the guest."""
from pathlib import Path
import concurrent.futures
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile

from guest_check import GUEST, DIGESTS, archive, network_files, NETWORK_BOOT

PACKAGES = {'rust':'cargo', 'python':'python3 py3-pytest', 'javascript':'nodejs', 'ruby':'ruby', 'go':'go', 'elixir':'elixir'}
CACHE = Path.home()/'Library/Application Support/Tackhammer/Tools'
PRELUDE = b"""#!/bin/sh
export PATH=/usr/bin:/bin:/usr/sbin:/sbin HOME=/tmp
mount -t proc proc /proc
mount -t devtmpfs devtmpfs /dev
mkdir -p /repo/aarch64
mv /APKINDEX.tar.gz /repo/aarch64/
echo /repo >/etc/apk/repositories
if [ -f /community.tar.gz ]; then
    mkdir -p /community/aarch64
    mv /community.tar.gz /community/aarch64/APKINDEX.tar.gz
    echo /community >>/etc/apk/repositories
fi
"""
RESOLVE = PRELUDE + b"""
apk --no-network --no-progress add --simulate cargo && echo RESOLVED
echo IMPULSE_GUEST_OK
poweroff -f
"""
INDEX = 'APKINDEX.tar.gz'
APK = re.compile(r'[a-zA-Z0-9_+.-]+-[0-9][a-zA-Z0-9._+-]*\.apk')


def machine(boot, extra, build=False, *, network=False):
    for name, digest in DIGESTS.items():
        if hashlib.sha256((GUEST/name).read_bytes()).hexdigest() != digest:
            raise ValueError('Unexpected VM image digest for '+name)
    with tempfile.TemporaryDirectory() as tmp:
        image, log = Path(tmp)/'init.gz', Path(tmp)/'serial.log'
        if network:
            if not build or not boot.startswith(PRELUDE):
                raise ValueError('Only build tasks may request internet access.')
            boot = PRELUDE + NETWORK_BOOT + boot[len(PRELUDE):]
            extra = {**extra, **network_files()}
        archive(b'', False, image, boot=boot, extra=extra, compression=0 if build else 1)
        runner = os.environ['TACKHAMMER_GUEST']
        result = subprocess.run([runner,GUEST/'Image',image,log]+(['--build'] if build else [])+(['--network'] if network else []),
                                capture_output=True,timeout=195 if build else 40)
        text = log.read_text(errors='replace').replace('\r','') if log.exists() else ''
        if result.returncode:
            if network and 'TACK_NETWORK_FAILED' in text:
                raise RuntimeError('VM network setup failed. Check your connection or choose Offline.')
            raise RuntimeError('VM failed. '+(text or result.stderr.decode(errors='replace'))[-1200:])
        return text


def release():
    import tarfile
    with tarfile.open(GUEST/'rootfs.tar.gz') as tar:
        version = tar.extractfile('./etc/alpine-release').read().decode()
    return 'v'+re.match(r'\d+\.\d+',version)[0]


def manifest(language):
    if language not in PACKAGES: raise ValueError('Unsupported VM toolchain')
    return CACHE/release()/(language+'.json')


def fetch(folder,name,local=None,repo="main"):
    target = folder/(local or name)
    url = f'https://cdn.alpinelinux.org/alpine/{folder.name}/{repo}/aarch64/{name}'
    with tempfile.NamedTemporaryFile(dir=folder,delete=False) as file:
        partial = Path(file.name)
    try:
        subprocess.run(['/usr/bin/curl','-q','-fsS','--proto','=https','--retry','2','--max-time','180',
                        '--max-filesize','150000000',url,'-o',partial],check=True)
        digest = hashlib.sha256(partial.read_bytes()).hexdigest()
        partial.replace(target)
        return digest
    finally:
        partial.unlink(missing_ok=True)


def setup(language, progress):
    folder = manifest(language).parent
    folder.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(folder).free < 1500000000:
        raise ValueError('Free at least 1.5 GB for setup and build scratch space.')
    progress('Resolving '+language+' packages in the Apple VM')
    index = language+'-index.tar.gz'
    digests = {INDEX:fetch(folder,INDEX,index)}
    indexes = {INDEX:(folder/index).read_bytes()}
    main = set()
    if language in ('go','elixir'):
        import tarfile
        second = language+'-community.tar.gz'
        digests['community.tar.gz'] = fetch(folder,INDEX,second,'community')
        indexes['community.tar.gz'] = (folder/second).read_bytes()
        with tarfile.open(folder/index) as tar:
            records = tar.extractfile('APKINDEX').read().decode()
            main = {f'{n}-{v}.apk' for n,v in re.findall(r'(?m)^P:(\S+)\nV:(\S+)',records)}
    plan = machine(RESOLVE.replace(b'cargo',PACKAGES[language].encode()),indexes)
    names = [f'{n}-{v}.apk' for n,v in re.findall(r'Installing (\S+) \(([^)]+)\)',plan)]
    if 'RESOLVED' not in plan or not 2 <= len(names) <= 80 or not all(APK.fullmatch(n) for n in names):
        raise RuntimeError('VM package resolution failed. '+plan[-500:])
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        for i,(name,digest) in enumerate(zip(names,pool.map(lambda n:fetch(folder,n,repo='community' if main and n not in main else 'main'),names)),1):
            digests[name] = digest
            progress(f'Cached {i}/{len(names)} · {name}')
    temp = folder/(language+'.next')
    temp.write_text(json.dumps(digests))
    temp.replace(manifest(language))

def checked(tests, launch):
    return '('+tests+') >/tmp/tests 2>&1 || { cat /tmp/tests; exit 1; }; '+launch


COMMANDS = {
    'go': {'console':checked('go test ./...', 'go run .'), 'build':'go build ./...', 'test':'go test ./...', 'check':'go vet ./...', 'run':'go run .'},
    'elixir': {'console':checked('mix test && mix compile', 'mix run main.exs'), 'build':'mix compile', 'test':'mix test', 'check':'mix compile --warnings-as-errors', 'run':'mix run main.exs'},
    'rust': {'console':checked('cargo test --offline', 'cargo run --offline --quiet'), 'run':'cargo run --offline --quiet', 'build':'cargo build --offline -j 1','test':'cargo test --offline -j 1','check':'cargo check --offline -j 1'},
    'python': {'console':checked('python3 -m pytest -q','python3 main.py'),'run':'python3 main.py','reproduce':'python3 .tackhammer_repro.py','build':'python3 -m compileall -q .','test':'python3 -m pytest -q','check':'python3 -m compileall -q .'},
    'javascript': {'console':checked('node --test index.test.js','node index.js'),'run':'node .','smoke':'timeout -k 1 6 node . </dev/null','starter':'node --check vendor.js && node --check app.js','test':'node --test','check':"find . -name '*.js' -exec sh -c 'for f do node --check \"$f\" || exit 1; done' sh {} +"},
    'ruby': {'console':'ruby main.rb','test':"""ruby -Ilib -e 'Dir["{test,spec}/**/*_test.rb"].sort.each { |f| require_relative f }'"""},
}


def command(language, action, release_mode=False, *, network=False):
    if action in ('build+test','check+test'):
        return ' && '.join(command(language,step,release_mode,network=network) for step in action.split('+'))
    cmd = COMMANDS[language][action]
    if language == 'rust' and network:
        cmd = cmd.replace(' --offline', '')
    if language == 'rust' and release_mode:
        cmd += ' --release'
    if language=='go':
        cmd = 'export GOMAXPROCS=2 GOTOOLCHAIN=local; '+cmd
    return cmd


def payload(language, snapshot):
    info = manifest(language)
    hashes = json.loads(info.read_text())
    extra = {'project.tar':snapshot}
    for name, expected in hashes.items():
        if name not in (INDEX,"community.tar.gz") and not APK.fullmatch(name):
            raise ValueError('Invalid package cache entry.')
        filename = language+'-index.tar.gz' if name == INDEX else language+'-community.tar.gz' if name=='community.tar.gz' else name
        path = info.parent/filename
        if not path.exists() and name == INDEX:
            path = info.parent/name
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError('Damaged VM tool cache. Reinstall '+language+'.')
        extra[name] = data
    # Only fixed command strings are inserted. Project text never enters this script.
    boot = PRELUDE + b"""
mv /*.apk /repo/aarch64/
if [ -d /community ]; then
    for pkg in /repo/aarch64/*.apk; do ln -s "$pkg" /community/aarch64/; done
fi
mkdir /project
if apk --no-network --no-progress add PACKAGES > /setup 2>&1; then
    rm -rf /repo
    cd /project
    tar xf /project.tar || exit 1
    rm /project.tar
    export CARGO_NET_OFFLINE=true CARGO_HOME=/tmp/cargo CARGO_INCREMENTAL=0 CARGO_PROFILE_DEV_DEBUG=0
    chown -R nobody /project
    chmod 755 /task
"""
    return boot.replace(b"PACKAGES",PACKAGES[language].encode()),extra


def run(language, action, snapshot, progress, release_mode=False, *, network=False):
    cmd = command(language, action, release_mode, network=network)
    boot,extra = payload(language,snapshot)
    boot += b"""    timeout -k 3 110 su -s /bin/sh nobody -c 'export HOME=/tmp; sh /task' >/output 2>&1
    result=$?
    echo TACK_RESULT
    tail -c 6000 /output | sed 's/IMPULSE_GUEST_/GUEST_/g'
    echo
    echo TACK_EXIT=$result
else
    tail -c 1800 /setup
fi
echo IMPULSE_GUEST_OK
poweroff -f
"""
    extra['task'] = (cmd+'\n').encode()
    if network:
        boot = boot.replace(b'CARGO_NET_OFFLINE=true',b'CARGO_NET_OFFLINE=false')
    progress('Running '+cmd+(' · online Apple VM' if network else ' · offline Apple VM'))
    text = machine(boot,extra,True,network=network)
    match = re.search(r'TACK_RESULT\n(.*)\nTACK_EXIT=(\d+)\nIMPULSE_GUEST_OK',text,re.S)
    if not match:
        raise RuntimeError('VM tool setup failed. '+text[-1500:])
    progress('Command exited · '+match[2])
    return int(match[2]), match[1].strip()
