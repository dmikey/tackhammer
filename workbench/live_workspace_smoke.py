"""Exercise offline terminal, workspace index and /bash on a disposable folder."""
import os
from pathlib import Path
import select
import subprocess
import sys
import tempfile
import time

import engine
from workspace import index, tools


def smoke():
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp).resolve()/'test project'
        root.mkdir()
        subprocess.run(['/usr/bin/git','init','-q',str(root)],check=True)
        work=index(str(root))
        assert not work.search('foo',semantic=False)
        process=subprocess.Popen([sys.executable,'-B',str(Path(__file__).with_name('terminal_session.py')),
                                  temp,'','offline','--workspace',str(root),'Auto'],
                                 stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        def wait(marker,command=None):
            if command:
                process.stdin.write(command+b'\n')
                process.stdin.flush()
            data=b''
            deadline=time.monotonic()+(90 if marker==b"TACK_READY" else 25)
            while time.monotonic()<deadline:
                if not select.select([process.stdout],[],[],1)[0]: continue
                chunk=os.read(process.stdout.fileno(),4096)
                if not chunk:break
                data+=chunk
                if marker in data:return
            raise AssertionError((marker,process.poll(),data[-500:]))
        try:
            wait(b'TACK_READY')
            from guest_shell import login_shell
            if login_shell()=='zsh':
                wait(b'ZSH_CONFIRMED',b'k=zsh_confirmed; print ${(U)k}')
                wait(b'\x1e/shared/subdir\x1f',b'mkdir subdir; cd subdir')
                wait(b'\x1e/shared\x1f',b'cd ..')
            wait(b'created',b'test ! -e /sys/class/net/eth0 && touch foo.txt && echo created')
            assert tools(root,'/findfile foo')=='foo.txt'
            if os.environ.get('TACKHAMMER_INDEX_PROBE'):
                view=subprocess.check_output([os.environ['TACKHAMMER_INDEX_PROBE'],str(root)],text=True)
                assert view.count('foo.txt')==2,view
                print('Swift Files and Changes found foo.txt')
            def search(text):
                return engine.handle(dict(operation='chat',mode='Automatic',instruction='/search '+text,
                                    root=str(root),live_workspace=True,permissions='Auto'))['answer']
            assert 'foo.txt' in search('foo')
            from artifact_tool import dashboard
            (root/'sales.csv').write_text('Date,Amount\n2026-01-02,12\n')
            report=dashboard(dict(root=str(root),relative='sales.csv',instruction='Monthly dashboard'),None)
            html=root/'sales-dashboard.html'
            html.write_text(report['source'])
            wait(b'VM_READ_OK',b"grep -q 'dataset' sales-dashboard.html && echo vm_read_ok | tr a-z A-Z")
            wait(b'VM_EDIT_OK',b"echo '<!-- fern_marker -->' >> sales-dashboard.html && echo vm_edit_ok | tr a-z A-Z")
            assert 'fern_marker' in html.read_text()
            assert 'sales-dashboard.html' in search('fern_marker')
            assert 'sales-dashboard.html' in subprocess.check_output(['/usr/bin/git','status','--short'],cwd=root,text=True)
            print('Offline VM read the dashboard. Filesystem, Git and agent search saw the VM edit.')
            chat=dict(operation='chat',mode='Automatic',root=str(root),live_workspace=True,
                      network_allowed=False,permissions='Auto',browser_page=False,relative='',
                      needle='',replacement='',history=[])
            def ask(text):
                reply=engine.handle(dict(chat,instruction=text))
                assert reply.get('route')=='Workspace inspection',reply
                chat['history'].append(dict(user=text,assistant=reply['answer'],
                                            observation=reply.get('observation'),retry_paths=reply.get('retry_paths'),
                                            source_paths=[s['path'] for s in reply.get('sources',[])]))
                return reply['answer']
            assert 'empty' in ask('Can you see foo.txt on the file system?')
            wait(b'written',b'echo saffron_marker > foo.txt && echo written')
            assert 'saffron_marker' in ask('how about now?')
            assert 'saffron_marker' in search('saffron_marker')
            reply=engine.handle(dict(operation='bash',root=str(root),live_workspace=True,
                                permissions='Ask first',online_approved=True,network_allowed=False,
                                instruction='cat foo.txt && echo garden_marker > from_chat.txt'))
            assert 'saffron_marker' in reply['answer'],reply
            wait(b'garden_marker',b'cat from_chat.txt')
            wait(b'removed',b'rm foo.txt && echo removed')
            assert 'couldn’t read' in ask('Is it still there?')
            search('saffron_marker')
            assert 'foo.txt' not in work.files
            print('Live terminal, empty file lookup, content refresh, /bash and deletion passed')
        finally:
            process.terminate()
            process.wait(timeout=8)


if __name__=='__main__':
    smoke()
