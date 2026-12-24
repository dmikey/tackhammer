"""Fast retrospective static guard check. Never executes benchmark source."""
from collections import Counter
from pathlib import Path
import re
import sys
import subprocess
import tarfile
import tempfile
import time

from contrast_retry import validate
from symbol_anchor import argument_requirement
from feedback_cycle import api, inputs, candidates


def prepare(run, cache, manifest, case, prediction):
    key = case['id']
    match = re.findall(r'^--- a/([\w./-]+\.py)\n\+\+\+ b/\1$',prediction['patch'],re.M)
    if len(match)!=1 or prediction['patch'].count('--- a/')!=1:
        return None
    name = match[0]
    if '..' in name.split('/') or name.startswith('/'):
        raise ValueError('Unsafe source')
    archive = run/'data'/(key+'.tgz')
    expected = manifest['archives'][key]
    cachefile = cache/expected/(case['prediction']+'.json')
    if cachefile.exists():
        return api.read(cachefile)
    if api.sha(archive)!=expected:
        raise ValueError('Changed archive')
    with tarfile.open(archive) as tar:
        entry = next((f for f in tar if f.isfile() and f.name.partition('/')[2]==name),None)
        if entry is None or entry.size>2000000:
            return None
        source = tar.extractfile(entry).read()
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        path = root/name
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(source)
        api.harness.apply(root,prediction['patch'])
        pair = dict(path=name,before=source.decode(),after=path.read_text())
    api.freeze(cachefile,pair)
    return pair


def replay(run, cache, recheck=None):
    if run==cache or run in cache.parents:
        raise ValueError('Use a separate diagnostic cache')
    start=time.monotonic()
    db,manifest,digest=inputs(run)
    counts=Counter()
    for case in candidates(run,manifest,digest,recheck):
        key=case['id']
        pred=api.load_prediction(run/'predictions'/(key+'.json'),key,digest)
        if not pred['patch']:
            continue
        try:
            pair=prepare(run,cache,manifest,case,pred)
        except (UnicodeError,subprocess.CalledProcessError):
            pair=None
        kind=case['kind']
        if not pair:
            counts['unsupported']+=1
            continue
        try:
            validate(pair['before'],pair['after'],pair['path'])
            check = argument_requirement(pair['before'],db[key]['problem_statement'])
            if check:
                check(pair['after'])
        except (ValueError,SyntaxError,RecursionError) as exc:
            print(key,kind,'rejected',str(exc)[:120],flush=True)
            counts[kind+' rejected']+=1
        else:
            counts[kind+' admitted']+=1
    print('Static guard only',dict(counts),round(time.monotonic()-start,2),'seconds',flush=True)


if __name__=='__main__':
    replay(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve(),Path(sys.argv[3]).resolve() if len(sys.argv)>3 else None)
