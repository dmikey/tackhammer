from pathlib import Path
from statistics import median,mean
import json,sys
for file in sys.argv[1:]:
    data=list(map(json.loads,Path(file).read_text().splitlines()))
    ref={(r['key'],r['trial']):r['ids'] for r in data if r['job']=='current'}
    print(file,'n, median TTFT ms, total seconds, max MLX MB, mean KV MB, token parity, exact key retrieval, key responses')
    for job in dict.fromkeys(r['job'] for r in data):
        rows=[r for r in data if r['job']==job]
        keys=[r for r in rows if r['key'].startswith('key')]
        print(job,len(rows),round(median(r['ttft_ms'] for r in rows)),round(sum(r['seconds'] for r in rows),3),round(max(r['peak'] for r in rows)/1e6,2),round(mean(r['kv'] for r in rows)/1e6,2),sum(r['ids']==ref.get((r['key'],r['trial'])) for r in rows),sum(r['answer'].strip()==str(1201+31*int(r['key'][3:])) for r in keys),[r['answer'][:15] for r in keys])
