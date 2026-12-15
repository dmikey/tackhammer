from code_specialist import *
# A separate development set, with paraphrases and negative forms.
extra={
'>=':['The lower bound of {n} is inclusive.','Permit {n} or above.','Allow {n} plus.','Exclude anything below {n}.','Require a minimum of {n}.','Starting at {n}, all values are allowed.','Admit inputs of {n} or higher.'],
'<=':['The upper bound of {n} is inclusive.','Permit {n} or below.','The maximum is {n}.','Reject anything over {n}.','Up to {n} is fine.','Accept no higher than {n}.','Allow {n} or lower.'],
'>':['Allow larger than {n}.','Set an exclusive lower limit of {n}.','Exclude {n} and smaller inputs.','Accept values over {n}.','Permit greater than {n}, excluding equality.'],
'<':['Allow smaller than {n}.','Set an exclusive upper limit of {n}.','Exclude {n} and larger inputs.','Accept values below {n} only.','Must be lower than {n}.']}
for op,phrases in extra.items(): OPS[op].extend(phrases)
for name,hints in zip(ATTR,[['request verb','HTTP method','request method'],['status code','HTTP response code','HTTP status'],['request path','URL path component','path'],['hostname','server address','host address']]):
    ATTR[name].extend(f'{verb} the {hint} {term}.' for verb in ('Use','Fix','Record') for hint in hints for term in ('attribute','key'))
out=Path(__file__).resolve().parent/'lora-code-v2'
out.mkdir(exist_ok=True)
rng=random.Random(79)
for split,n,seed in [('train',960,773),('valid',50,119)]:
    rows=list(sample(seed,n))
    for row in rows:
        body=row['messages'][0]
        body['content']=body['content'].replace('legacy.',rng.choice(['old.','custom.','telemetry.','legacy.'])).replace('span.',rng.choice(['span.','request_span.','active.']))
    rng.shuffle(rows)
    (out/f'{split}.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in rows))
(out/'train.yaml').write_text((out.parent/'lora-code/train.yaml').read_text().replace('lora-code','lora-code-v2').replace('160','175'))
