"""Use mini-SWE-agent's control loop with a single typed file-edit operation."""
import os
from tempfile import TemporaryDirectory

# The embedded agent has no hosted model or machine-wide configuration.
with TemporaryDirectory() as config:
    before=os.environ.get('MSWEA_GLOBAL_CONFIG_DIR')
    os.environ['MSWEA_GLOBAL_CONFIG_DIR']=config
    os.environ.setdefault('MSWEA_SILENT_STARTUP','1')
    try:
        from minisweagent.agents.default import DefaultAgent
    finally:
        if before is None: os.environ.pop('MSWEA_GLOBAL_CONFIG_DIR')
        else: os.environ['MSWEA_GLOBAL_CONFIG_DIR']=before
from engine import change,local_model

class EditEnvironment:
    def __init__(self,request,provider):
        self.request=request
        self.provider=provider
        self.result=None
        self.seen=set()
    def execute(self,action):
        try:
            request=dict(self.request,instruction=action['instruction'])
            self.result=change(**request,model_call=self.provider)
        except (SyntaxError, ValueError, RuntimeError) as error:
            # Keep only actionable, bounded feedback. Replaying identical
            # validation failures with greedy decoding wastes a full pass.
            feedback=str(error)[:320]
            repeated=feedback in self.seen
            self.seen.add(feedback)
            return {'error':feedback,'repeated':repeated}
        return {'patch':self.result['patch']}
    def get_template_vars(self): return {}
    def serialize(self): return {'workspace_scope':'one selected file'}

class EditModel:
    def format_message(self,role,content,**options):
        return dict(role=role,content=content,**options)
    def query(self,messages):
        instruction=messages[1]['content']
        if messages[-1]['role']=='tool':
            instruction+='\nPrevious attempt failed validation: '+messages[-1]['content']
        return self.format_message('assistant','Propose complete file',extra={'actions':[{'instruction':instruction}]})
    def format_observation_messages(self,message,outputs,variables):
        output=outputs[0]
        if 'patch' in output:
            return [self.format_message('exit','Patch ready',extra={'exit_status':'Submitted','submission':output['patch']})]
        if output['repeated']:
            return [self.format_message('exit',output['error'],extra={'exit_status':'Stalled','submission':''})]
        return [self.format_message('tool',output['error'])]
    def get_template_vars(self): return {}
    def serialize(self): return {}

def run(request,provider=local_model):
    from time import perf_counter
    from project_checkpoint import current
    persistent=current.get() is not None
    start=perf_counter()
    env=EditEnvironment(request,provider)
    agent=DefaultAgent(EditModel(),env,system_template='Reviewable local edits.',
                       instance_template='{{task}}',step_limit=4 if persistent else 0,wall_time_limit_seconds=0 if persistent else 180)
    result=agent.run(request['instruction'])
    if result.get('exit_status')!='Submitted':
        failures=[x['content'] for x in agent.messages if x['role']=='tool']
        reason={'Stalled':'Validation stopped improving','TimeExceeded':'Edit time budget reached'}.get(result.get('exit_status'),'Edit interrupted')
        raise ValueError(reason+' · '+(failures[-1] if failures else result.get('exit_status','Patch unavailable')))
    return dict(env.result,seconds=perf_counter()-start,attempts=agent.n_calls)
