"""Verify conversational tool selection and the approval boundary."""
import subprocess
import tempfile
from pathlib import Path

from engine import handle
from tool_discovery import discover


def chat(instruction,**kwargs):
    return handle(dict(operation='chat',root='',relative='',mode='Automatic',instruction=instruction)|kwargs)


first=chat('Can you search the web?')
assert first['answer']=='What would you like me to search for?' and first['pending_tool']=='web',first
followup=chat('SwiftUI NavigationSplitView documentation',pending_tool=first['pending_tool'])
assert followup['web_query']=='SwiftUI NavigationSplitView documentation' and 'links' not in followup,followup
direct=chat('Could you look up SwiftUI NavigationSplitView online?')
assert direct['web_query']=='SwiftUI NavigationSplitView',direct
assert chat('Never mind',pending_tool='web')['answer']=='Okay, I’ll skip the search.'
assert 'error' in handle(dict(operation='web',instruction='SwiftUI'))
assert discover('Can you recommend a data structure?') is None
assert discover('What model are you?',pending='web') is None
with tempfile.TemporaryDirectory() as directory:
    path=Path(directory)
    subprocess.run(['/usr/bin/git','init','-q'],cwd=path,check=True)
    (path/'settings.py').write_text('feature_flag = True\n')
    assert chat('List dirty files',root=directory)['route']=='Local workspace tool'
    assert chat('/findfile TING',root=directory)['answer']=='settings.py'
    assert chat('/findfile invalid',root=directory)['answer']==''
    assert chat('/assist Display Dockerfile',root=directory)['route'].endswith('read suggestion')
    assert chat('/assist run pwd',root=directory)['route'].endswith('bash suggestion')
    assert chat('Can you show me git status?',root=directory)['route']=='Local workspace tool'
    assert 'feature_flag' in chat('Read settings.py',root=directory)['answer']
    found=chat('Search the workspace for feature_flag',root=directory)
    assert 'settings.py' in found['answer'],found
print('Follow-up, direct discovery, cancel, local tools and web approval boundary passed.')
