"""Run an issue's own executable example only inside the offline guest."""
import ast
import re
import subprocess


from repair_reproduction import extract as example


def observe(root,code):
    from harness import CHECK,guest,runtime_profile
    from repair_reproduction import script,receipt
    runner=CHECK.split(b'os.chdir')[0]+b"""
import contextlib,io
os.chdir('/repo')
capture=io.StringIO()
with contextlib.redirect_stdout(capture):
    exec(json.load(open('/targets')))
with open('/receipt','w') as out:
    print(base64.b64encode(zlib.compress(json.dumps(capture.getvalue()[-5000:]).encode())).decode(),file=out)
"""
    try:
        output=guest(root,script(code),script=runner,project=runtime_profile(root))
        return receipt(output)
    except (OSError,RuntimeError,ValueError,subprocess.TimeoutExpired):
        return {'status':'unavailable'}


class Reproduction:
    def __init__(self,root,issue,run=observe):
        from repair_reproduction import reproduced
        self.root=root
        self.code=example(issue)
        self.run=run
        self.baseline=run(root,self.code) if self.code else {'status':'absent'}
        self.active=reproduced(self.baseline,issue)
        self.events=[self.baseline['status']] if self.code else []
        self.rejected={}

    def wrap(self,path,submit):
        if not self.active:return submit
        file=self.root/path
        original=file.read_bytes()
        def check(candidate):
            if candidate in self.rejected:raise ValueError(self.rejected[candidate])
            if len(self.events)>=4:raise ValueError('Issue example still fails. Reproduction budget exhausted.')
            output=submit(candidate)
            if file.read_bytes()!=original:raise RuntimeError('Source changed during verification')
            try:
                file.write_text(candidate)
                result=self.run(self.root,self.code)
            finally:
                file.write_bytes(original)
            self.events.append(result['status'])
            if result['status']!='passed':
                failure='Issue example still fails ('+result['status']+'). '+str(result.get('message',''))[:240]
                self.rejected[candidate]=failure
                raise ValueError(failure)
            return output
        return check


def probe(root, code):
    from harness import CHECK, guest
    script = CHECK.split(b'os.chdir')[0] + b"""
os.chdir('/repo')
try:
    exec(compile(json.load(open('/targets')), '<example>', 'exec'), {'__name__':'__main__'})
    result = 'passed'
except AssertionError:
    result = 'assertion failed'
except BaseException as exc:
    result = type(exc).__name__
with open('/receipt','w') as out:
    print(base64.b64encode(zlib.compress(json.dumps(result).encode())).decode(),file=out)
"""
    try:
        result = guest(root, code, script=script)
        if result in ('passed', 'assertion failed'):
            return result
        if isinstance(result, str) and re.fullmatch('[A-Za-z]{1,48}Error', result):
            return result
    except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired):
        pass
    return 'unavailable'


def checked_patch(root, path, issue, patch, events, run=probe):
    code = example(issue)
    file = root/path
    if not code or file.resolve()!=file or not file.is_file():
        return patch
    original = file.read_bytes()
    def check(candidate):
        diff = patch(candidate)
        if not events:
            events.append(run(root, code))
        if events[0] != 'assertion failed':
            return diff
        if len(events) >= 4:
            raise ValueError('Example retry limit reached.')
        try:
            file.write_text(candidate)
            result = run(root, code)
        finally:
            file.write_bytes(original)
        events.append(result)
        if result != 'passed':
            raise ValueError('Issue example still fails ('+result+'). Try a different correction.')
        return diff
    return check


def check_joint(root,issue,changes,run=probe):
    """Check the complete transaction in the same offline guest as a single repair."""
    from contextlib import ExitStack
    code=example(issue)
    if not code:return []
    events=[run(root,code)]
    if events[0]!='assertion failed':return events
    with ExitStack() as restore:
        for name,text in changes.items():
            file=root/name
            if not file.is_relative_to(root) or file.resolve()!=file or not file.is_file():
                raise ValueError('Invalid joint target')
            restore.callback(file.write_bytes,file.read_bytes())
            file.write_text(text)
        events.append(run(root,code))
    return events
