"""Local, synthetic mini-SWE repairs with independent checks in disposable Apple VMs."""
import json,tempfile,subprocess,time
from pathlib import Path
from guest_check import check
from engine import handle

CASES=[
('discount','discount() { echo $(( $1 + $2 )); }','Fix discount so it subtracts the discount amount from the price.','discount 22 7; discount 100 0; discount 30 30','15\n100\n0'),
('valid','valid() { if [ "$1" -gt 18 ]; then echo yes; else echo no; fi; }','An age of exactly 18 should qualify. Keep younger users ineligible.','valid 17; valid 18; valid 19','no\nyes\nyes'),
('prefix','prefix() { echo "${1##*/}"; }','Return the directory portion of a slash-separated path. Remove only the last component.','prefix src/bin/main; prefix /opt/local/tools/run; prefix a/b','src/bin\n/opt/local/tools\na'),
('count','count() { echo "$1"; }','Return the total number of arguments. Arguments containing spaces count once.','count a "b c"; count; count one','2\n0\n1'),
('fallback','fallback() { echo "${1-default}"; }','Use the word default when the first argument is unset or empty. Preserve nonempty text.','fallback; fallback ""; fallback "two words"','default\ndefault\ntwo words'),
('even','even() { if [ $(( $1 % 2 )) -eq 1 ]; then echo even; else echo odd; fi; }','Correct the parity check including negative numbers and zero.','even -3; even -4; even 0; even 9','odd\neven\neven\nodd')]
def run_guest(code,tests):
    return check((code+'\n'+tests+'\n').encode(),' ',bash=True)['answer']

def evaluate(case):
    name,source,task,tests,expected=case
    with tempfile.TemporaryDirectory() as folder:
        root=Path(folder).resolve()
        path=root/(name+'.sh')
        path.write_text(source+'\n')
        def git(*args):
            return subprocess.run(['/usr/bin/git',*args],cwd=root,capture_output=True,check=True)
        git('init','-q')
        git('add',path.name)
        git('-c','user.name=Fixture','-c','user.email=fixture@example.invalid','-c','core.hooksPath=/dev/null','commit','-qm','before')
        target='Exit 0\n'+expected
        before=run_guest(source,tests)
        assert before.startswith('Exit 0\n') and before!=target,before
        start=time.perf_counter()
        req=dict(root=str(root),relative='',mode='Automatic',operation='chat')
        read=handle(dict(req,instruction='Read '+path.name))
        assert read['answer'].strip()==source
        proposal=handle(dict(req,relative=path.name,operation='preview',instruction=task,needle='',replacement=''))
        assert path.read_text()==source+'\n'
        if proposal.get('error'): raise ValueError(proposal['error'])
        result=handle(dict(req,operation='apply',relative=path.name,instruction=proposal['candidate'],
                    source_hash=proposal['source_hash'],reviewed_patch=proposal['patch']))
        if result.get('error'): raise ValueError(result['error'])
        status=handle(dict(req,instruction='Show me Git status'))
        assert path.name in status['answer']
        assert git('diff','--name-only').stdout.decode().strip()==path.name
        after=run_guest(path.read_text(),tests)
        return dict(name=name,passed=after==target,wall=time.perf_counter()-start,model_seconds=proposal['seconds'],
                    peak_mlx_mb=proposal['peak']/1e6,attempts=proposal['attempts'],route=proposal['route'],
                    before=before,after=after,expected=target,patch=proposal['patch'])
if __name__=='__main__':
    for case in CASES:
        try: row=evaluate(case)
        except Exception as error: row=dict(name=case[0],passed=False,error=str(error))
        print(json.dumps(row),flush=True)
