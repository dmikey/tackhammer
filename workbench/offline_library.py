"""Build a compact, read-only Simple Wikipedia lead index. No network at runtime."""
import bz2
import html
import re
import sqlite3
import sys
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

DEFAULT = Path.home()/'Library/Application Support/Tackhammer/simplewiki.sqlite'


def articles(path):
    keep=False
    with bz2.open(path,'rb') as stream:
        for line in stream:
            if b'<title>' in line:
                title = html.unescape(line.partition(b'<title>')[2].partition(b'</title>')[0].decode())
                keep = False
            elif b'<ns>' in line:
                keep = b'<ns>0</ns>' in line
            elif b'<redirect ' in line:
                keep = False
            elif keep and b'<text ' in line:
                raw = line.partition(b'<text ')[2].partition(b'>')[2]
                while b'</text>' not in raw and len(raw)<24000:
                    more=next(stream,b'')
                    if not more: break
                    raw+=more
                text=html.unescape(raw.partition(b'</text>')[0].decode())
                for _ in range(6):
                    if '{{' not in text: break
                    text=re.sub(r'\{\{[^{}]*\}\}','',text)
                text=re.sub(r'(?is)<!--.*?-->|<ref\b[^>]*?/>|<ref\b.*?</ref>|<[^>]*>|\[\[(?:file|image|category):.*?\]\]','',text)
                text=re.sub(r'\[\[(?:[^\[\]|]*\|)?([^\[\]]+)\]\]',r'\1',text).replace("'''","").replace("''","")
                text=' '.join(text.split('\n==')[0].split())
                if len(text)>65 and not text.startswith(('#','{','|','[')):
                    yield title,text[:650].rsplit(' ',1)[0] if len(text)>650 else text
                keep=False


def build(path,target):
    from vectors import encoder
    model=encoder()
    if not model: raise ValueError('Install local embeddings first')
    target.parent.mkdir(parents=True,exist_ok=True)
    import tempfile
    with tempfile.NamedTemporaryFile(dir=target.parent,delete=False,suffix='.building') as file:
        tmp=Path(file.name)
    db=sqlite3.connect(tmp)
    db.executescript("""PRAGMA journal_mode=OFF; PRAGMA cache_size=-8192;
        CREATE TABLE pages(title TEXT, body TEXT, v BLOB);
        CREATE VIRTUAL TABLE terms USING fts5(title,body,content='pages',detail=none,columnsize=0);
    """)
    from itertools import islice
    it=articles(path)
    count=0
    while batch:=list(islice(it,256)):
        rows=model.encode([t+' '+t+' '+s[:280] for t,s in batch])
        db.executemany('INSERT INTO pages VALUES (?,?,?)',
                       ((t,s,(v*127).round().astype('int8').tobytes()) for (t,s),v in zip(batch,rows)))
        count+=len(batch)
        if count%25600==0: print(count,flush=True)
    if not count: raise ValueError('No articles found')
    db.execute('CREATE INDEX by_title ON pages(title COLLATE NOCASE)')
    db.execute("INSERT INTO terms(terms) VALUES('rebuild')")
    db.commit()
    db.close()
    tmp.replace(target)
    print(count,target.stat().st_size)


@lru_cache(maxsize=48)
def _search(path,stamp,query):
    from vectors import encoder
    from contextlib import closing
    model=encoder()
    words=[s for s in re.findall(r'\w+',query.casefold()) if s not in
           'a an the who what where when how why tell me about in is are of and was were does do for explain'.split()][:7]
    if not words or not model: return ()
    match=' AND '.join('"'+s+'"' for s in words)
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('PRAGMA cache_size=-2048')
        exact=db.execute('SELECT title,body,v FROM pages WHERE title=? COLLATE NOCASE LIMIT 1',(' '.join(words),)).fetchall()
        candidates=exact or db.execute('SELECT title,body,v FROM pages WHERE rowid IN (SELECT rowid FROM terms WHERE terms MATCH ? ORDER BY rank LIMIT 40)',(match,)).fetchall()
    if not candidates: return ()
    q=model.encode([query])[0]
    def score(row):
        title,_,v=row
        return (title.casefold()==' '.join(words),sum(w in title.casefold().split() for w in words),float(model.np.frombuffer(v,dtype='int8')@q))
    return tuple((t,b.rsplit(']]',1)[-1].strip().replace(' ()',''),'https://simple.wikipedia.org/wiki/'+quote(t.replace(' ','_'))) for t,b,_ in sorted(candidates,key=score,reverse=True)[:3])


