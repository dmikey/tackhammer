"""Local Qwen3.5 edit specialists. Selection never grants write permission."""
import ast
import ctypes
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
import sys

DOMAINS = ('collections', 'bounds')
MIB = 1024 ** 2
HEADER = ('The previous edit was rejected. Return one corrected Python line or SKIP '
          'if unrelated or already correct.\nRequirement: ')


def available_budget(active, recommended, pressure):
    """Upper bound across both optional prompt snapshots and the LoRA weights."""
    if pressure != 1 or recommended - active < 512 * MIB:
        return 0
    return 64 * MIB if recommended - active >= 1024 * MIB else 4 * MIB


def memory_budget(mx):
    level = ctypes.c_int(0)
    size = ctypes.c_size_t(ctypes.sizeof(level))
    if sys.platform != 'darwin':
        return 0
    status = ctypes.CDLL(None).sysctlbyname(b'kern.memorystatus_vm_pressure_level',
                                          ctypes.byref(level), ctypes.byref(size), None, 0)
    if status:
        return 0
    info = mx.device_info()
    return available_budget(mx.get_active_memory() + mx.get_cache_memory(),
                            info.get('max_recommended_working_set_size', 0), level.value)


def domain(line):
    if re.fullmatch(r'(?:return (?:list|max)\(\w+\)|yield \w+)', line):
        return 'collections'
    if re.fullmatch(r'if (?:len\(\w+\) <=? \w+|\w+\[0\] is None):', line):
        return 'bounds'


def eligible(line, goal):
    kind = domain(line)
    if not kind or not goal or len(goal) > 250 or len(line)>160:
        return None
    if re.search(r"\b(?:not|never|don't|avoid|keep|elsewhere|another|other|leave|unrelated|unchanged|explain|only comments)\b", goal, re.I):
        return None
    # Non-behavioral and cross-target work goes to the general policy, which
    # sees the surrounding source and can inspect additional files.
    if re.search(r"\b(?:document\w*|readme|docstrings?|comments?|log(?:s|ging)?|"
                 r"rename|refactor|different|separate|preserve|maintain)\b", goal, re.I):
        return None
    # A matching statement alone is insufficient. Require evidence for the
    # operation family before spending a model switch or proposing an edit.
    if line.startswith('if len('):
        terms = r'bound\w*|limit\w*|equal\w*|strict\w*|inclus\w*|exclus\w*|threshold\w*|off.by.one|at most|less than|fewer than'
    elif line.startswith('if '):
        terms = r'empt\w*|zero length|no (?:items|elements|values)|indexerror'
    elif line.startswith('return max('):
        terms = r'totals?|sum\w*|combined|add(?:ing)? up|accumulat\w*'
    elif line.startswith('yield '):
        terms = r'cop(?:y|ies)|snapshots?|independent|aliasing|mutab\w*'
    else:
        terms = r'sort\w*|order\w*|ascending|revers\w*|sets?|unique|duplicates?|deduplicat\w*'
    return kind if re.search(r'\b(?:'+terms+r')\b', goal, re.I) else None


def valid(line, candidate):
    """Check AST deltas, never synthesize replacement text."""
    if not candidate or candidate.endswith(':')!=line.endswith(':') or candidate == line or '\n' in candidate or '#' in candidate:
        return False
    def parse(value):
        return ast.parse(value + (' pass' if value.endswith(':') else ''))
    try:
        before, after = parse(line), parse(candidate)
    except (SyntaxError, ValueError, RecursionError):
        return False
    if len(after.body)!=1 or len(before.body)!=1:
        return False
    a,b=before.body[0],after.body[0]
    if type(a) != type(b):
        return False
    if isinstance(a,ast.If) and isinstance(a.test,ast.Compare) and isinstance(b.test,ast.Compare):
        if len(a.test.ops)==len(b.test.ops)==1 and {type(a.test.ops[0]),type(b.test.ops[0])}=={ast.Lt,ast.LtE}:
            b.test.ops=a.test.ops
            return ast.dump(before)==ast.dump(after)
    if isinstance(a,ast.Return) and isinstance(a.value,ast.Call) and isinstance(b.value,ast.Call):
        old,new=a.value,b.value
        if not isinstance(old.func,ast.Name) or not isinstance(new.func,ast.Name):
            return False
        if old.func.id=='list' and new.func.id=='list' and len(new.args)==1 and isinstance(new.args[0],ast.Call):
            inner=new.args[0]
            if not isinstance(inner.func,ast.Name) or inner.func.id!='reversed' or inner.keywords:
                return False
            new.args=inner.args
        elif (old.func.id,new.func.id) in {('list','sorted'),('list','set'),('max','sum')}:
            new.func.id=old.func.id
        else:
            return False
        return ast.dump(before)==ast.dump(after)
    from swe_agent import checked_statement
    return checked_statement(line,candidate,'copy' if line.startswith('yield ') else 'empty')


