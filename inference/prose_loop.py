"""Optional streaming stop for chat prose. Never edit generated token buffers."""
import re

_LITERAL = re.compile(
    r'\b(?:repeat(?:ed(?:ly)?|ing)?|repetition|reproduce|verbatim|chant|lyrics|'
    r'litany|mantra|echo|duplicate|poem|pattern|sequence|\d+ times)\b', re.I)


def cycle(tokens):
    """Return start of a periodic suffix, checking at most 768 generated IDs."""
    n = len(tokens)
    if n < 24:
        return None
    for width in range(1, min(n // 4, 192) + 1):
        if tokens[-1] != tokens[-1-width]:
            continue
        span = max(24, 4 * width)
        if tokens[-span:-width] == tokens[width-span:]:
            # A stream callback can arrive mid-cycle. Remove earlier matching
            # tokens too, so the retained prefix cannot contain a partial loop.
            start = n - span
            while start and tokens[start-1] == tokens[start-1+width]:
                start -= 1
            return start
    return None


def prose_prefix(text, before):
    if text.lstrip().startswith(('{', '[', '<', 'ASK_USER')):
        return None
    if len(re.findall(r'(?m)^ {0,3}(?:`{3,}|~{3,})', text)) % 2:
        return None
    line = text.split('\n')[-1]
    if (line.startswith(('    ', '\t', '>')) or line.count('`') % 2
            or '|' in line or not any(c.isalpha() for c in text[len(before):])):
        return None
    # Discard the unfinished sentence or list item, including partial cycles.
    # Backtracking a repeated suffix can also match the period and space
    # at the end of the preceding, distinct sentence.
    if before and re.match(r'[.!?]\s', text[len(before):]):
        before = text[:len(before)+1]
    ends = re.finditer(r'\n|[.!?](?=\s|$)', before)
    return before[:max((m.end() for m in ends), default=0)].strip()


class ProseMonitor:
    def __init__(self, prompt, decode, report):
        self.decode, self.report = decode, report
        self.enabled = not _LITERAL.search(prompt)
        self.prefix = None
        self.next_check = 24

    def __call__(self, tokens):
        if self.enabled and len(tokens) >= self.next_check:
            self.next_check = len(tokens) + 3
            start = cycle(tokens)
            if start is not None:
                self.prefix = prose_prefix(self.decode(tokens), self.decode(tokens[:start]))
                if self.prefix is not None:
                    return False
                self.next_check += 12
        self.report(tokens)
