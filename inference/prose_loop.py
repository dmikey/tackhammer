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


def short_list_limit(prompt):
    """Only guard compact flat list transformations. Leave explicit expansions alone."""
    if len(prompt)>600 or _LITERAL.search(prompt) or re.search(
            r'(?i)\b(?:expand|pad|fill|generate|range|combinations|permutations|product|pairs|matrix|copies)\b',prompt):
        return None
    if not re.search(r'(?i)\b(?:only|just|nothing (?:else|more)|no (?:surrounding|extra) text|exactly one|alone|without (?:commentary|explanation))\b',prompt):
        return None
    items=re.findall(r'\[[^\[\]\n]{1,240}\]',prompt)
    if not items:
        # An exact formatted field or a follow-up may have no bracketed source.
        if (re.search(r'(?i)\b(?:list|array|fields?|delimited|separated)\b',prompt)
                and not re.search(r'\b\d{2,}\b',prompt)):
            return 64
        return None
    if len(items)!=1 or not re.search(r'(?i)\b(?:list|array)\b',prompt):
        return None
    rest=prompt.replace(items[0],'')
    if '[' in rest or ']' in rest or re.search(r'\b\d{2,}\b',rest):
        return None
    return max(48,6*(items[0].count(',')+1))


class ProseMonitor:
    def __init__(self, prompt, decode, report, *, list_limit=None):
        self.decode, self.report = decode, report
        self.enabled = not _LITERAL.search(prompt)
        self.prefix = None
        self.next_check = 24
        self.list_limit = list_limit
        self.list_loop = False

    def __call__(self, tokens):
        if self.enabled and len(tokens) >= self.next_check:
            self.next_check = len(tokens) + 3
            start = cycle(tokens)
            if start is not None:
                text = self.decode(tokens)
                if (self.list_limit is not None and len(tokens)-start>=96
                        and not text.lstrip().startswith(('{','<','```','ASK_USER','TOOL_QUERY'))
                        and ']' not in text and text.count(',')>=self.list_limit
                        and (text.lstrip().startswith('[') or re.fullmatch(
                            r"[0-9, .+\-\s'\"]+", text[-96:]))):
                    # An incomplete list has no safe prefix to show as an answer.
                    self.list_loop = True
                    self.prefix = ''
                    return False
                self.prefix = prose_prefix(text, self.decode(tokens[:start]))
                if self.prefix is not None:
                    return False
                self.next_check += 12
        self.report(tokens)