def search(query,path=DEFAULT):
    if not path.is_file(): return ()
    return _search(path,path.stat().st_mtime_ns,query.strip()[:300])


if __name__=='__main__':
    build(Path(sys.argv[1]),Path(sys.argv[2]) if len(sys.argv)>2 else DEFAULT)


# Match the intent independently of the subject. Counterexamples keep a familiar
# noun in a command or creative brief from winning an encyclopedia lookup.
REFERENCE=('what is subject','what are subject','who was subject','explain subject',
           'tell me about subject','give me an overview of subject','define subject',
           'how does subject work','what does subject mean','who is subject',
           'could you describe subject','help me understand subject','can you explain subject in simple terms')
OTHER=('write a poem about subject','edit subject','fix subject','search the web for subject',
       'check subject in my files','latest news about subject','how are you','run subject',
       'draw subject','write subject code','what is my subject','tell me a joke about subject',
       'install subject','debug subject','show my subject','explain my subject code')

@lru_cache(maxsize=1)
def intent_vectors():
    from vectors import encoder
    return encoder().encode(REFERENCE+OTHER)

@lru_cache(maxsize=48)
def senses(path,stamp,title):
    from contextlib import closing
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
        return db.execute("""SELECT title,body FROM pages WHERE title=? COLLATE NOCASE
            OR (title>=? COLLATE NOCASE AND title<? COLLATE NOCASE) LIMIT 13""",
            (title,title+' (',title+' )')).fetchall()

def lookup(text,path=DEFAULT,history=()):
    from vectors import encoder
    query=text.strip()
    def reference(t,b):
        return (t,b.rsplit(']]',1)[-1].strip().replace(' ()',''),'https://simple.wikipedia.org/wiki/'+quote(t.replace(' ','_')))
    if query.startswith('/wiki '):
        name=query[6:].strip()
        if path.is_file():
            matches=senses(path,path.stat().st_mtime_ns,name)
            if matches:
                return tuple(reference(t,b) for t,b in sorted(matches,key=lambda r:len(r[0]))[:5])
        return search(name,path)
    if not path.is_file() or not encoder() or len(query)>160 or '\n' in query: return ()
    # Look for a complete subject span rather than matching a word in the body.
    tokens=re.findall(r"[\w'-]+",query)
    if not 2<=len(tokens)<=16: return ()
    from intent import relevant_history
    model=encoder()
    spans=[(' '.join(tokens[i:j]),' '.join(tokens[:i]+['subject']+tokens[j:]))
           for i in range(min(8,len(tokens))) for j in range(len(tokens),max(i,len(tokens)-4),-1)
           if 2<len(' '.join(tokens[i:j])) and j-i<len(tokens)]
    if not spans: return ()
    scores=model.encode([x[1] for x in spans])@intent_vectors().T
    pos=scores[:,:len(REFERENCE)].max(axis=1)
    neg=scores[:,len(REFERENCE):].max(axis=1)
    ranked=sorted(((float(p),title) for (title,_),p,n in zip(spans,pos,neg)
                   if p>.78 and p>n+.025),reverse=True)
    if not ranked: return ()
    stamp=path.stat().st_mtime_ns
    for confidence,title in ranked[:3]:
        rows=senses(path,stamp,title)
        if not rows: continue
        if len(rows)>12: return ()
        if len(rows)==1:
            if rows[0][0].casefold()!=title.casefold(): return ()
            return (reference(*rows[0]),)
        # Do not guess the sense from the unqualified title. Use recent local
        # exchanges only for ranking. Never cache conversation content here.
        context=' '.join(str(pair.get(k,'') or '')[:240] for pair in relevant_history(query,history or [])[-2:]
                         for k in ('user','assistant')).strip()
        if not context: return ()
        vec=model.encode([context]+[t[len(title):]+' '+b[:200] for t,b in rows])
        matches=sorted(zip(vec[1:]@vec[0],rows),reverse=True)
        if matches[0][0]<.31 or matches[0][0]-matches[1][0]<.09: return ()
        t,b=matches[0][1]
        return (reference(t,b),)
    return ()
