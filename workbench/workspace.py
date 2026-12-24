"""Small, incremental, in-memory search index and typed Git tools."""
import functools
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import time

from polyglot_line import LANGUAGES

EXTENSIONS = {"."+ext for ext in LANGUAGES} | set(".py .swift .rs .sol .js .jsx .ts .tsx .go .mod .ex .exs .rb .java .kt .c .cpp .h .hpp .md .toml .yaml .yml .json .sh .css .html .svg .mmd .csv .tsv .sql .vue .svelte .txt .ipynb".split())
EXCLUDE = {'.git','node_modules','.venv','vendor','dist','build','fixtures','package-lock.json','Cargo.lock','yarn.lock'}
WORD = re.compile(r"[A-Za-z_][A-Za-z_0-9]{1,63}|[0-9]{2,8}")
STOP = set("where what which how who can does is are this the that about with from for show explain find could would when please file code implemented implementation repository".split())


def git(root, *args, limit=70000, accepted=(0,)):
    cmd = ['/usr/bin/git','--no-pager','-c','core.hooksPath=/dev/null','-c','core.fsmonitor=false',
           '-c','core.quotePath=false',*args]
    env = {**os.environ,'GIT_OPTIONAL_LOCKS':'0','GIT_TERMINAL_PROMPT':'0'}
    process = subprocess.run(cmd,cwd=root,env=env,capture_output=True,timeout=8)
    if process.returncode not in accepted:
        raise ValueError(process.stderr.decode(errors='replace').strip()[:700] or 'Git command failed.')
    return process.stdout[:limit].decode('utf-8',errors='replace')


def source_paths(root):
    root=Path(root).resolve(strict=True)
    if any((p/'.git').exists() for p in (root,*root.parents)):
        yield from git(root,'ls-files','-z','--cached','--others','--exclude-standard',limit=600000).split('\0')[:-1]
        return
    # Plain project folders. Avoid hidden files, dependencies and nested repositories.
    remaining=12000
    for current,folders,files in os.walk(root,followlinks=False):
        base=Path(current)
        remaining-=len(folders)+len(files)+1
        folders[:]=sorted(p for p in folders if not p.startswith('.') and p not in EXCLUDE
                           and not (base/p).is_symlink() and not (base/p/'.git').exists())
        for name in sorted(files):
            if not name.startswith('.') and name not in EXCLUDE:
                yield str((base/name).relative_to(root))
        if remaining<=0: return

def tools(root, request):
    _, _, argument = request.partition(' ')
    command = request.split(' ',1)[0].lower()
    if command=='/status':
        return git(root,'status','--short','--branch','--untracked-files=normal',limit=9000)
    if command=='/diff':
        unstaged=git(root,'diff','--no-ext-diff','--no-textconv','--no-color',limit=18000)
        staged=git(root,'diff','--cached','--no-ext-diff','--no-textconv','--no-color',limit=18000)
        return '\n\n'.join(s for s in (f'Unstaged\n{unstaged}' if unstaged else '',f'Staged\n{staged}' if staged else '') if s) or 'No staged or unstaged changes.'
    if command=='/log':
        if not git(root,'rev-parse','--verify','--quiet','HEAD',accepted=(0,1)).strip():
            return 'This repository has no commits yet.'
        return git(root,'log','-8','--format=%h  %ad  %s','--date=short',limit=9000)
    if command=='/read':
        if not argument: raise ValueError('Enter /read followed by a project-relative path.')
        from notebooks import read_cell,split_path
        relative,cell=split_path(argument.strip())
        if cell is not None:
            return read_cell(read(root,relative,128000),cell)[0]
        match=re.fullmatch(r'(.+):(\d+)(?:-(\d+))?',relative)
        if match:
            relative=match[1]
            first=int(match[2])
            last=int(match[3] or first)
            if first<1 or last<first or last-first>=120:
                raise ValueError('Select an inclusive range of up to 120 lines.')
            lines=read(root,relative,50000).splitlines()
            if first>len(lines):
                raise ValueError('The line range starts beyond the end of the file.')
            return '\n'.join(f'{n}: {line}' for n,line in enumerate(lines[first-1:last],first))
        if Path(relative).suffix.lower()=='.log':
            return log_excerpt(root,relative) or '(No complete log entries)'
        source = read(root,relative,16000)
        return source or '(Empty file)'
    if command in ('/files','/findfile'):
        prefix=argument.strip()
        paths=(name for name in source_paths(root) if (prefix.casefold() in name.casefold() if command=='/findfile' else name.startswith(prefix)) and not any(c in name for c in '\r\n'))
        result=[]
        for name in paths:
            try:
                safe_path(root,name)
            except (OSError,ValueError):
                continue
            if Path(name).suffix.lower() in EXTENSIONS:
                result.append(name)
            if len(result)==(12 if command=='/findfile' else 120):
                break
        if command=='/findfile': return '\n'.join(result)
        return '\n'.join(result) or 'No indexed source files match that prefix.' 
    if command=='/search':
        if not argument.strip(): raise ValueError('Enter a symbol or phrase after /search.')
        if argument.startswith('--auto '):
            query = argument[7:].strip()
            if not query: raise ValueError('Enter a search phrase.')
            hits = index(str(root)).search(query, gate=True)
        else:
            hits = index(str(root)).search(argument)
        return '\n\n'.join(f"{h['path']}:{h['start']}–{h['end']}\n{h['text']}" for h in hits) or 'No matching indexed source.'
    raise ValueError('Use /status, /diff, /log, /read path, /files, or /search query.')


