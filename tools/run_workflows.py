"""Run the diagnostic bundle with isolated, offline test conversations."""
import json,os,sys,subprocess,secrets
from pathlib import Path
from workflow_cases import cases
from specialist_trials import PROFILES

def matches(value,want):
    if isinstance(want,str) and want.startswith('+'):
        if not isinstance(value,str):return False
        return all((word.strip('!').casefold() in value.casefold()) != word.startswith('!') for word in want[1:].split(';'))
    return value==want

def main(root,keys,explicit=None):
    suite=cases()
    if explicit is not None:suite.update(explicit)
    elif os.environ.get('TACKHAMMER_FRESH_SUITE'):
        suite.update(json.loads(Path(os.environ['TACKHAMMER_FRESH_SUITE']).read_text()))
    if set(suite)!=set(PROFILES):raise ValueError('Incomplete workflow inventory')
    rows={}
    run=root/secrets.token_hex(6)
    run.mkdir(mode=0o700)
    print(run,flush=True)
    chosen=keys or list(suite)
    for i in range(0,len(chosen),4):
        group=chosen[i:i+4]
        tests=[(k,[t[:2] for t in suite[k]]) for k in group]
        tokens=['Workflow '+secrets.token_hex(7) for _ in range(2*len(group))]
        env=dict(os.environ,TACKHAMMER_TEST_PROJECT_GOAL=json.dumps(tokens),TACKHAMMER_VERIFY_LANES='m'*len(tokens),TACKHAMMER_SPECIALIST_CHECK=json.dumps(tests))
        cmd=[root/'Tackhammer.app/Contents/MacOS/Tackhammer','--verify-project-chat','--verify-turns','-ApplePersistenceIgnoreState','YES','-memoryEnabled','NO','-idleSuggestions','NO','-projectRecall','NO','-workOffline','YES','-approvals','Auto','-preferredEngine','Automatic','-workspace','']
        log=run/f'{i}.log'
        with log.open('x') as stream:
            subprocess.run(cmd,env=env,stdout=stream,stderr=subprocess.STDOUT,timeout=900,check=True)
        lines=[s for s in log.read_text().splitlines() if s.startswith('turn ')]
        if len(lines)!=len(tokens):raise RuntimeError(log)
        for n,line in enumerate(lines):
            key=group[n//2]
            if not line.startswith(f'turn {n+1} Workflow {key} '):
                print(key,line[:120],flush=True)
                rows.setdefault(key,[]).append({'invalid':line[:120]})
                continue
            row=json.loads(line[line.index('{'):])
            for arm in (['base','previous','candidate'] if 'candidate' in row else ['base','previous']):
                result=row[arm]
                result['passed']=matches(result['value'],suite[key][n%2][2]) if result['used'] else None
            rows.setdefault(key,[]).append(row)
            print(key,*[v.get('error',v['passed']) for v in [row[a] for a in ('base','previous','candidate') if a in row]],flush=True)
        (run/'report.json').write_text(json.dumps(rows,indent=2))
    return rows
if __name__=='__main__':main(Path(sys.argv[1]).resolve(),sys.argv[2:])
