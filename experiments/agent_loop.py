"""Local mini-SWE-agent integration probe. Run with the bundled Runtime and
Runtime/workbench on PYTHONPATH and TACKHAMMER_GUEST set to the VM helper.
No model output executes on the host. All code is ephemeral.
"""
import argparse
import json
import time

import engine
from mini_bridge import DefaultAgent
from project_agent import snapshot
from tool_guest import run
from run import generate

SYSTEM = """You are fixing a Python function. Respond with exactly one action per turn.
READ to see the source and tests.
WRITE followed by the complete replacement Python source to stage a patch.
TEST to check the staged code.
First inspect the code. Fix the underlying defect. Run tests after editing.
No markdown or explanations. Never claim a result yourself."""
TASK = "Fix the discount calculation. A 20 percent discount on 50 should leave 40."
SOURCE = "def discounted(price, percent):\n    return price * (1 + percent / 100)\n"
TESTS = """from shop import discounted

def test_discount():
    assert discounted(50, 20) == 40
    assert discounted(100, 0) == 100
    assert discounted(80, 100) == 0
    assert discounted(200, 12.5) == 175
"""


class Sandbox:
    def __init__(self):
        self.source = SOURCE
        self.verification_seconds = 0
        self.calls = []

    def execute(self, action):
        verb, _, body = action['text'].partition(' ')
        self.calls.append(verb if verb in ('READ','WRITE','TEST') else 'invalid')
        if verb == 'READ':
            return 'shop.py\n' + self.source + '\ntest_shop.py\n' + TESTS
        if verb == 'WRITE' and body.strip():
            self.source = body.strip() + '\n'
            return 'Staged shop.py. Run TEST to verify.'
        if verb == 'TEST':
            start = time.monotonic()
            files = {'shop.py': self.source.encode(), 'test_shop.py': TESTS.encode()}
            code, log = run('python','test',snapshot(files),lambda _: None,network=False)
            self.verification_seconds += time.monotonic() - start
            if code == 0 and '1 passed' in log and self.source != SOURCE:
                return None
            return 'Tests failed. Revise shop.py.\n' + log[-800:]
        return 'Invalid action. Use READ, WRITE followed by source, or TEST.'

    def get_template_vars(self): return {}
    def serialize(self): return {'actions': self.calls}


class LocalModel:
    def __init__(self, small, reuse):
        self.reuse = reuse
        self.model, self.tok = engine.resident(small)
        self.metrics = []

    def format_message(self, role, content, **kwargs):
        return dict(role=role, content=content, **kwargs)

    def query(self, messages):
        chat = [dict(role=m['role'], content=m['content']) for m in messages]
        row = generate(self.model,self.tok,chat,'stream',128,
                       prefix_stream=engine.prompt_prefix if self.reuse else None,prefix_revision='agent-probe')
        metrics = {k:row[k] for k in ('prompt','ttft_ms','tps','seconds','peak','prefix_reused')}
        self.metrics.append(dict(metrics, generated=len(row['ids'])))
        text = engine.decoded(self.tok.decode(row['ids'])).strip()
        action = text.replace('WRITE\n','WRITE ',1)
        return self.format_message('assistant',text,extra={'actions':[{'text':action}]})

    def format_observation_messages(self, message, outputs, variables):
        if outputs[0] is None:
            return [self.format_message('exit','Tests passed',extra={'exit_status':'Submitted'})]
        return [self.format_message('tool',outputs[0])]

    def get_template_vars(self): return {}
    def serialize(self): return {}


def probe(small, reuse=True):
    engine.prompt_prefix.prefix.clear()
    start = time.monotonic()
    model, env = LocalModel(small, reuse), Sandbox()
    loaded = time.monotonic()
    agent = DefaultAgent(model,env,system_template=SYSTEM,instance_template='{{task}}',
                         step_limit=6,wall_time_limit_seconds=120)
    result = agent.run(TASK)
    print(json.dumps(dict(model='0.6B' if small else '4B', status=result['exit_status'],
                          reuse=reuse,actions=env.calls,source=env.source,load_s=loaded-start,
                          elapsed_s=time.monotonic()-start,vm_s=env.verification_seconds,
                          inference=model.metrics)))
    return result['exit_status']=='Submitted'


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--small',action='store_true')
    parser.add_argument('--compare',action='store_true',help='Warm up, then compare prefix reuse in both orders')
    args = parser.parse_args()
    passed = probe(args.small)
    if args.compare:
        for reuse in (False, True, True, False):
            passed = probe(args.small, reuse) and passed
    raise SystemExit(0 if passed else 1)
