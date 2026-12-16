"""Opt-in development policies. No permission decision is inferred from a score."""
import ast
import re
from dataclasses import dataclass

MIB = 1024**2


@dataclass(frozen=True)
class Plan:
    model: str
    retain: int
    delegate: bool
    lines: int


def plan(large, available, pressure, repeated):
    # Conservative headroom includes working buffers, not just packed weights.
    if pressure not in (1,2) or available < 1100*MIB:
        return Plan('defer',0,False,0)
    use_large = large and pressure==1 and available >= 3584*MIB
    spare = available - (3200 if use_large else 1000)*MIB
    retain = min(64*MIB,spare//8) if repeated and pressure==1 else 0
    return Plan('4B' if use_large else '0.8B',retain,pressure==1 and spare>=512*MIB,
                22 if pressure==1 else 9)


def context(lines, anchor, budget, goal, spans):
    """Reserve the target, then add evidence from the saved Impulse file ranker."""
    if not 1<=anchor<=len(lines) or budget<1:
        raise ValueError('Target must be in view')
    words = set(re.findall(r'\w{3,}',goal.lower()))
    def priority(n):
        overlap = len(words.intersection(re.findall(r'\w{3,}',lines[n-1].lower())))
        region = max((v for lo,hi,v in spans if lo<=n<=hi),default=0)
        return (abs(n-anchor)<=2, region + min(overlap,4)/4, -abs(n-anchor))
    selected = sorted(range(1,len(lines)+1),key=priority,reverse=True)[:budget]
    return '\n'.join(f'{i}|{lines[i-1][:240]}' for i in sorted(selected))


def retry(attempts, elapsed, reason, remaining):
    if elapsed>=28 or attempts>=3 or remaining<1 or reason in ('passed','infrastructure','pressure'):
        return False
    return attempts<2 or reason=='failed test'


def candidate_score(source, number, code, goal):
    """Rank by static evidence. This is a heuristic, never a test result."""
    if not code or len(code)>240 or '\n' in code or '\r' in code or ';' in code:
        return None
    lines = source.splitlines(keepends=True)
    if not 1<=number<=len(lines):
        return None
    old = lines[number-1]
    indent = old[:len(old)-len(old.lstrip())]
    lines[number-1]=indent+code.strip()+('\n' if old.endswith('\n') else '')
    candidate=''.join(lines)
    try:
        before,after=ast.parse(source),ast.parse(candidate)
        compile(after,'<candidate>','exec')
    except (SyntaxError,ValueError,RecursionError):
        return None
    if ast.dump(before)==ast.dump(after):
        return None
    def scope(tree):
        return [(type(node),node.name,ast.dump(node.args)) for node in ast.walk(tree)
                if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef))]
    if scope(before)!=scope(after):
        return None
    def names(tree):
        return {x.id for x in ast.walk(tree) if isinstance(x,ast.Name)}
    introduced = names(after)-names(before)
    new_unknown = introduced-{'sum','sorted','list','set','min','max','len','reversed','any','all'}
    score = len(introduced & set(re.findall(r'\w+',goal.lower()))) - 3*len(new_unknown)
    return score,candidate


def rank(source,number,goal,proposals):
    choices={}
    for origin,code in proposals:
        item=candidate_score(source,number,code,goal)
        if item:
            score,candidate=item
            choices.setdefault(candidate,(score,origin))
    return [(name,text,score) for text,(score,name) in
            sorted(choices.items(),key=lambda row:-row[1][0])]
