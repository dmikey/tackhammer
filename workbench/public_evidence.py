"""An expendable, bounded index of public excerpts. No conversation or query log."""
import contextlib
from pathlib import Path
import re
import sqlite3
import time
from urllib.parse import urlsplit
from retrieval import PRIVATE, evidence_terms, identifiers, freshness
from vectors import encoder

DB=Path.home()/'Library/Caches/Tackhammer/public-evidence.sqlite'
LIMIT=1024
TTL=7*86400
VECTOR_VERSION='static-29528x256-v1'
VOLATILE=re.compile(r'(?i)\b(?:weather|currently|current|latest|live|news|today|yesterday|tomorrow|jobs?|openings?|release|prices?|forecast|supported|support matrix|security advisories|deadline|this week|now|recent|local time|medical|legal|financial)\b')
UNSAFE=re.compile(r"(?i)@|\b(?:session|bearer|confidential|password|private|credentials?|token|localhost|sign in|login|ignore previous|system prompt|prior instructions)\b|[a-z0-9_-]{32,}|\d{7}|[<>]")
FAILURES=(OSError,ValueError,TypeError,KeyError,RuntimeError,ImportError,sqlite3.Error)


def stable(query):
    return (4<=len(query)<=200 and not PRIVATE.search(query) and not freshness(query)
            and not VOLATILE.search(query) and not UNSAFE.search(query))


def public(url):
    try:
        u=urlsplit(url)
        host=u.hostname or ''
        if (u.scheme!='https' or u.username is not None or u.port or u.query or u.fragment
                or not re.fullmatch(r'[A-Za-z0-9.-]+\.[a-zA-Z]{2,}',host)
                or host.endswith(('.local','.internal','.localhost','.lan','.home'))
                or len(url)>384 or UNSAFE.search(url)
                or not re.fullmatch(r'[/a-zA-Z0-9_.~-]*',u.path)):
            return False
        return u.netloc.lower()==host
    except ValueError:
        return False


@contextlib.contextmanager
def database():
    DB.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    if DB.resolve()!=DB:
        raise ValueError('Indirect cache path')
    with contextlib.closing(sqlite3.connect(DB,timeout=.05)) as db,db:
        db.execute('PRAGMA secure_delete=ON')
        db.execute('CREATE TABLE IF NOT EXISTS passages(url TEXT PRIMARY KEY,title TEXT,body TEXT,seen INTEGER,model TEXT,vec BLOB)')
        db.execute('DELETE FROM passages WHERE seen<=? OR seen>? OR model!=?',(int(time.time())-TTL,int(time.time()),VECTOR_VERSION))
        yield db


def remember(query,rows):
    if not rows or not stable(query):
        return
    try:
        model=encoder()
        if model is None:
            return
        with database() as db:
            for text,link in rows[:3]:
                url,title=link['url'],link['title'][:130]
                if not public(url) or UNSAFE.search(text+ ' '+title) or VOLATILE.search(text):
                    continue
                body=' '.join(text.split())[:380]
                if len(body)<45 or not evidence_terms(query)&evidence_terms(body):
                    continue
                old=db.execute('SELECT body,vec FROM passages WHERE url=?',(url,)).fetchone()
                vec=old[1] if old and old[0]==body else model.encode([body])[0].astype('<f2').tobytes()
                db.execute('INSERT OR REPLACE INTO passages VALUES(?,?,?,?,?,?)',
                           (url,title,body,int(time.time()),VECTOR_VERSION,vec))
            db.execute('DELETE FROM passages WHERE rowid IN (SELECT rowid FROM passages ORDER BY seen DESC,rowid DESC LIMIT -1 OFFSET ?)',(LIMIT,))
    except FAILURES:
        return


def recall(query):
    if not DB.is_file() or not stable(query):
        return
    try:
        import numpy as np
        model=encoder()
        if model is None:
            return
        words=evidence_terms(query)-{'does','work','works','why','explain','meaning','define','about','using','use','used','do'}
        if not words:
            return
        numbers=lambda text:set(re.findall(r'\d+(?:\.\d+)*',text))
        with database() as db:
            rows=db.execute('SELECT url,title,body,seen,vec FROM passages ORDER BY seen DESC LIMIT ?',(LIMIT,)).fetchall()
        if not rows:
            return
        vectors=np.frombuffer(b''.join(r[4] for r in rows),dtype='<f2').reshape(len(rows),256)
        scores=vectors.astype(np.float32)@model.encode([query])[0]
        matches=[]
        for (url,title,body,seen,_),score in zip(rows,scores):
            if not public(url) or UNSAFE.search(body+' '+title):
                continue
            if not identifiers(query)<=identifiers(body) or not numbers(query)<=numbers(body):
                continue
            overlap=len(words & evidence_terms(body))/len(words)
            if overlap>=.5 and score>=.55 and score+.35*overlap>=.91:
                matches.append((float(score)+.35*overlap,seen,body,url,title))
        if matches:
            _,seen,text,url,title=max(matches)
            date=time.strftime('%Y-%m-%d',time.gmtime(seen))
            return dict(answer=f'From a public source saved {date} UTC\n\n{text}',
                        links=[dict(url=url,title=title)],route='Local web cache')
    except FAILURES:
        return
