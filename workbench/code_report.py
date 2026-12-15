from statistics import median
import json,sys
for file in sys.argv[1:]:
    records=list(map(json.loads,open(file)))
    for tag in dict.fromkeys(r['label'] for r in records):
        rows=[r for r in records if r['label']==tag]
        print(file,tag,len(rows),sum(r['correct'] for r in rows),round(median(r['seconds'] for r in rows),3),round(max(r['peak'] for r in rows)/1e6,1),{l:sum(r['correct'] for r in rows if r['lang']==l) for l in set(r['lang'] for r in rows)})
