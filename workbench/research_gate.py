"""Build synthetic readiness rows only, never use real session data or diagnostic tasks."""
import csv,hashlib,json,sys
from research_policy import samples

def export(out,teachers):
    rows=[]
    for _,row in samples('train'):
        _,user,answer=row['messages']
        state=user['content'].split('. ',1)[1].removeprefix('Progress: ')
        rows.append((state,user['content'],answer['content']))
    for item in teachers:
        if not item['valid']:
            rows.append((item['state'],item['state'],item['action']))
    writer=csv.writer(out)
    writer.writerow(['id','family','progress','ready'])
    for i,(state,text,label) in enumerate(rows):
        writer.writerow([i,hashlib.sha256(state.encode()).hexdigest()[:16],text,int(label=='finish')])
if __name__=='__main__':
    with open(sys.argv[1]) as f:export(sys.stdout,json.load(f))
