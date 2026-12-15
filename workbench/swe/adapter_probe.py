"""Synthetic paired diagnostic, never imported by the solver. Run from workbench."""
import ast
import json
import time
from unittest.mock import patch

import engine
from swe_agent import MediumPolicy

CASES = [
    ('copy','yield envelope','yield envelope.copy()', 'Take independent snapshots of each envelope.'),
    ('copy','yield serial, bundle','yield serial, bundle.copy()', 'Do not share the mutable bundle across yields.'),
    ('set','return list(badges)','return set(badges)', 'Return a set of distinct badges.'),
    ('set','return [p for p in pins]','return {p for p in pins}', 'We need unique pins in a set.'),
    ('empty','if packets[0] == tag:', 'if packets and packets[0] == tag:', 'Prevent an IndexError with empty packets.'),
    ('empty','if isinstance(coupons[0], int):', 'if coupons and isinstance(coupons[0], int):','No crash on an empty list of coupons.'),
    ('sum','if min(tolls) > cap:', 'if sum(tolls) > cap:', 'Compare the total of all tolls to the cap.'),
    ('sum','if max(fares.values()) >= limit:', 'if sum(fares.values()) >= limit:', 'Use the combined sum of fares.'),
    ('group','return str(factor)', 'return "(" + str(factor) + ")"', 'Fix missing parentheses around the factor.'),
    ('group','return str(subtree)', 'return "(" + str(subtree) + ")"', 'Ambiguous printing needs parentheses around the subtree.'),
    ('group','return str(divisor)', 'return "(" + str(divisor) + ")"', 'Wrap the divisor in parentheses.'),
    ('group','return str(clause)', 'return "(" + str(clause) + ")"', 'Missing parentheses in clause output.'),
]


def main():
    resident = engine.resident
    for mode in ('base', 'adapter', 'medium-base'):
        def select(small, *, adapter):
            return resident(True, adapter=adapter if mode=='adapter' else None, coding=mode=='medium-base')
        with patch.object(engine, 'resident', select):
            for scope, line, expected, task in CASES:
                policy = MediumPolicy()
                start = time.monotonic()
                result = policy.specialist_retry(scope, line, task)
                elapsed = time.monotonic()-start
                suffix = ' pass' if line.endswith(':') else ''
                ok = bool(result and ast.dump(ast.parse(result+suffix)) == ast.dump(ast.parse(expected+suffix)))
                print(json.dumps(dict(mode=mode, scope=scope, line=line, exact=ok, seconds=elapsed,
                                      calls=len(policy.metrics), peak=max(m['peak'] for m in policy.metrics))),flush=True)


if __name__ == '__main__':
    main()
