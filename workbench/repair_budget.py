"""Cheap initial search, stronger evidence required for extra decoding."""
import re

def strength(features):
    if features.get('qualified') or (features.get('trace') and features.get('frame')):
        return 2
    return int(bool(features.get('call') or features.get('title_name')))

def local_strength(path, source, issue, start):
    """Apply the same gates to an already selected app excerpt."""
    title=issue.splitlines()[0] if issue else ''
    trace=path.split('/')[-1] in issue
    names=re.findall(r'(?m)^\s*(?:async )?(?:def|class)\s+(\w+)',
                     '\n'.join(source.splitlines()[max(0,start-10):start+20]))
    best=0
    for name in names:
        ident=r'\b'+re.escape(name)+r'\b'
        best=max(best,strength(dict(trace=trace,frame=re.search(r'\bin '+ident,issue),
            qualified=re.search(r'\w+\.'+ident+r'\s*\(',issue),
            title_name=re.search(ident,title),call=re.search(ident+r'\s*\(',title))))
    return best

def configure(policy,level):
    policy.evidence_level=level
    policy.allow_replan=False
    policy.experimental_recovery=True

def test_rejection(meta):
    return any(s in meta.get('failure','') for s in
               ('Tests failed.', 'Issue example still fails', 'Checkout test failed', 'Identical patch already failed.'))

def spend_retry(meta,level):
    return (meta['status']=='Stalled' and meta['attempts']<6 and
            (test_rejection(meta) or (level>=2 and meta.get('seconds',0)<12)))
