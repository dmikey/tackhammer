"""Offline native smoke test. Inspect transcripts separately for semantic quality."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

def audit(data, messages, checks=None):
    """Check transport and unsolicited questions independently of model routing."""
    failures = []
    events = re.findall(r'^memory (Waiting for memory|Memory available)',data,re.M)
    if events != ['Waiting for memory','Memory available']*(len(events)//2):
        failures.append('unmatched memory transitions')
    if 'Unexpected question' in data:
        failures.append('unexpected question dialog')
    chunks = re.split(r'^turn (\d+) ',data,flags=re.M)
    if list(map(int,chunks[1::2])) != list(range(1,len(messages)+1)):
        failures.append('missing or duplicate turns')
    previous = []
    for num,chunk in zip(chunks[1::2],chunks[2::2]):
        match = re.match(r'[^\n]*? (unconfirmed|conversation|verified|observed|waiting|failed|blocked|cancelled|interrupted) (.*)',chunk,re.S)
        if not match or int(num) not in range(1,len(messages)+1):
            failures.append(f'{num} invalid receipt')
            continue
        state,body = match.groups()
        body = body.split('\nmemory ',1)[0].strip()
        if state in ("failed","blocked","cancelled","interrupted","waiting") or body in ('','-'):
            failures.append(f'{num} no reply')
        elif re.search(r'\bask me\b',messages[int(num)-1],re.I):
            if '?' not in body:
                failures.append(f'{num} missing requested question')
        elif '?' in body or re.search(r'(?i)^(?:please |kindly )?(?:clarify|specify|provide|tell me)\b',body):
            failures.append(f'{num} review possible deflection')
        # Independent of runtime checks. Flag likely problems for transcript review.
        if re.search(r'(?im)^\*?Partial draft\.',body) or (match and ' · draft' in chunk[:match.start(1)]):
            failures.append(f'{num} partial draft')
        if checks:
            spec = checks[int(num)-1]
            if 'lines' in spec and sum(bool(line.strip()) for line in body.splitlines()) != spec['lines']:
                failures.append(f'{num} unexpected line count')
            if len(body.split()) < spec.get('min_words',0):
                failures.append(f'{num} below minimum length')
            if 'max_words' in spec and len(body.split()) > spec['max_words']:
                failures.append(f'{num} over maximum length')
        prompt = messages[int(num)-1]
        words = re.findall(r"\w+", body.casefold())
        if previous and not re.search(r'(?i)\b(?:repeat|verbatim|again exactly|new topic)\b', prompt):
            if previous == words and len(words)>1:
                failures.append(f'{num} repeated response')
            if re.search(r'(?i)\b(?:shorten it|make (?:it|that) shorter)\b',prompt) and len(words)>=len(previous):
                failures.append(f'{num} length did not decrease')
        for word in re.findall(r"""(?i)\b(?:without|avoid|omit|exclude) (?:the )?word ["'“‘]?(\w+)""", prompt):
            if {word.casefold(),word.casefold()+'s',word.casefold()+'es'}.intersection(words):
                failures.append(f'{num} excluded word used')
        previous = words
    return failures


def run(binary, base, index, messages, cap, *, heavy=False, attachment=None, checks=None):
    ceiling = base / f'{index}.limit'
    ceiling.write_text(str(cap))
    log = base / f'{index}.log'
    env = dict(os.environ, TACKHAMMER_MEMORY_CEILING_FILE=str(ceiling),
               TACKHAMMER_TEST_PROJECT_GOAL=json.dumps(messages))
    env.pop('TACKHAMMER_VERIFY_ATTACHMENT',None)
    if attachment is not None:
        env['TACKHAMMER_VERIFY_ATTACHMENT']=str(attachment.resolve(strict=True))
    if heavy:
        env['TACKHAMMER_VERIFY_MODE']='heavy'
    args = [str(binary), '--verify-project-chat', '--verify-turns',
            '-ApplePersistenceIgnoreState', 'YES', '-memoryEnabled', 'NO',
            '-idleSuggestions', 'NO', '-projectRecall', 'NO',
            '-workOffline', 'YES', '-approvals', 'Auto',
            '-preferredEngine', 'Automatic', '-workspace', '']
    with log.open('w') as out, log.with_suffix('.err').open('w') as err:
        process = subprocess.Popen(args, stdout=out, stderr=err, env=env)
        deadline = time.monotonic()+300
        try:
            while process.poll() is None and time.monotonic()<deadline:
                if 'memory Waiting' in log.read_text() and ceiling.read_text()!='8192':
                    time.sleep(1.2)
                    temp = ceiling.with_suffix('.tmp')
                    temp.write_text('8192')
                    temp.replace(ceiling)
                time.sleep(.25)
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=10)
    data = log.read_text()
    failures = audit(data,messages,checks)
    if heavy:
        models = re.findall(r'^turn [0-9]+ Qwen[^ ]* ([0-9.]+B)',data,re.M)
        if not models or any(size!='4B' for size in models):
            failures.append('Heavy did not demonstrate exclusive 4B inference')
    if failures:
        print(index, failures, flush=True)
    return process.returncode==0 and not failures

if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('app',type=Path)
    parser.add_argument('--cases',type=Path,default=Path(__file__).with_name('conversations.json'))
    parser.add_argument('--caps',type=int,nargs='+',default=[1536,3200,8192])
    parser.add_argument('--fixtures',type=Path,help='Directory containing generated media fixtures')
    parser.add_argument('--heavy', action='store_true',help='Require 4B for Qwen replies')
    args = parser.parse_args()
    folder = Path(tempfile.mkdtemp(prefix='native-replies-'))
    print('Transcripts',folder,flush=True)
    failed = []
    for i,turns in enumerate(json.loads(args.cases.read_text())):
        attachment=None
        checks=None
        if isinstance(turns,dict):
            if turns.get('attachment'):
                if not args.fixtures:parser.error('Provide --fixtures for media cases.')
                filename=turns['attachment']
                if Path(filename).name!=filename:parser.error('Supply a fixture filename only.')
                attachment=args.fixtures/filename
                if attachment.is_symlink():parser.error('Use a regular file for the fixture.')
            checks=turns.get('checks')
            turns=turns['turns']
            if checks is not None and len(checks)!=len(turns):
                parser.error('Supply one check per turn.')
        cap = args.caps[i%len(args.caps)]
        ok = run(args.app.resolve()/'Contents/MacOS/Tackhammer',folder,i,turns,cap,heavy=args.heavy,attachment=attachment,checks=checks)
        print(i,cap,'complete' if ok else 'failed',flush=True)
        if not ok:
            failed.append(i)
    raise SystemExit(bool(failed))
