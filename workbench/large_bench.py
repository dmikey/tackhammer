"""Fixed 4B smoke comparison. Score decoded text before any tool dispatch or fallback."""
from collections import Counter
from specialist_output import decoded
from statistics import median
import engine
import web_specialist
from run import generate, mx


def cases(kind):
    if kind=='tools':
        tasks = {
            'status':['Which branch is checked out here?', 'Report any dirty paths.'],
            'diff':['Display the actual patch in the index.', 'Print the patch for my unstaged edits.'],
            'log':['Print the last three commit subjects.', 'What commits landed recently?'],
            'files':['Enumerate the tracked paths.', 'List the contents of this checkout.'],
            'web':['Find the latest React docs online.', 'Look up Python releases on the internet.'],
            'bash':['Execute ls -lah in the guest.', 'Run uname -a with bash.'],
            'read':['Show the content of server.ts.', 'Read lib/client.rs.'],
            'search':['Find all references to hash_ticket.', 'Locate the definition of parse_form.'],
            'chat':['Explain polymorphism.', 'Good morning!']
        }
        for label,queries in tasks.items():
            for query in queries:
                yield 'Select one action. Reply with the action name only. Actions: status, diff, log, search, read, files, web, bash, chat.\n'+query,label,12
    else:
        counts = Counter()
        for kind,line,goal,target in web_specialist.examples('test'):
            counts[kind] += 1
            if counts[kind] <= 2:
                yield web_specialist.prompt(kind,line,web_specialist.normalize(goal)),target,64


if __name__=='__main__':
    for kind in ['tools','web']:
        for variant in (None,kind):
            model,tok = engine.resident(False,adapter=variant)
            mx.reset_peak_memory()
            hits = 0
            times = []
            for query,target,limit in cases(kind):
                row=generate(model,tok,query,'stream',limit)
                text=decoded(tok.decode(row['ids']))
                hits+=int(text==target)
                times.append(row['seconds'])
                if text!=target: print('miss',target,text[:100],flush=True)
            print(kind,variant,hits,len(times),round(median(times),3),mx.get_peak_memory(),flush=True)
    engine.resident(False)
    assert engine.active_bank.active is None
