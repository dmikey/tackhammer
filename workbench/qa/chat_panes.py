"""Native offline conversation smoke test. Keep prompts outside the app."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess

def check(log, lanes):
    main = side = 0
    expected = []
    for lane in lanes:
        main += lane == 'm'
        side += lane == 's'
        expected.append(('main' if lane == 'm' else 'side', str(main), str(side)))
    actual = re.findall(r'^lane (main|side) (\d+) (\d+)$', log, re.M)
    # The native verifier only emits lane counters for mixed-pane sessions.
    if 's' not in lanes and not actual and re.search(r'^presented side ', log, re.M):
        raise ValueError('Unexpected side chat activity')
    if ((actual or 's' in lanes) and actual != expected) or re.findall(r'^turn (\d+) ',log,re.M) != [str(i+1) for i in range(len(lanes))]:
        raise ValueError('Missing or duplicated turn, or response in the wrong pane')
    for pane in {item[0] for item in expected}:
        if not re.search(r'^presented '+pane+' ',log,re.M):
            raise ValueError('No live view observed in '+pane)
    if re.search(r'^presented .*?(?:Decoding|Planned steps|LoRA|Intent ·|Starting ·)',log,re.M):
        raise ValueError('Internal status in the transcript')

def run(app, output, lanes, messages):
    exe = app/'Contents/MacOS/Tackhammer'
    if len(messages)!=len(lanes) or set(lanes)-set('ms'):
        raise ValueError('Use m or s for each message')
    env = dict(os.environ, TACKHAMMER_TEST_PROJECT_GOAL=json.dumps(messages), TACKHAMMER_VERIFY_LANES=lanes)
    args=[exe,'--verify-project-chat','--verify-turns','-ApplePersistenceIgnoreState','YES',
          '-memoryEnabled','NO','-idleSuggestions','NO','-projectRecall','NO','-workOffline','YES',
          '-approvals','Auto','-preferredEngine','Automatic','-workspace','']
    with output.open('x') as log, output.with_suffix('.err').open('x') as err:
        with subprocess.Popen(args,env=env,stdout=log,stderr=err) as proc:
            try:
                proc.wait(timeout=300*len(messages)+60)
            except subprocess.TimeoutExpired:
                proc.terminate()
                raise
    if proc.returncode:
        raise RuntimeError(f'Native test exited {proc.returncode}. See {output}')
    check(output.read_text(),lanes)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('app', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('lanes')
    parser.add_argument('messages', nargs='+')
    run(**vars(parser.parse_args()))