@lru_cache(maxsize=1)
def ranker():
    return json.loads((Path(__file__).parent/'swe'/'router.json').read_text())


def localized(root, selected, goal, line_number):
    """Apply the saved Impulse block ranker only to the already selected file."""
    path = root/selected
    if path.is_symlink() or path.resolve()!=path or not path.is_file():
        return False
    try:
        from swe import locate
        blocks = locate.candidates(root, goal, [path])
        return any(a<=line_number<=b and locate.score(ranker(), features)>=.5
                   for (_,a,b),features in blocks.items())
    except (ValueError, OSError, KeyError, ImportError):
        return False


def adapter_path(home, name):
    if name not in DOMAINS and name not in ('judgment','intent','matched'):
        raise ValueError('Unknown Qwen3.5 specialist')
    folder=home/'workbench'/('lora-q35-'+name)/'adapter'
    cfg=json.loads((folder/'adapter_config.json').read_text())
    base=json.loads((home/'coding-model.json').read_text())['0.8B']
    weights=folder/'adapters.safetensors'
    if (cfg['base_sha256'] != base['sha256']['model.safetensors']
            or cfg['domain'] != name or weights.is_symlink() or weights.stat().st_size > 4*MIB
            or hashlib.sha256(weights.read_bytes()).hexdigest()!=cfg['weights_sha256']):
        raise ValueError('Incompatible Qwen3.5 specialist')
    return folder, (cfg['weights_sha256'], cfg['lora_parameters']['scale'])


def stream_for(bank, tok, name, budget):
    from inference.metal_next_prefix import ReuseStream
    if budget < 64*MIB:
        bank.instructions.clear()
        return None
    if name not in bank.instructions:
        marker = tok.apply_chat_template([dict(role='user',content=HEADER)],
            tokenize=True,add_generation_prompt=True,enable_thinking=False)
        other = tok.apply_chat_template([dict(role='user',content=HEADER+'Example')],
            tokenize=True,add_generation_prompt=True,enable_thinking=False)
        # Only the shared, static instruction is eligible. Exclude the final
        # token as it can merge with the next user token in some tokenizers.
        common = next((i for i,(a,b) in enumerate(zip(marker,other)) if a!=b),0)
        if common<8:
            return None
        stream = ReuseStream(28*MIB)
        stream.public_tokens = tuple(marker[:common-1])
        bank.instructions[name]=stream
    return bank.instructions[name]


def infer(name, line, goal, metrics):
    import engine
    from run import generate, mx
    from telemetry import decode_monitor
    budget = memory_budget(mx)
    if not budget:
        if getattr(engine.active_bank,'instructions',None):
            engine.active_bank.instructions.clear()
        return None
    stack=None
    if budget>=64*MIB:
        try:
            from outcome_router import selection
            stack=selection(engine.HOME,name,goal,line)
        except (ImportError,OSError,ValueError,TypeError,KeyError):
            stack=None
    if stack:
        model,tok=engine.resident(True,coding=True)
        engine.prompt_prefix.prefix.clear()
        stream=None
    else:
        model,tok=engine.resident(True,coding=True,adapter='q35-'+name)
        stream=stream_for(engine.active_bank,tok,name,budget)
    label='Qwen3.5 0.8B · '+(stack[0] if stack else name)+' LoRA'
    try:
        if stack:
            engine.active_bank.compose(stack[1])
        row=generate(model,tok,HEADER+goal+'\nSource: '+line,'stream',32,
                     prefix_stream=stream, prefix_revision=('q35',name),
                     emit=decode_monitor(label,mx),stop_line=True)
    finally:
        if stack:
            engine.active_bank.select()
            engine.prompt_prefix.prefix.clear()
    metrics.append(dict(model=label,adapter='q35-'+(stack[0] if stack else name),generated=len(row['ids']),**{
        key:row[key] for key in ('prompt','ttft_ms','tps','seconds','peak','prefix_reused')}))
    answer=engine.decoded(tok.decode(row['ids'])).strip()
    if len(row['ids'])<32 and valid(line,answer):
        return answer


def alternate_region(path, source, task, visible):
    """Find one unseen location using the saved ranker and the current snapshot."""
    if not task.strip() or not path.endswith('.py') or len(source) > 1_500_000:
        return None
    from swe import locate
    from repair_context import evidence_line
    issue = task[:4096]
    lines = source.splitlines()
    blocks = locate.source_candidates(issue, [(Path(path), lines)])
    choices = []
    tree = ranker()
    for (_, start, end), features in blocks.items():
        if not visible.isdisjoint(range(start, end + 1)):
            continue
        confidence = locate.score(tree, features)
        if confidence < .5 or features['votes'] < 2:
            continue
        anchor = evidence_line(lines, issue, start, end)
        if not (anchor or features['symbol'] or features['named']):
            continue
        choices.append((confidence, features['symbol'], features['overlap'],
                        -max(start, (anchor or start) - 3)))
    return -max(choices)[-1] if choices else None