def log_excerpt(root,relative):
    """Read only the named project log. Missing data can be checked on a later tick."""
    import stat
    from diagnosis import excerpt
    name=Path(relative)
    if (name.is_absolute() or str(name)!=relative or name.suffix.lower()!='.log'
            or any(p.startswith('.') or p in EXCLUDE for p in name.parts)):
        raise ValueError('Choose a relative project log.')
    flags=os.O_RDONLY|os.O_NOFOLLOW|os.O_DIRECTORY
    fd=os.open(root,flags)
    try:
        for part in name.parts[:-1]:
            child=os.open(part,flags,dir_fd=fd)
            os.close(fd)
            fd=child
        with os.fdopen(os.open(name.name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd),'rb') as f:
            info=os.fstat(f.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or info.st_uid!=os.getuid():
                raise ValueError('Choose a regular, user-owned log.')
            f.seek(max(0,info.st_size-128000))
            data=f.read(128000)
        if b'\0' in data:raise ValueError('Choose a text log.')
        if info.st_size>128000:data=data.partition(b'\n')[2]
        return excerpt(data.decode('utf-8','replace'),1250)
    except FileNotFoundError:
        return ''
    except OSError as exc:
        raise ValueError('Check access to the approved log path.') from exc
    finally:
        os.close(fd)


def safe_path(root, relative):
    root=Path(root).resolve(strict=True)
    name=Path(relative)
    if name.is_absolute() or any(part.startswith('.') or part in EXCLUDE for part in name.parts):
        raise ValueError('Choose a project source path.')
    path=root/name
    if path.resolve()!=path or not path.is_relative_to(root) or not path.is_file():
        raise ValueError('Choose a regular file inside the workspace.')
    return path


def read(root, relative, max_bytes):
    path = safe_path(root,relative)
    if path.suffix.lower() not in EXTENSIONS and path.name not in {'Makefile','Dockerfile','README'}:
        raise ValueError('Choose a supported source or documentation file.')
    with path.open('rb') as handle:
        data=handle.read(max_bytes+1)
    if len(data)>max_bytes or b'\x00' in data:
        raise ValueError('This file exceeds the text read limit.')
    return data.decode('utf-8')


def terms(query):
    names=WORD.findall(query)
    tokens=[]
    for word in names:
        if word.lower() in STOP: continue
        tokens.append(word.lower())
        tokens.extend(piece.lower() for piece in re.findall(r'[A-Z]?[a-z]+|[A-Z]+(?=[A-Z][a-z]|\b)',word)
                      if len(piece)>2 and piece.lower()!=word.lower())
    return list(dict.fromkeys(tokens))[:24]


@functools.lru_cache(maxsize=1)
def retrieval_policy():
    import json
    path=Path(__file__).with_name('context-policy.json')
    try:
        return json.loads(path.read_text())['policy']
    except (OSError,ValueError,KeyError):
        return None


def gate_prefers_hybrid(query):
    policy=retrieval_policy()
    if not policy:
        return True
    row=dict(words=len(terms(query)),identifier=int('_' in query),
             question=int(query.endswith('?')),chars=len(query))
    node=policy['tree']
    while 'feature' in node:
        node=node['le' if row[node['feature']]<=node['threshold'] else 'gt']
    return node['value']>=policy['fallback_threshold']


class SourceIndex:
    def __init__(self,root):
        self.root=Path(root).resolve(strict=True)
        self.db=sqlite3.connect(':memory:')
        self.db.execute("CREATE VIRTUAL TABLE source USING fts5(path UNINDEXED, names, body, start UNINDEXED, stop UNINDEXED)")
        self.files={}
        self.refreshed=0
        self.vectors={}
        self.matrix=None
        self.vector_keys=[]

    def refresh(self):
        if time.monotonic()-self.refreshed<1.0: return
        kept=set()
        for relative in source_paths(self.root):
            name=Path(relative)
            if (not relative or any(p.startswith('.') or p in EXCLUDE for p in name.parts)
                or (name.suffix.lower() not in EXTENSIONS and name.name not in {'Makefile','Dockerfile','README'})):
                continue
            if len(kept)>=1600: break
            try:
                path=safe_path(self.root,relative)
                stat=path.stat()
                if stat.st_size>50000: continue
                signature=(stat.st_mtime_ns,stat.st_ctime_ns,stat.st_size)
                kept.add(relative)
                if self.files.get(relative)==signature: continue
                text=read(self.root,relative,50000)
                sections=[(relative,text)]
                if name.suffix.lower()=='.ipynb':
                    import json
                    notebook=json.loads(text)
                    sections=[(f'{relative}#cell={i+1}',''.join(cell.get('source',[])))
                              for i,cell in enumerate(notebook.get('cells',[])[:100])]
            except (OSError,ValueError):
                kept.discard(relative)
                continue
            self.remove(relative)
            for label,section in sections:
                lines=section.splitlines() or ["(Empty file)"]
                for start in range(0,min(len(lines),850),34):
                    end=min(start+42,len(lines))
                    body='\n'.join(lines[start:end])
                    names=' '.join(terms(label)+terms(' '.join(lines[start:end])[:3600]))
                    cursor=self.db.execute('INSERT INTO source VALUES (?,?,?,?,?)',(label,names,body,start+1,end))
                    if len(self.vectors)<6500:
                        self.vectors[cursor.lastrowid]=None
                        self.matrix=None
            self.files[relative]=signature
        for relative in set(self.files)-kept:
            self.remove(relative)
            del self.files[relative]
        self.refreshed=time.monotonic()

    def remove(self,relative):
        prefix=relative+'#cell='
        where='path=? OR substr(path,1,?)=?'
        args=(relative,len(prefix),prefix)
        for row, in self.db.execute('SELECT rowid FROM source WHERE '+where,args):
            self.vectors.pop(row,None)
            self.matrix=None
        self.db.execute('DELETE FROM source WHERE '+where,args)

    def semantic(self,query):
        from vectors import encoder
        model=encoder()
        if not model or not self.vectors: return []
        np=model.np
        if self.matrix is None:
            missing=[key for key,value in self.vectors.items() if value is None]
            for start in range(0,len(missing),64):
                batch=missing[start:start+64]
                records=dict(self.db.execute('SELECT rowid,path || char(10) || substr(body,1,2500) FROM source WHERE rowid IN ('+
                                             ','.join('?' for _ in batch)+')',batch))
                values=model.encode([records[key] for key in batch]).astype(np.float16)
                for key,value in zip(batch,values): self.vectors[key]=value
            self.vector_keys=list(self.vectors)
            self.matrix=np.stack([self.vectors[key] for key in self.vector_keys]).astype(np.float32)
        score=self.matrix @ model.encode([query])[0]
        top=np.argsort(-score,kind='stable')[:24]
        return [self.vector_keys[i] for i in top if score[i]>=0.27]

    def symbol_context(self,query):
        # Restrict only explicit single-symbol lookups. General questions still use hybrid RAG.
        lookup=re.fullmatch(r"(?i)(?:what(?:'s| is) (?:the (?:numeric )?value of )?|where is |return (?:only )?the (?:numeric )?value of )`?([a-z_]\w{1,62})`?(?: defined| set to)?[?!. ]*",query.strip())
        if not lookup: return []
        symbol=lookup[1]
        if not re.search(r'_|[a-z][A-Z]|[0-9]|^[A-Z]{2,}$',symbol): return []
        exact=re.compile(r'(?<!\w)'+re.escape(symbol)+r'(?!\w)')
        found={}
        for path,body,start in self.db.execute('SELECT path,body,start FROM source WHERE source MATCH ? LIMIT 48',('body:"'+symbol+'"',)):
            for i,line in enumerate(body.splitlines(),start):
                if exact.search(line) and len(line)<=300:
                    found[path,i]=dict(path=path,start=i,end=i,text=line)
                if len(found)>3: return []
        return list(found.values())

    def search(self,query, *, semantic=True, gate=False):
        self.refresh()
        if gate:
            focused=self.symbol_context(query)
            if focused: return focused
        tokens=terms(query)
        if not tokens: return []
        match=' OR '.join('"'+token+'"' for token in tokens)
        lexical=[row for row, in self.db.execute('SELECT rowid FROM source WHERE source MATCH ? ORDER BY bm25(source,0,3,1,0,0) LIMIT 30',(match,))]
        if gate and semantic and lexical and not gate_prefers_hybrid(query):
            tokens=[word.lower() for word in WORD.findall(query) if '_' in word]
            best=self.db.execute('SELECT body FROM source WHERE rowid=?',(lexical[0],)).fetchone()[0].lower()
            # Use the model to skip vectors only for confirmed literal symbols.
            if tokens and all(re.search(r'(?<![a-z_0-9])'+re.escape(token)+r'(?![a-z_0-9])',best) for token in tokens):
                semantic=False
        vector=self.semantic(query) if semantic else []
        scores={}
        for ranked,weight in [(lexical,1.35),(vector,1.0)]:
            for rank,key in enumerate(ranked,1):
                scores[key]=scores.get(key,0)+weight/(30+rank)
        ranked=sorted(scores,key=scores.__getitem__,reverse=True)
        candidates=(self.db.execute('SELECT path,body,start,stop FROM source WHERE rowid=?',(key,)).fetchone() for key in ranked)
        hits=[]
        counts={}
        budget=3600
        for path,body,start,end in candidates:
            if counts.get(path,0)>=2: continue
            if any(h['path']==path and start<=h['end'] and end>=h['start'] for h in hits): continue
            # Keep line references accurate when clipping a long chunk.
            excerpt=[]
            available=min(1700,budget)
            body_lines=body.splitlines()
            pivot=max(range(len(body_lines)),key=lambda n:sum(t in body_lines[n].lower() for t in tokens)) if body_lines else 0
            first=max(0,pivot-6)
            for line in body_lines[first:]:
                if available<len(line)+1: break
                excerpt.append(line)
                available-=len(line)+1
            if not excerpt: continue
            quote='\n'.join(excerpt)
            hits.append(dict(path=path,start=start+first,end=start+first+len(excerpt)-1,text=quote))
            counts[path]=counts.get(path,0)+1
            budget-=len(quote)
            if len(hits)>=4 or budget<260: break
        return hits


@functools.lru_cache(maxsize=2)
def index(root):
    return SourceIndex(root)


def literal_lookup(prompt,hits):
    """Only return numeric source literals, never evaluate project expressions."""
    if len(hits)!=1 or hits[0]['start']!=hits[0]['end']: return
    query=re.fullmatch(r'(?i)return only the numeric value of `?([a-z_]\w*)`?[.?! ]*',prompt.strip())
    if not query: return
    assignment=re.fullmatch(r'''\s*(?:(?:const|let|var|final)\s+)?'''+re.escape(query[1])+r'''\s*=\s*(["']?)([+-]?\d+(?:\.\d+)?)\1\s*;?\s*''',hits[0]['text'])
    if assignment: return assignment[2]
