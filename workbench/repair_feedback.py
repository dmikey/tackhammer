"""Offline repair evidence. No model loads, filesystem writes or cross-task state."""
from hashlib import blake2b
from pathlib import Path
import re

_ANSI = re.compile(r'\x1b\[[0-9;?]*[ -/]*[@-~]')
_ERROR = re.compile(r'^(?:E\s+|error\b|panic:|FAIL\b|AssertionError\b|\w+(?:Error|Exception):|assert\s)', re.I)
_DETAIL = re.compile(r'^(?:>\s*assert|expected\b|actual\b|received\b|left:|right:|FAILED\s|File "|\S+:\d+:)', re.I)


def diagnostic(log):
    """Give the next turn bounded error evidence even with a long test footer."""
    text = _ANSI.sub('', log[-6000:]).strip()
    if len(text) <= 480:
        return text
    lines = list(dict.fromkeys(s.strip() for s in text.splitlines() if s.strip()))
    errors = [i for i,s in enumerate(lines) if _ERROR.search(s)]
    details = [i for i,s in enumerate(lines) if _DETAIL.search(s)]
    if not errors and not details:
        return text[-480:]
    chosen = {}
    left = 480
    for i in errors[:1] + details[:2] + errors[-1:] + details[-1:] + [len(lines)-1]:
        if i in chosen or left < 24:
            continue
        chosen[i] = lines[i][:min(160,left)]
        left -= len(chosen[i])+1
    return '\n'.join(chosen[i] for i in sorted(chosen))


def proposal_id(edits):
    """Hash only changed bytes. The remaining project is frozen by offline_test."""
    h = blake2b(digest_size=16)
    for name in sorted(edits):
        for value in (name.encode(), edits[name]):
            h.update(len(value).to_bytes(8,'big'))
            h.update(value)
    return h.digest()


def ranked_line(root, selected, instruction, lines):
    """Use the bundled Impulse block tree only to break weak lexical localization."""
    if not selected.endswith('.py') or len(lines) <= 36 or not instruction.strip():
        return None
    path = Path(root)/selected
    try:
        from hybrid_specialists import ranker
        from swe import locate
        if path.is_symlink() or path.resolve()!=path or not path.is_relative_to(root):
            return None
        goal = instruction.strip()[:1200]
        if hasattr(locate,'source_candidates'):
            blocks = locate.source_candidates(goal,[(Path(selected),lines)])
        else:
            blocks = locate.candidates(root,goal,[path])
        words = locate.terms(goal)
        tree = ranker()
        choices = []
        for (_,start,end),features in blocks.items():
            if not (features['named'] or features['symbol']) or features['votes'] < 2:
                continue
            if not 1 <= start <= end <= len(lines) or not features['definition']:
                continue
            definition = re.match(r'\s*(?:class|def)\s+(\w+)', lines[start-1])
            if not definition or definition[1].lower() not in words:
                continue
            confidence = locate.score(tree,features)
            if confidence >= .5:
                choices.append(((confidence,features['named'],features['symbol'],features['overlap']),start,end))
        choices.sort(reverse=True)
        if not choices or len(choices)>1 and choices[0][0]==choices[1][0]:
            return None
        _,start,end = choices[0]
        return start
    except (OSError,ValueError,ImportError,KeyError,TypeError):
        return None
