"""Evaluate only failed predictions, with immutable batches and no grading data in prompts."""
import argparse,json
from pathlib import Path
from types import SimpleNamespace
import feedback_batch


def main():
    p=argparse.ArgumentParser()
    for k in ('old','current','evidence','adapter','out'):
        p.add_argument(k,type=Path)
    p.add_argument('--size',type=int,choices=range(1,5),default=3)
    p.add_argument('--grade',action='store_true')
    args=p.parse_args()
    trials=args.evidence
    previous=json.loads((trials/'repair-feedback/results.json').read_text())['rows']
    verified={row['case'] for row in json.loads((trials/'repair-threshold/verification.json').read_text())['results']}
    indices=[]
    for i,row in enumerate(feedback_batch.recovered(args.old,args.current)):
        record=previous[row['id']]
        if record['original']['status']=='failed' and record.get('refined',{}).get('status')!='verified' and row['id'] not in verified:
            indices.append(i)
    args.out.mkdir(exist_ok=True)
    for start in range(0,len(indices),args.size):
        group=indices[start:start+args.size]
        print('Batch',1+start//args.size,group,flush=True)
        for i in group:
            folder=args.out/str(i)
            if args.grade and not any(r['patch'] for r in json.loads((folder/'batch.json').read_text())['rows']):continue
            feedback_batch.main(SimpleNamespace(old=args.old,current=args.current,out=folder,
                adapter=args.adapter,stage='grade' if args.grade else 'repair',offset=i,size=1,
                compare=None,diagnostic=False))

if __name__=='__main__':main()
