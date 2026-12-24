"""Offline native strength probe. Never submit smoke results to the publishing gate."""
import sys,os,json,subprocess,shutil
from pathlib import Path
from specialist_trials import PROFILES

def main():
 source=Path.home()/'Applications/Tackhammer.app'
 suite=Path(sys.argv[2]).resolve() if len(sys.argv)>2 else Path(__file__).with_name("native_specialist_cases.txt").resolve()
 tools=Path(__file__).resolve().parent
 output=Path(sys.argv[1]).resolve()
 output.mkdir(mode=0o700)
 os.chdir(output)
 app=output/'Tackhammer.app'
 subprocess.run(['cp','-cR',source,app],check=True)
 runtime=app/'Contents/Resources/Runtime/workbench'
 engine=runtime/'engine.py'
 text=engine.read_text()
 pos=text.index('    from profiles import resolve_command',text.index('def handle(request,'))
 hook="""    if (request.get('operation')=='chat' and os.environ.get('TACKHAMMER_SPECIALIST_CHECK')
            and os.environ.get('TACKHAMMER_TEST_PROJECT_GOAL') and os.environ.get('TACKHAMMER_VERIFY_LANES')):
        from native_specialist_check import compare
        return compare(request,sys.modules[__name__])
"""
 if hook not in text:
  engine.write_text(text[:pos]+hook+text[pos:])
 shutil.copyfile(tools/'native_specialist_check.py',runtime/'native_specialist_check.py')
 (runtime/'specialist_profiles.py').write_text('PROFILES='+repr(PROFILES))
 subprocess.run(['codesign','-f','-s','-',app],check=True)
 subprocess.run(['codesign','--verify','--strict',app],check=True)
 rows=[row.replace('\\n','\n').split('|') for row in suite.read_text().splitlines()]
 assert len(rows)==35 and {r[0] for r in rows}==set(PROFILES)-{'tools-v2'}
 def grade(text,want):
  if want.startswith('+'):
   return all((i[1:].casefold() not in text.casefold()) if i[0]=='!' else (i.casefold() in text.casefold()) for i in want[1:].split(';'))
  return text.strip().strip('`').strip()==want
 out={}
 for model in sorted(set(m for m,mix in PROFILES.values())):
  group=[r for r in rows if PROFILES[r[0]][0]==model]
  for pos in range(0,len(group),4):
   batch=group[pos:pos+4]
   keys=[r[0] for r in batch]
   prompts=[r[i] for r in batch for i in (1,3)]
   log=Path('test-'+keys[0].replace('/','-')+'.log')
   if log.exists(): raise FileExistsError(log)
   if batch:
    env=dict(os.environ,TACKHAMMER_TEST_PROJECT_GOAL=json.dumps(prompts),TACKHAMMER_VERIFY_LANES='m'*len(prompts),TACKHAMMER_SPECIALIST_CHECK=json.dumps(keys))
    cmd=[app/'Contents/MacOS/Tackhammer','--verify-project-chat','--verify-turns','-ApplePersistenceIgnoreState','YES','-memoryEnabled','NO','-idleSuggestions','NO','-projectRecall','NO','-workOffline','YES','-approvals','Auto','-preferredEngine','Automatic','-workspace','']
    print('Testing',keys,flush=True)
    with log.open('w') as f:
     result=subprocess.run(cmd,env=env,timeout=600,stdout=f,stderr=subprocess.STDOUT)
    result.check_returncode()
   lines=[line for line in log.read_text().splitlines() if line.startswith('turn ')]
   assert len(lines)==len(batch)*2,(log,lines)
   for j,entry in enumerate(batch):
    record=[]
    for i in range(2):
     line=lines[2*j+i]
     assert ' Comparison '+entry[0]+' ' in line,line
     values=json.loads(line[line.index('{'):])
     record.append({k:grade(values[k],entry[2*i+2]) for k in ['base','previous','candidate']})
    out[entry[0]]=record
    print(entry[0],record,flush=True)
   Path('out.json').write_text(json.dumps(out,indent=2))
 print({k:sum(all(t[k] for t in r) for r in out.values()) for k in ['base','previous','candidate']})

if __name__=='__main__': main()
