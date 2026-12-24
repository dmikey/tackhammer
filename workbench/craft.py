"""Bounded, read-only evidence for design and implementation turns."""
from functools import lru_cache
import json
from pathlib import Path, PurePosixPath
import posixpath
import re


@lru_cache(maxsize=1)
def catalog():
    from vectors import encoder
    data = json.loads(Path(__file__).with_name('composition.json').read_text())
    model = encoder()
    vectors = model.encode([row['brief'] for row in data]) if model else None
    return data, model, vectors


def direction(text):
    """Choose at most one reference. The user owns the style and functionality."""
    try:
        rows, model, vectors = catalog()
        words = lambda t: set(re.findall(r'[a-z]{4,}',t.lower())) - set(
            'page website create design build html make responsive user with from that this through into'.split())
        query = words(text)
        scores = vectors @ model.encode([text[:600]])[0] if model else [0]*len(rows)
        rank = [(float(score)+.18*len(query & words(row['brief'])), i) for i,(score,row) in enumerate(zip(scores,rows))]
        score, i = max(rank)
        row = rows[i]
        if score < .65 or not query & words(row['brief']):
            return ''
        return ('Optional layout reference only. Adapt to the requested content, never copy unrelated features. '
                +row['composition']+' '+row['mobile']+' Write specific action labels like “'+row['copy']+'”.')
    except (OSError, ImportError, ValueError, KeyError, TypeError, RuntimeError):
        return ''


JS = {'.js','.ts','.jsx','.tsx','.mjs','.cjs'}
IMPORT = re.compile(r"""(?:\bfrom\s*|\bimport\s*(?:\(\s*)?|\brequire\(\s*)['"](\.{1,2}/[\w./-]+)['"]""")


def edges(path, source, indexed):
    """Resolve local imports only against the project's existing safe source index."""
    if PurePosixPath(path).suffix not in JS:
        return []
    found = []
    for hit in IMPORT.finditer(source[:32000]):
        key = posixpath.normpath(posixpath.join(posixpath.dirname(path),hit[1]))
        if key.startswith('../') or key.startswith('/'):
            continue
        options = [key] if key in indexed else [
            stem+ext for stem in (key,key+'/index') for ext in sorted(JS) if stem+ext in indexed]
        if len(options)==1 and options[0]!=path and options[0] not in found:
            found.append(options[0])
            if len(found)==8:break
    return found


def related(root, path, source):
    """Prefer exported contracts and one caller over arbitrary neighboring chunks."""
    if not root or PurePosixPath(path).suffix not in JS:
        return []
    from workspace import index, terms
    import subprocess
    try:
        project = index(str(Path(root).resolve()))
        project.refresh()
        found = []
        def remember(name, line, code):
            found.append(dict(path=name, start=line, text=code[:350]))
        for name in edges(path,source,project.files)[:2]:
            row = project.db.execute('SELECT body,start FROM source WHERE path=? ORDER BY start LIMIT 1',(name,)).fetchone()
            if not row:continue
            for i,line in enumerate(row[0].splitlines(),row[1]):
                if re.match(r'\s*(?:export\b|module\.exports|exports\.)',line):
                    remember(name,i,line)
                    break
        keys = terms(PurePosixPath(path).stem)
        if keys:
            for name, body, start in project.db.execute('SELECT path,body,start FROM source WHERE source MATCH ? LIMIT 48',('body:"'+keys[0]+'"',)):
                if name == path or name not in project.files:continue
                match = next(((i,line) for i,line in enumerate(body.splitlines(),start)
                              if path in edges(name,line,project.files)),None)
                if match:
                    remember(name,*match)
                    break
        return found
    except (OSError,ValueError,subprocess.SubprocessError):
        return []
