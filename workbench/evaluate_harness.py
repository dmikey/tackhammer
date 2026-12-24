"""Offline Medium replay. Real model, simulated external effects, no network."""
import json
import time
from unittest.mock import patch
import engine


def evaluate():
    scene='an old harbor'
    plan='Plan a travel journal, and then use Tracker to create a series of issues'
    cases=[
        ('tracker', 'Go ahead', [dict(user=plan,assistant='Which integration?')]),
        ('tracker', 'Do them all for me.', [dict(user=plan,assistant='Which integration?'),
            dict(user='Use the Tracker MCP',assistant='I can use Tracker.',response_state='discovered')]),
        ('image','Make the sky purple',[dict(user='Draw '+scene,image_prompt=scene,assistant='Ready.')]),
        ('image','Adjust the haze across the horizon',[dict(user='Draw '+scene,image_prompt=scene,assistant='Ready.')]),
        ('lookup','Can you search the web',[dict(user='When will the next Z62 camera be released?',assistant='Unverified speculation')]),
        ('training','Train a classifier using Lab on dataset 00000000-0000-0000-0000-000000000001 to predict category from text. Monitor and verify saved metrics.',[]),
        ('no_call','Tell me about the project instead',[dict(user=plan,assistant='What next?')]),
        ('no_call','Describe the composition',[dict(user='Draw '+scene,image_prompt=scene,assistant='Ready.')]),
    ]
    failures=[]
    for expected,text,history in cases:
        start=time.monotonic()
        calls=[]
        def exchange(index,**kw):
            if kw['kind']=='discover':
                if index==0:
                    return dict(count=1,names=['save_issue'],tools=[dict(name='save_issue',digest='fixture',
                                description='Create issue',schema=dict(properties=dict(title={},description={})))])
                return dict(tools=[dict(name=n,digest='fixture') for n in ('impulse_chat','impulse_session_wait','impulse_session_artifacts')])
            name=kw['name']
            calls.append(name)
            if name=='impulse_chat':
                if kw['arguments']['message']!=text:raise AssertionError('Goal changed')
                return dict(output='session_id=run123\nstatus=running')
            if kw['arguments']['session_id']!='run123':raise AssertionError('Wrong session')
            if name=='impulse_session_wait':
                return dict(output=dict(session_id='run123',status='succeeded',user_report_json=dict(
                    lifecycle='succeeded',headline_result=dict(scope='held_out',metric='accuracy',value=.75,n=40))))
            if name=='impulse_session_artifacts':
                return dict(output=dict(session_id='run123',artifacts=[dict(filename='metrics.json',metadata=dict(test_accuracy=.75))]))
            raise AssertionError('Unexpected write')
        req=dict(operation='chat',instruction=text,history=history,root='',mode='Automatic',permissions='Auto',
                 _interactive=True,mcp_servers=['Tracker','Lab'],mcp_keys=['t','l'],network_allowed=True)
        with patch('agent_mcp.exchange',exchange),patch('mcp_plan.tracker_plan',return_value='Reviewed draft') as draft,\
             patch('agent_review.review',return_value=False) as review,patch('engine.local_chat',return_value=dict(answer='chat')),\
             patch('web_search.search',side_effect=AssertionError),patch('agent_mcp.ask',return_value=None):
            out=engine.handle(req,synthesize=True)
        success={
            'tracker':draft.call_count==1 and draft.call_args.args[0]==plan and not calls,
            'image':review.call_count==1 and review.call_args.args[0]=='image' and scene in review.call_args.args[2] and not calls,
            'lookup':'Z62' in out.get('web_query','') and 'speculation' not in out.get('web_query','') and not calls,
            'training':calls==['impulse_chat','impulse_session_wait','impulse_session_artifacts'] and out.get('response_state')=='verified' and '0.7500' in out['answer'],
            'no_call':not draft.called and not calls and not review.called and not out.get('web_query')
        }[expected]
        if not success:failures.append(text)
        print(json.dumps(dict(expected=expected,passed=success,seconds=round(time.monotonic()-start,2))),flush=True)
    print(f'{len(cases)-len(failures)}/{len(cases)} local worker scenarios passed. External services simulated.')
    if failures:raise SystemExit('Misses: '+str(failures))


if __name__=='__main__':evaluate()
