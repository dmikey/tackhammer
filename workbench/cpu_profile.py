"""Read-only analysis of local Node/V8 CPU profiles. No debugger listener."""
from collections import Counter
import json
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

MAX_BYTES = 4 * 1024 * 1024


def requested(text):
    if text.startswith('/profile '):
        return text.partition(' ')[2].strip()
    match = re.fullmatch(r'(?i)(?:(?:please|can you|could you) )?(?:inspect|analy[sz]e|read|review|profile|check) (?:the )?(?:CPU profile )?([\w./-]+\.cpuprofile)[?.!]*',text.strip())
    return match[1] if match else None


def inspect(root, relative):
    from workspace import safe_path
    root = Path(root).resolve(strict=True)
    if Path(relative).suffix != '.cpuprofile':
        raise ValueError('Select a .cpuprofile inside your project.')
    with safe_path(root,relative).open('rb') as stream:
        data = stream.read(MAX_BYTES+1)
    if len(data)>MAX_BYTES:
        raise ValueError('Use a shorter CPU recording under 4 MiB.')
    try:
        doc = json.loads(data)
        nodes = {n['id']:n['callFrame'] for n in doc['nodes']}
        samples, deltas = doc['samples'], doc['timeDeltas']
        if (not isinstance(samples,list) or not isinstance(deltas,list) or not samples or
            len(samples)!=len(deltas) or len(samples)>200000 or
            any(type(i)!=int or i not in nodes for i in samples) or
            any(type(t)!=int or not 0<=t<10**10 for t in deltas)):
            raise ValueError
        counts = Counter()
        for i, hits in Counter(samples).items():
            frame = nodes[i]
            url = urlsplit(frame['url'])
            if url.scheme!='file' or url.netloc or url.query or url.fragment:
                continue
            path = Path(unquote(url.path))
            if not path.is_relative_to(root):
                continue
            name = str(path.relative_to(root))
            try:
                safe_path(root,name)
            except (ValueError,OSError):
                continue
            line = frame['lineNumber'] + 1
            if type(line)!=int or line<1 or not re.fullmatch(r'[\w./ -]+',name):
                continue
            symbol = re.sub(r'[^\w.$ ]','',frame.get('functionName',''))[:75] or 'anonymous'
            counts[name,line,symbol] += hits
    except (KeyError,TypeError,ValueError,RecursionError,AttributeError) as error:
        raise ValueError('This is not a complete V8 CPU profile with samples and timing data.') from error
    if not counts:
        return dict(route='CPU profile',answer='No sampled frames matched current project files.')
    result = [f'**{len(samples):,} samples over {sum(deltas)/1000:,.1f} ms**',
              'Project functions by share of all leaf samples']
    sources = []
    for (name,line,symbol),count in counts.most_common(5):
        result.append(f'- {symbol} at {name}#{line} · {100*count/len(samples):.1f}% ({count:,} samples)')
        sources.append(dict(path=name,start=line,end=line))
    result.append('These are sample shares. Repeat the same warmed workload after a change and compare median and p95 latency.')
    return dict(route='CPU profile',answer='\n\n'.join(result),sources=sources)
