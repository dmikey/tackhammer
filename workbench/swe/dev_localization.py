"""Synthetic localization benchmark. No benchmark checkouts or evaluation patches."""
import csv,random,sys,tempfile
from pathlib import Path
from focus import functions

def projects(seed, count):
    rng=random.Random(seed)
    verbs='merge split parse validate normalize encode compare render resolve sort read decode combine compress append update convert match group'.split()
    topics='records groups labels metrics prices segments dates windows handles numbers samples modes fields names frames logs batches'.split()
    for group in range(count):
        topic,other=rng.sample(topics,2)
        verb,alt,helper=rng.sample(verbs,3)
        names=[verb+'_'+topic,alt+'_'+topic,helper+'_'+topic,verb+'_'+other]
        target=rng.randrange(3)
        name=names[target]
        file=rng.choice(['core','utils','operations',topic])
        owner=rng.choice(['Engine','Writer','Adapter','Processor'])
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            for base in [file,'legacy','backup']:
                text=f'class {owner if base==file else "Archive"}:\n'
                for i,n in enumerate(names):
                    if base!=file and rng.random()<.6:continue
                    tag=topic if i!=3 else other
                    action=rng.choice(['limit','threshold','width','size'])
                    text+=f'    def {n}(self, {tag}, {action}):\n'
                    if base==file and i==target:
                        line=len(text.splitlines())+1
                        field=action
                    text+=f'        if len({tag}) < {action}:\n            return []\n'
                    text+=rng.choice([f'        return list({tag})\n',f'        return sorted({tag})\n',f'        return self.{names[(i+1)%4]}({tag}, {action})\n'])
                (root/(base+'.py')).write_text(text)
            caller=rng.choice([names[3],name])
            issue=rng.choice([f'{caller}() fails with short {topic}',f'{name} mishandles {field}',f'Wrong {topic} at the {field}',f'{owner}.{name}() returns the wrong result'])
            issue+=rng.choice([f'\nThe {file}.py implementation of {name} must include the {field}.',f'\n  File "{file}.py", line {line}, in {name}\nValueError',f'\nObserved with {owner}.{name}({topic}, 2)',f'\nTrace the error to {file}.py when {name} is called',f'\n{name} should accept valid {topic}.'])
            yield group,root,issue,file+'.py',line

def main():
    writer=None
    for g,root,issue,path,n in projects(2103,100):
        for (file,a,b),features in functions(root,issue):
            row=dict(group_id=g,**features,hit=int(file==path and a<=n<=b))
            if writer is None:
                writer=csv.DictWriter(sys.stdout,fieldnames=list(row))
                writer.writeheader()
            writer.writerow(row)
if __name__=='__main__':main()

def evaluate(tree, seed, count):
    from locate import score
    from focus import prior
    outcomes=[0]*4
    for g,root,issue,path,n in projects(seed,count):
        candidates=list(functions(root,issue))
        def signals(pair):
            (file,a,b),f=pair
            baseline=prior(f)
            learned=score(tree,f)
            grounded=baseline+60*f['frame']*f['trace']+30*f['trace']*f['mention']+30*f['qualified']
            return baseline,learned,grounded,grounded+8*learned
        for i in range(len(outcomes)):
            (file,a,b),_=max(candidates,key=lambda pair:signals(pair)[i])
            outcomes[i]+=int(file==path and a<=n<=b)
    return outcomes
