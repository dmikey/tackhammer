"""One resident base. Freeze inputs, log each route, bound retries, never execute checkout code."""
import hashlib,sqlite3
from pathlib import Path
import numpy as np
import engine
from residual_head import LABELS,extract
from adaptive_swe.operators import render

LAB=Path(__file__).resolve().parents[3]/'experiments/policy_lab'
SPECIALISTS={'dispatch':LAB/'repair-consensus','guard':LAB/'repair-guard/combined',
             'review':LAB/'repair-threshold/focused'}


class Memory:
    def __init__(self,path):
        path.mkdir(parents=True,exist_ok=True)
        self.path=path/'experience.sqlite'
        with self.connection() as db:
            db.execute('CREATE VIRTUAL TABLE IF NOT EXISTS notes USING fts5(signature,summary,patch UNINDEXED,status UNINDEXED)')
    def connection(self):
        db=sqlite3.connect(self.path)
        db.execute('PRAGMA mmap_size=4194304')
        return db
    def lookup(self,signature):
        with self.connection() as db:
            return db.execute('SELECT summary,status FROM notes WHERE signature MATCH ? ORDER BY rank LIMIT 2',(signature,)).fetchall()
    def evidence(self,role,reason):
        with self.connection() as db:
            return db.execute("""SELECT status,count(*) FROM notes
                WHERE signature MATCH ? AND summary=? GROUP BY status ORDER BY status""",
                (role,reason)).fetchall()
    def rejected(self,patch):
        with self.connection() as db:
            return bool(db.execute("SELECT 1 FROM notes WHERE patch=? AND status='failed'",(digest(patch),)).fetchone())
    def remember(self,signature,summary,patch,status):
        with self.connection() as db:
            if not db.execute('SELECT 1 FROM notes WHERE patch=? AND status=?',(digest(patch),status)).fetchone():
                db.execute('INSERT INTO notes VALUES(?,?,?,?)',(signature,summary,digest(patch),status))


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


class Solver:
    def __init__(self,folder):
        self.memory=Memory(folder)
        self.model,self.tok=engine.resident(True)
    def infer(self,parts,query):
        bank=engine.active_bank
        try:
            size=bank.compose([(SPECIALISTS[name],weight) for name,weight in parts])
            scores=extract(self.model,self.tok,query)[-len(LABELS):]
            if not np.isfinite(scores).all(): raise ValueError('Invalid scores')
            return dict(layers=parts,active_bytes=size,choice=LABELS[int(scores.argmax())],
                        relative=[round(float(n),3) for n in scores-scores.max()])
        finally:
            bank.select()
            engine.active_adapter=None
    def __call__(self,tree,issue,prior,options):
        summary=issue.splitlines()[0][:130]
        trace=[self.infer([('dispatch',1.)],summary)]
        meta=dict(trace=trace)
        if not options:return '',dict(meta,stop='No grounded operation')
        # Re-rank near ties with bounded evidence from previous sealed batches.
        ranked=[]
        for option in options:
            history=dict(self.memory.evidence(option[3],option[5]))
            wins,losses=history.get('verified',0),history.get('failed',0)
            support=(wins-losses)/(wins+losses+2)
            ranked.append((option[0]+.15*support,option,history))
        ranked.sort(key=lambda row: row[0],reverse=True)
        _,first,history=ranked[0]
        uncertain=trace[0]['choice']!=first[3] or first[6]<.5 or bool(history.get('failed'))
        close=len(ranked)>1 and ranked[0][0]-ranked[1][0]<.25
        budget=min(len(options),2 if uncertain or close else 1)
        meta.update(budget=budget,attempts=[])
        for _,option,notes in ranked:
            if len(meta['attempts'])>=budget:
                break
            try:
                patch=render(tree,option)
            except (SyntaxError,ValueError):
                continue
            if patch==prior or self.memory.rejected(patch):
                continue
            _,path,i,role,_,reason,rank,_=option
            uncertain=trace[0]['choice']!=role or bool(notes.get('failed'))
            meta['attempts'].append(dict(role=role,path=path,line=i+1,history=notes))
            context=f'Issue: {summary}\nEvidence: {reason}'
            if notes:
                context+='\nPast observations (advisory): '+str(notes)[:120]
            blend=.15+.25*(1-rank)+.10*uncertain
            trace.append(self.infer([('dispatch',1-blend),('guard',blend)],context))
            review=[('review',1.)]
            if trace[-1]['choice']!=role or rank<.5:
                review=[('review',.8),('guard',.2)]
            verdict=self.infer(review,context+'\n'+patch[:250])
            trace.append(verdict)
            if verdict['choice']=='abstain' and verdict['relative'][LABELS.index(role)] < -5:
                continue
            return patch,dict(meta,role=role,path=path,line=i+1,impulse=rank,reason=reason)
        return '',dict(meta,stop='Unverified or repeated change')
