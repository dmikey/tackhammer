"""Measure lexical versus vector retrieval on symbol and paraphrase queries."""
import csv
import json
from pathlib import Path
import subprocess
import tempfile
from time import perf_counter

from workspace import SourceIndex,terms

HERE=Path(__file__).resolve().parent
CATALOG=[
 ('durability','persist_state','Persistent storage stores save files on disk across reboots. Backups retain snapshots.','Which component survives a restart?','What survives restarting the application?'),
 ('security','authorize_account','Passwords authentication account sign-in authorization credentials.','Where are login secrets handled?','Which subsystem manages account access?'),
 ('drawing','paint_texture','Texture renderer canvas glyph pixels and colors.','What paints the graphics?','Which component draws graphics to the screen?'),
 ('clock','decay_queue','Queue expiration timeout TTL deadlines age seconds milliseconds.','What removes stale jobs?','Where is the age limit applied?'),
 ('transport','negotiate_socket','Network socket handshake transport packets connection endpoint.','Who establishes the connection?','What handles initial network connections?'),
 ('transform','transform_invoice','Billing invoice money prices tax totals rates invoice amount.','How much is each purchase charged?','Which area sums the cost of an order?'),
 ('lookup','find_customer','Database customer query filter index record identifier.','Which function looks up a client?','Where do we retrieve a client record?'),
 ('archive','compress_blob','Compression archive deflate shrink files packed zip.','Which feature makes downloads smaller?','Where are files packed to save space?'),
]
def run():
    points=[]
    with tempfile.TemporaryDirectory() as directory:
        root=Path(directory)
        subprocess.run(['/usr/bin/git','init','-q'],cwd=root,check=True)
        for name,symbol,text,_,_ in CATALOG:
            (root/(name+'.py')).write_text(f'# {text}\ndef {symbol}():\n    pass\n')
        index=SourceIndex(root)
        index.search('persistent storage') # Exclude initial embedding and filesystem warmup.
        for position,(name,symbol,_,question,alternate) in enumerate(CATALOG):
            for query in (symbol,f'find {symbol}',f'where is {symbol} implemented?',question,alternate):
                values={}
                for key,hybrid in [('lexical',False),('hybrid',True)]:
                    start=perf_counter()
                    hits=index.search(query,semantic=hybrid)
                    values[key+'_ms']=round((perf_counter()-start)*1000,4)
                    values[key]=int(bool(hits and hits[0]['path']==name+'.py'))
                points.append(dict(group=position,words=len(terms(query)),identifier=int('_' in query),
                                   question=int(query.endswith('?')),chars=len(query),
                                   **values))
    with (HERE/'context-results.json').open('w') as output: json.dump(points,output,indent=2)
    training=[{k:r[k] for k in ('words','identifier','question','chars')} |
              {'gain':r['hybrid']-r['lexical']} for r in points if r['group']<6]
    with (HERE/'context-training.csv').open('w') as output:
        w=csv.DictWriter(output,fieldnames=list(training[0]))
        w.writeheader()
        w.writerows(training)
    for split in ('training','holdout'):
        data=[r for r in points if (r['group']<6)==(split=='training')]
        print(split,{key:sum(r[key] for r in data) for key in ('lexical','hybrid')},len(data))

if __name__=='__main__':
    run()
