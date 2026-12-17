"""Run an issue's own executable example only inside the offline guest."""
import ast
import re
import subprocess


def example(issue):
    text = issue[:16000]
    blocks = re.findall(r'(?ms)^[ \t]*```(?:py|python)?[ \t]*\n(.{1,4096}?)^[ \t]*```', text)
    # Console transcripts often include the observed (broken) output. Only
    # assertions supplied by the author count as behavioral evidence.
    console = [m[1] for m in re.finditer(r'(?m)^[ \t]*(?:>>>|\.\.\.) (.*)$', text)]
    if console and sum(map(len, console)) <= 4096:
        blocks.append('\n'.join(console))
    for block in blocks:
        try:
            tree = ast.parse(block)
        except (SyntaxError, ValueError, RecursionError):
            continue
        if (tree.body and isinstance(tree.body[-1], ast.Assert)
                and any(isinstance(s, (ast.Import, ast.ImportFrom)) for s in tree.body)):
            return block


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
