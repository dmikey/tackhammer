"""Offline challenge set. No real conversations or tool calls."""
import time,resource,statistics
from tool_discovery import discover
from intent import relevant_history
from engine import handle
negative="Hello|Hi!|Hey there!|Thank you!|That was helpful|Yes go ahead|Could we change the subject|How's your day|Good afternoon|Nice work|what else can you help with|Can we create a package.json for a nodejs project|Write me a test suite|Help fix my build|I want to start a project|Tell me how you work|Please format this code|Do you understand|Great thanks!|Are you there".split('|')
positive="SwiftUI animation examples|WWDC 2026 sessions|electric bicycles|macOS app development|Toronto weather today|Lake Michigan|fastapi authentication|M1 performance|Fibonacci numbers|European rail map|current gold prices|Pydantic v2|Xcode 28|Raspberry Pi|Python async documentation|GitHub Actions|Roman architecture|Saturn rings|Tokyo hotels|Swift concurrency guide".split('|')
cases=negative+positive
start=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
t=time.perf_counter()
discover(positive[0],'web')
print('cold ms',round((time.perf_counter()-t)*1000,2))
times=[]
for _ in range(6):
    fp=[]; fn=[]
    for example in cases:
        t=time.perf_counter()
        route=discover(example,'web')
        times.append((time.perf_counter()-t)*1000)
        if route and example in negative: fp.append(example)
        if not route and example in positive: fn.append(example)
print('old correct 20/40, new',40-len(fp+fn),'FP',fp,'FN',fn)
print('median ms',round(statistics.median(times),3),'process peak delta MB',round((resource.getrusage(resource.RUSAGE_SELF).ru_maxrss-start)/1e6,2))
for pending in ('web','search'):
    reply=handle(dict(operation='chat',instruction='Hello',root='',pending_tool=pending))
    assert reply.get('answer','').startswith('Hi!') and not reply.get('web_query') and not reply.get('pending_tool')
assert discover('invoice_total','search')==('search','invoice_total')
assert discover('show me git status','web')==('workspace','/status')
assert discover('search the web for Hello')==('web','Hello')
old=dict(user='SwiftUI application navigation stack',assistant='Use NavigationStack and a path',outcome='helpful')
irrelevant=dict(user='chocolate cakes',assistant='bake until done')
history=[old,irrelevant,dict(old,outcome='needs-work'),irrelevant,irrelevant]
assert relevant_history('SwiftUI navigation stack',history)==[old,irrelevant,irrelevant]

# Measure the policy's marginal contribution over the identical deterministic gates.
import intent
original=intent.policy
try:
    intent.policy=lambda:{'probability':0.0}
    print('rules and topic/identifier overrides only',sum(bool(discover(t,'web'))==(t in positive) for t in cases),'/40')
finally:
    intent.policy=original
