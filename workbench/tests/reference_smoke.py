"""Replay a JSON array of [[question, expected regex], ...] conversations offline.
This checks expected terms and records routes. Review complete answers separately.
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

def run(app, turns, timeout):
    if not 1 <= len(turns) <= 8:
        raise ValueError("Each conversation must have one to eight turns")
    prompts = [question for question, _ in turns]
    if any(not q.strip() or q.lstrip().startswith('/') for q in prompts):
        raise ValueError("Use ordinary chat messages")
    proc = subprocess.run(
        [app / "Contents/MacOS/Tackhammer", "--verify-project-chat", "--verify-turns",
         "-memoryEnabled", "NO", "-idleSuggestions", "NO", "-projectRecall", "NO",
         "-workOffline", "YES", "-approvals", "Auto", "-preferredEngine", "Automatic",
         "-workspace", ""],
        env=dict(os.environ, TACKHAMMER_TEST_PROJECT_GOAL=json.dumps(prompts, ensure_ascii=False)),
        capture_output=True, text=True, timeout=timeout, check=True)
    return evaluate(turns, proc.stdout)

def evaluate(turns, stdout):
    chunks = re.split(r"(?m)^turn (\d+) ", stdout)[1:]
    if chunks[::2] != [str(i+1) for i in range(len(turns))]:
        raise ValueError("Missing, repeated or out-of-order turn")
    for (question, expected), raw in zip(turns, chunks[1::2]):
        match = re.fullmatch(r"(.+?) (observed|unconfirmed|failed|waiting|blocked|cancelled) (.*)",
                             raw.strip(), re.S)
        if not match:
            raise ValueError(f"Unknown response format: {raw[:100]}")
        route, state, answer = match.groups()
        flags = 0 if re.fullmatch(r'[A-Z][a-z]?', expected) else re.I
        hit = bool(re.search(r'\b(?:'+expected+r')\b',answer,flags))
        yield dict(question=question, expected=expected, answer=answer, route=route,
                   state=state, term_match=hit, observed_match=hit and state=='observed')

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('suite',type=Path)
    cli.add_argument('--app',type=Path,default=Path.home()/'Applications/Tackhammer.app')
    cli.add_argument('--timeout',type=int,default=360)
    args=cli.parse_args()
    errors=0
    for i,turns in enumerate(json.loads(args.suite.read_text())):
        for row in run(args.app,turns,args.timeout):
            print(json.dumps(dict(conversation=i+1,**row),ensure_ascii=False),flush=True)
            errors+=not row['observed_match']
    return int(errors>0)

if __name__=='__main__':
    sys.exit(main())
