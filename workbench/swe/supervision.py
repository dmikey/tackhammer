from harness import *
from locate import candidates
import csv
def hits(patch):
    path=None
    for line in patch.splitlines():
        if line.startswith('--- a/'):path=line[6:]
        elif line.startswith('@@ '):n=int(re.search(r'-(\d+)',line)[1])
        elif path and not line.startswith('+++ ') and line.startswith(('+','-',' ')):
            if line[0]!=' ':yield path,n
            if line[0]!='+':n+=1
if __name__=='__main__':
    with open('locations.csv','w') as out:
        writer=None
        for r in rows():
            if r['instance_id'] not in DEV:continue
            with tempfile.TemporaryDirectory() as d:
                root=Path(d)
                extract(r,root)
                options=candidates(root,r['problem_statement'])
                labels=set(hits(r['patch']))
                y=[]
                for (p,a,b),f in options.items():
                    y.append(int(any((p,i) in labels for i in range(a,b+1))))
                    rec=dict(task_id=DEV.index(r['instance_id']),**f,correct_file=int(any(file==p for file,_ in labels)))
                    if not writer:
                        writer=csv.DictWriter(out,fieldnames=rec)
                        writer.writeheader()
                    writer.writerow(rec)
                print(r['instance_id'],len(y),sum(y),y[:3])
