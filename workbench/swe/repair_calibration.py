"""Independent paired reports for distinguishing an actionable boundary from a guess."""
from repair_lessons import examples as rehearsal

_CASES = {
    'train': [
        ('rename', 'Equal old and new paths must leave the file untouched.', 'move(old, new) still opens the file when old == new.', 'The logs contain one path but omit the destination.'),
        ('upload', 'Zero length chunks are allowed and must be ignored.', 'A zero length chunk enters decode and throws EOFError.', 'The client sent a chunk. Neither the size nor the error was captured.'),
        ('billing', 'An absent coupon means full price.', 'With coupon=None the expression coupon.rate fails before checkout.', 'The receipt has no discount. Coupon state and expected total are unknown.'),
        ('merge', 'Repeated revisions should cause no writes.', 'The writer executes even when current.version == incoming.version.', 'Both versions were redacted so we cannot reproduce the report.'),
        ('pagination', 'Empty pages should end traversal.', 'rows[0] raises IndexError on the final empty page.', 'One user saw a blank screen but we have no page contents or trace.'),
    ],
    'dev': [('retry','Stop retries at the configured limit.', 'tries == limit still starts a request.', 'A timeout was reported without an attempt count.')],
    'test': [
        ('backup','Identical snapshots should not trigger replication.', 'When both hashes match, sync still sends a packet.', 'Two packets were observed. The hashes were not recorded.'),
        ('caption','Missing captions should render as blank.', 'caption.strip() throws on a null caption.', 'One screenshot is blank. Neither the input nor a traceback is available.'),
        ('queue','An empty batch must leave the cursor unchanged.', 'The cursor advances by one for an empty batch.', 'There is a missing record but no trace of the cursor or batch.'),
        ('import','Skip entries with no timestamp.', 'Parsing a missing timestamp raises TypeError before filtering.', 'A customer suspects a bad timestamp. No example has been supplied.'),
    ]
}

def examples(split):
    rows=[]
    variants={'train':['cache','worker','proxy','reader','view','job','service','queue'],
              'dev':['dispatcher','scheduler'], 'test':['handler','driver','gateway','monitor','daemon']}
    for task,contract,trace,unknown in _CASES[split]:
        for component in variants[split]:
            for label,observation in [('guard',trace),('abstain',unknown)]:
                rows.append((label,f'Issue: {task} in the {component}. {contract}\nAttempt: Changed logging in the {component}.\nEvidence: {observation}'))
    return rows if split=='test' else rows+rehearsal(split)
