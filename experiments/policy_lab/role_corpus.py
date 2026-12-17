"""Independent role clauses and non-code contrasts. No benchmark inputs."""
import itertools,json,random,sys
from pathlib import Path

clauses={
'I': 'locate the handler|show its implementation|find the entry point|explain the code|follow the execution path|walk through the logic|trace method calls|find where this lives|show who invokes it|identify the responsible routine|outline the architecture|explain the data flow|find the function|describe the internals|which component implements it|track the state mutation|what runs here|locate the source|investigate the cause|debug the crash|walk me through it|explain how it works|find the code|where is it handled|which class manages it|show the call graph',
'T': 'recommend unit tests|suggest assertions|find automated checks|what verifies it|where are the tests|what covers it|show test coverage|locate fixtures|how can we verify it|identify tests|write a failing test|find a regression test|verify behavior|design a test matrix|show the specs|check unit cases|find tests|which checks cover it|suggest test cases|show how to test it|look for assertions|what tests exist|find mocks|examine integration tests',
'R': 'review it|look for race conditions|assess the risks|critique the design|find potential pitfalls|identify boundary cases|what could fail|find possible bugs|point out problems|which edge cases matter|flag suspicious behavior|identify regressions|what might go wrong|look for flaws|what can break|check for leaks|evaluate correctness|check error handling|review changes|spot concurrency issues|what scenarios are missing|check for deadlocks|find corner cases|identify limitations|assess safety|inspect boundary conditions',
'ITR':'perform a detailed audit|audit everything|full engineering review|go wide|do a deep dive|comprehensive review|audit the module|inspect from every angle'}
objects='the file reader|this change|the RPC server|the task queue|the login controller|the session|our code|the cache|the config loader|this handler|the pipeline|the upload flow|the parser|the API|the renderer|the algorithm|the repository|the component|that method|the mutex|the email worker|the retry policy|the patch|a database query|the request path|the last commit|the browser tab|the new feature|this function|the protocol|the backend|the decoder'.split('|')
personal='my CV|my job application|my résumé|a job interview|a bedtime fable|my English|my spelling|my grammar|a short story|my portfolio|my writing|a campaign|local cafés|the solar system|my speaking skills|a math problem|my French|a newsletter|my biography|a cover letter|my language skills|my dictionary skills|a song|a recipe|a weather forecast|the history of science|my knowledge|the planets|my presentation|an eclipse|my geography skills|my essay|a menu|a photograph|a letter to a friend|my fitness|a birthday invitation'.split('|')
def corpus():
    rng=random.Random(923)
    for key in ('I','T','R','IT','IR','TR','ITR'):
        for i in range(1600):
            obj=rng.choice(objects)
            actions=[rng.choice(clauses[k].split('|')) for k in key]
            if key=='ITR' and i%2:actions=[rng.choice(clauses[key].split('|'))]
            rng.shuffle(actions)
            action=rng.choice([' and ',', ',' then ',' plus ']).join(actions)
            yield rng.choice([action,action+' for '+obj,'For '+obj+', '+action,action.replace(' it',' '+obj,1),'Please '+action+' on '+obj]),key
    for action,obj in itertools.product('review|help me with|test|check|write about|critique|tell me about|how does it work|explain|make|verify|summarize|proofread|quiz me on|think about|find|describe|illustrate|research|compare|rate|can you review|how does|suggest ideas for'.split('|'),personal):
        yield action+' '+obj,'CHAT'
    for obj in objects:
        for action in ('write a poem about','joke about','compose an announcement about','send a reminder about','draw a cartoon of','make a poster about','schedule a meeting about'):
            yield action+' '+obj,'CHAT'

if __name__=='__main__':
    base,dest=map(Path,sys.argv[1:])
    with dest.open('w') as out:
        out.write(base.read_text())
        for text,label in sorted(set(corpus())):
            print(json.dumps(dict(messages=[dict(role='user',content='Engineering roles?\n'+text),dict(role='assistant',content=label)])),file=out)
