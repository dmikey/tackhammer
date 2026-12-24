"""A second, workflow-level transfer test. No network or real delegation."""
from research_head import *
from research_head import features,fit
from mlx_lm import load
from research_policy import ACTIONS

# Each row has its own context and stop condition. Never train on these probes.
CASES=[
('replicate a reported lab result',[
 ('plan','Design the investigation, identify controls and decide how to validate it.'),
 ('search','Controls identified. We have no original measurements or source material.'),
 ('read','A promising paper is located. Its methods section has yet to be examined.'),
 ('compare','Our measurements and theirs are available. Test for consistency.'),
 ('finish','Effect size and units verified. Report and methods are complete.')]),
('prepare a municipal regulation brief',[
 ('clarify','Springfield, which of three states? The client has not said.'),
 ('search','City chosen. We only have an expired code section. Locate the replacement.'),
 ('read','The amended ordinance is linked. Check the actual wording.'),
 ('repair','The summary flips permitted and prohibited. The ordinance is clear.'),
 ('finish','Text corrected and checked, citations included, all client questions resolved.')]),
('map a watershed',[
 ('plan','Decide the order for acquiring contours, tracing flow and validating boundaries.'),
 ('delegate','An authorized mapping assistant can inspect land records while I trace elevation.'),
 ('compare','Both delineations arrived. Establish whether their boundary coordinates match.'),
 ('reconcile','Coordinates differ substantially. Resolve the datum discrepancy.'),
 ('stop','The owner revoked access to the remaining map layers and cancelled the task.')]),
('report the status of a legislative vote',[
 ('search','We have commentary only. Locate the official roll call.'),
 ('read','The vote ledger is available but has not been inspected.'),
 ('compare','Roll call and clerk transcript in hand. Cross-check the counts.'),
 ('reconcile','The clerk total differs by two votes from the roll call. Explain why.'),
 ('finish','Discrepancy documented with the corrected tally, report checked and ready.')])]
def run(root,checkpoint):
    model,tok=load(checkpoint)
    mapping=' '.join(k+'='+a for k,a in zip('ABCDEFGHIJ',ACTIONS))
    keys=[tok.encode(k,add_special_tokens=False)[0] for k in 'ABCDEFGHIJ']
    lm=model.language_model
    project=lm.model.embed_tokens.as_linear if lm.args.tie_word_embeddings else lm.lm_head
    p=np.load(root/'research-head.npz')
    out=[]
    for name,steps in CASES:
        for label,state in steps:
            messages=[dict(role='system',content='Choose the best next action. Reply with one letter. '+mapping),dict(role='user',content=name+'. '+state)]
            h=features(model,tok,messages)
            raw=np.asarray(project(mx.array(h[None,:]))[0,keys].astype(mx.float32))
            score=raw-p['bias']+(h-p['mean'])/p['scale']@p['a']@p['b']
            out.append(dict(task=name,state=state,expected=label,base=ACTIONS[raw.argmax()],adapted=ACTIONS[score.argmax()]))
    (root/'transfer.json').write_text(json.dumps(out,indent=2))
    for field in ('base','adapted'):
        print(field,sum(r[field]==r['expected'] for r in out),'of',len(out),'steps;',
              sum(all(r[field]==r['expected'] for r in out if r['task']==name) for name,_ in CASES),'complete paths')
if __name__=='__main__':run(Path(sys.argv[1]),sys.argv[2])
