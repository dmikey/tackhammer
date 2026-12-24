"""Offline worker restart replay. Simulate the host and service, never launch MCP."""
from importlib.util import find_spec
import json
from pathlib import Path
import selectors
import subprocess
import sys
import tempfile
import uuid


def evaluate():
    session=str(uuid.uuid4())
    prompt='Train a classifier using Lab on dataset 00000000-0000-0000-0000-000000000001 to predict category from text. Monitor and verify saved metrics.'
    request=dict(operation='chat',instruction=prompt,history=[],root='',relative='',mode='Automatic',
                 permissions='Auto',mcp_servers=['Lab'],mcp_keys=['lab'],network_allowed=True)
    calls=[]
    engine=Path(find_spec('engine').origin)
    with tempfile.TemporaryDirectory() as tmp:
        journal=Path(tmp)/'checkpoint.json'
        for restarted in (False,True):
            if restarted:
                receipt=json.loads(journal.read_text())
                request.update(recover_job=True,mcp_context=receipt['server'],mcp_refs=[receipt],
                               history=[dict(response_state='waiting')],instruction='Check status')
            with subprocess.Popen([sys.executable,'-B',str(engine),'--serve'],cwd=engine.parent.parent,
                                  stdin=subprocess.PIPE,stdout=subprocess.PIPE,bufsize=0) as worker:
                def send(packet):
                    worker.stdin.write((json.dumps(packet)+"\n").encode())
                try:
                    send(request)
                    with selectors.DefaultSelector() as selector:
                        selector.register(worker.stdout,selectors.EVENT_READ)
                        for _ in range(120):
                            if not selector.select(90):raise TimeoutError('Worker stalled')
                            event=json.loads(worker.stdout.readline())
                            if 'activity' in event:continue
                            if 'job_checkpoint' in event:
                                assert not restarted
                                journal.write_text(json.dumps(event['job_checkpoint']))
                                send(dict(saved=True))
                                if event['job_checkpoint'].get('session_id')==session:break
                                continue
                            if 'mcp_agent' not in event:
                                assert restarted and event.get('verified') and '0.7500' in event['answer'],event
                                break
                            action=json.loads(event['mcp_agent'])
                            if action['kind']=='discover':
                                result=dict(tools=[dict(name=name,digest='fixture') for name in
                                    ('impulse_chat','impulse_session_wait','impulse_session_artifacts')])
                            else:
                                name=action['name']
                                calls.append(name)
                                if not restarted:
                                    assert name=='impulse_chat' and calls==[name]
                                    assert json.loads(journal.read_text())['workflow']=='submitting'
                                    result=dict(output=dict(session_id=session,status='running'))
                                else:
                                    assert action['arguments']['session_id']==session
                                    if name=='impulse_session_wait':
                                        result=dict(output=dict(session_id=session,status='succeeded',user_report_json=dict(
                                            lifecycle='succeeded',headline_result=dict(scope='held_out',metric='accuracy',value=.75,n=40))))
                                    else:
                                        assert name=='impulse_session_artifacts'
                                        result=dict(output=dict(session_id=session,artifacts=[dict(filename='metrics.json',metadata=dict(test_accuracy=.75))]))
                            send(dict(mcp_result=json.dumps(result)))
                        else:raise AssertionError('Step limit')
                finally:
                    worker.kill()
        assert calls==['impulse_chat','impulse_session_wait','impulse_session_artifacts'],calls
        print('Worker restart passed. One simulated submission, same run, verified saved metric.')


if __name__=='__main__':
    evaluate()
