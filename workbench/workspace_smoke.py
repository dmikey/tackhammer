"""Exercise retrieval, scoped reads, Git observations and approved patch application."""
import json
from pathlib import Path
import subprocess
import tempfile
import time

from engine import change,handle
from workspace import SourceIndex,tools

with tempfile.TemporaryDirectory() as directory:
    root=Path(directory)
    def run(*args):
        return subprocess.run(['/usr/bin/git',*args],cwd=root,check=True,capture_output=True)
    run('init','-q')
    (root/'main.py').write_text('def calculate_invoice(total):\n    return total + 5\n')
    (root/'settings.py').write_text('currency_code = "CAD"\n')
    (root/'notes.md').write_text('# Studio\nThe invoice module computes totals.\n')
    (root/'.env').write_text('calculate_invoice = secret\n')
    (root/'hidden.py').symlink_to('/etc/passwd')
    run('add','main.py','settings.py','notes.md')
    run('-c','user.name=Studio Test','-c','user.email=studio@example.invalid','commit','-qm','fixture')
    search=SourceIndex(root)
    measured=[]
    for query,path in [('Where is calculate_invoice implemented?','main.py'),
                       ('currency_code','settings.py'),('Which module computes totals?','notes.md')]:
        start=time.perf_counter()
        hits=search.search(query)
        measured.append(round((time.perf_counter()-start)*1000,3))
        assert hits[0]['path']==path,hits
        assert all(h['start']<=h['end'] for h in hits)
    assert 'currency_code' in tools(root,'/read settings.py')
    assert tools(root,'/read settings.py:1')=='1: currency_code = "CAD"'
    assert 'settings.py' in tools(root,'/files settings')
    assert 'fixture' in tools(root,'/log')
    assert 'No staged' in tools(root,'/diff')
    for path in ('../settings.py','.env','hidden.py','/etc/passwd'):
        response=handle(dict(root=directory,operation='chat',instruction='/read '+path,mode='Automatic'))
        assert response.get('error'),response
    report=handle(dict(root=directory,operation='chat',instruction='What model are you?',mode='4B local'))
    assert 'Qwen3 4B' in report['answer'],report
    prepared=change(directory,'main.py','','Literal','total + 5','total + 7')
    request=dict(operation='apply',root=directory,relative='main.py',instruction=prepared['candidate'],
                 reviewed_patch=prepared['patch'],source_hash=prepared['source_hash'])
    altered=dict(request,reviewed_patch=request['reviewed_patch']+'\n')
    assert handle(altered).get('error')
    assert not handle(dict(request)).get('error')
    assert 'total + 7' in tools(root,'/diff')
    assert ' M main.py' in tools(root,'/status')
    assert handle(dict(request)).get('error')
    time.sleep(1.05)
    hits=search.search('total + 7 calculate_invoice')
    assert 'total + 7' in hits[0]['text']
    print(json.dumps(dict(rag_top1=3,rag_queries=3,local_retrieval_ms=measured,git_apply=True,
              stale_preview_rejected=True,read_scope_checked=True)))

from vectors import encoder
if encoder() is not None:
    with tempfile.TemporaryDirectory() as directory:
        root=Path(directory)
        subprocess.run(['/usr/bin/git','init','-q'],cwd=root,check=True)
        documents={
            'durability.md':'Persistent storage stores save files on disk across reboots. Backups retain snapshots.',
            'security.md':'Passwords authentication account sign-in authorization credentials.',
            'drawing.md':'Texture renderer canvas glyph pixels and colors.',
        }
        for name,contents in documents.items():
            (root/name).write_text(contents)
        search=SourceIndex(root)
        for query,name in [('Which component survives a restart?','durability.md'),
                           ('Where are login secrets handled?','security.md'),
                           ('What paints the graphics?','drawing.md')]:
            assert not search.search(query,semantic=False),query
            hits=search.search(query)
            assert hits and hits[0]['path']==name,hits
        print('Three semantic-only queries retrieved the expected file.')

with tempfile.TemporaryDirectory() as directory:
    root=Path(directory).resolve()
    (root/'src').mkdir()
    (root/'src'/'prices.py').write_text('def price_adjustment(): return 3')
    (root/'node_modules').mkdir()
    (root/'node_modules'/'noise.py').write_text('price_adjustment')
    (root/'outside.py').symlink_to('/etc/hosts')
    assert tools(root,'/files')=='src/prices.py'
    assert SourceIndex(root).search('price_adjustment')[0]['path']=='src/prices.py'
    print('Plain folder source listing and retrieval passed.')

from workspace import literal_lookup
lookup='Return only the numeric value of itemID.'
hit=dict(start=4,end=4,text='const itemID = "028";')
assert literal_lookup(lookup,[hit])=='028'
assert not literal_lookup(lookup,[hit,hit])
assert not literal_lookup(lookup,[dict(hit,text='itemID = 10 * 12')])
assert not literal_lookup(lookup,[dict(hit,text='itemID_else = 55')])
