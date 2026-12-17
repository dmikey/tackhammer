"""Store verified repair summaries and a rejection index. Never ingest test text."""
from pathlib import Path
import sys
from lite300 import sha,read
from adaptive_swe.routing import Memory


def ingest(folder):
    memory=Memory(folder.parent)
    batch=folder/'batch.json'
    checksum=sha(batch)
    if read(folder/'seal.json')['batch']!=checksum:
        raise ValueError('Invalid seal')
    for row in read(batch)['rows']:
        if not row['patch']: continue
        result=read(folder/(row['id']+'.json'))
        if result['batch']!=checksum or result['id']!=row['id']:
            raise ValueError('Unmatched receipt')
        base,after=result['base'],result['receipt']
        if not base.get('baseline') or result['status'] not in ('verified','failed'):continue
        if result['status']=='verified':
            if not (after.get('resolved') and after.get('status')==0 and
                    after.get('regression')==0 and not after.get('missing')):
                raise ValueError('Incomplete verification')
        elif after.get('resolved'):
            # Unclean environment. Do not teach the router a false negative.
            continue
        memory.remember(row['meta']['role'],row['meta']['reason'],row['patch'],result['status'])


if __name__=='__main__':
    for path in sys.argv[1:]:ingest(Path(path))
