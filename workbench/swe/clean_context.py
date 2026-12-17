"""Keep the reported symptom and current evidence, separate from speculative edits."""
import re

def compact(report):
    issue, marker, evidence = report.rpartition('\nEvidence:')
    if not marker:
        return report[:500]
    # Preserve a complete, short failed attempt when it fits alongside
    # the observation. Long reports still give current evidence priority.
    cleaned = re.sub(r' Local rank score [0-9.]+\s*$', '', report)
    if len(cleaned)<=500 and evidence.strip():
        return cleaned
    issue = issue.partition('\nAttempt:')[0].strip()
    evidence = re.sub(r' Local rank score [0-9.]+\s*$', '', evidence.strip())
    if not evidence:
        return issue[:480]
    # Preserve the contract but never displace evidence with a long issue.
    return issue[:min(140,max(0,488-len(evidence)))]+'\nEvidence: '+evidence[:488]


def uses_dispatch(report):
    """Prefer the type specialist for operator dispatch or mixed-operand arithmetic."""
    return bool(re.search(
        r'__(?:r|i)?(?:add|mul|sub|truediv|floordiv|pow|mod|matmul|or|and|xor)__'
        r'|\b(?:operands?|reflected|arithmetic|operator overloading|NotImplemented)\b'
        r'|(?:\w|\))\s+(?:\+|-|\*{1,2}|/{1,2}|[|&^%])\s+(?:\w|\()',
        report, re.I))


def select_adapter(report, general, dispatch):
    return dispatch if uses_dispatch(report) else general
