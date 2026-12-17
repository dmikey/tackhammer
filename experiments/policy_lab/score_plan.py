"""Summarize full classification and the subset that would generate advice."""
import json
from pathlib import Path
import sys


def score(results, threshold=.97):
    correct = sum(a == b for a,b,p in results)
    active = [(a,b) for a,b,p in results if p >= threshold and b != 'PASS']
    hints = sum(a == b for a,b in active)
    false_alerts = sum(a == 'PASS' for a,b in active)
    return dict(correct=correct, total=len(results), correct_hints=hints,
                hints=len(active), false_alerts=false_alerts)


if __name__=='__main__':
    for path in map(Path,sys.argv[1:]):
        rows=json.loads(path.read_text())
        print(path.name,score(rows))
