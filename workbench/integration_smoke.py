"""Exercise notebooks, command templates and the MCP subprocess."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from engine import change,handle
from project_prompts import expand
from workspace import tools

with tempfile.TemporaryDirectory() as directory:
    root=Path(directory)
    subprocess.run(['/usr/bin/git','init','-q'],cwd=root,check=True)
    notebook=dict(nbformat=4,nbformat_minor=5,metadata={'language_info':{'name':'python'}},cells=[{
        'cell_type':'code','id':'specific','execution_count':2,'metadata':{},
        'source':['value = 10\n','print(value)\n'],
        'outputs':[dict(output_type='stream',name='stdout',text=['10\n'])]
    }, {'cell_type':'markdown','id':'notes','metadata':{},'source':['# Example']}])
    raw=json.dumps(notebook,indent=1)+'\n'
    (root/'example.ipynb').write_text(raw)
    result=change(directory,'example.ipynb#cell=1','','Literal','value = 10','value = 11')
    assert 'value = 11' in result['patch'] and result['source_path']=='example.ipynb'
    assert (root/'example.ipynb').read_text()==raw
    assert json.loads(result['candidate'])['cells'][0]['outputs']==notebook['cells'][0]['outputs']
    applied=handle(dict(operation='apply',root=directory,relative=result['source_path'],
                        instruction=result['candidate'],source_hash=result['source_hash'],reviewed_patch=result['patch']))
    assert applied.get('answer'),applied
    assert 'value = 11' in tools(root,'/read example.ipynb#cell=1')
    (root/'.impulse/commands').mkdir(parents=True)
    (root/'.impulse/commands/review.md').write_text('---\ndescription: review\n---\nReview $ARGUMENTS')
    assert expand(directory,'/review example.ipynb')=='Review example.ipynb'
    assert not expand(directory,'/../.git')
    packets=[dict(jsonrpc='2.0',id=1,method='initialize',params=dict(protocolVersion='2025-11-25')),
             dict(jsonrpc='2.0',id=2,method='tools/list'),
             dict(jsonrpc='2.0',id=3,method='tools/call',params=dict(name='workspace_read',
                    arguments={'path':'example.ipynb#cell=1'})),
             dict(jsonrpc='2.0',id=4,method='tools/call',params=dict(name='workspace_read',
                    arguments={'path':'../example.ipynb'}))]
    call=subprocess.run([sys.executable,str(Path(__file__).with_name('mcp_server.py')),'--workspace',directory],
                        text=True,input='\n'.join(map(json.dumps,packets))+'\n',capture_output=True,check=True)
    result=[json.loads(line)['result'] for line in call.stdout.splitlines()]
    assert result[0]['serverInfo']['name']=='tackhammer-workspace'
    assert len(result[1]['tools'])==6
    assert 'value = 11' in result[2]['content'][0]['text']
    assert result[3]['isError']
    print('Notebook patch, preserved outputs, project prompt import and MCP stdio checks passed.')
