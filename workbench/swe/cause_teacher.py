"""Contrast local entry conditions and defective downstream helpers."""
from random import Random

def contrast():
    rows=[]
    for field, send, helper, invalid, expected in [
        ('duration','play','seconds','0','skip playback'),
        ('memo','save','sanitize','None','keep the old value'),
        ('amount','credit','normalize','0','leave balance unchanged'),
        ('keys','search','parse','[]','return no matches'),
        ('items','pack','chunk','[]','return no parcels'),
        ('path','visit','canonicalize',"''",'stay in the current directory'),
        ('pages','print_job','paginate','[]','print nothing'),
        ('scale','resize','ratio','0','return original dimensions'),
    ]:
        prefix=f'Issue: {send} must {expected} for {field}={invalid}.\nAttempt: Traced {send} into {helper}.\nEvidence: '
        for label, observation in [
            ('guard', f'{helper} requires nonempty input. {send} wrongly invokes it even when {field} is {invalid}.'),
            ('callee',f'{send} passes the value intact. The documented {helper} accepts {invalid}. A direct call to {helper}({invalid}) alone fails.'),
            ('abstain',f'No captured {field} value or actual return. It is unclear whether {helper} ran.'),
            ('siblings',f'Both versions accept {invalid}. Batch and interactive flows disagree on whether to pass {field} to {helper}.'),
            ('protocol',f'The custom object inherits an incompatible __bool__ from its parent. It must override the truth protocol before {send} can interpret it.'),
        ]:
            rows.append((label,prefix+observation))
    Random(128).shuffle(rows)
    return rows
