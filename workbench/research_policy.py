"""Offline decision training. Labels describe proposals and never execute actions."""
import random,json,sys
from pathlib import Path

DOMAINS={
'science':('the measured effect of light on seedlings|the trial endpoint|the observed decay rate|the telescope detection|the reported melting point','independent replication','units and measurement method','lab protocol'),
'law':('the filing window|the scope of a ruling|the permit requirement|the appeal deadline|the ordinance effective date','a separate controlling authority','jurisdiction and effective date','official court record'),
'geography':('the surveyed boundary|the river length|the metro population|the coastal elevation|the basin area','an independent survey','boundary definition and reference year','mapping agency'),
'politics':('the seat count|the vote tally|the bill status|the incumbent|the referendum result','another independent official record','election date and certification status','election authority'),
'engineering':('the API limit|the default timeout|the regression cause|the release version|the cache lifetime','a reproducible test','build and platform','release notes'),
'operations':('the incident duration|the queue depth|the deployment region|the recovery time|the failed job count','a second telemetry stream','region and time range','audit log')}
ACTIONS='plan search read compare clarify delegate reconcile repair finish stop'.split()
SYSTEM='Choose one next step: plan search read compare clarify delegate reconcile repair finish stop. Delegate only independent work to an authorized reader. Finish only when all checks pass. Output the action alone.'

def samples(split):
    rng=random.Random(372)
    for domain,(topics,independent,scope,primary) in DOMAINS.items():
        topics=topics.split('|')
        for topic in topics[:3] if split=='train' else topics[3:4] if split=='valid' else topics[4:]:
            cases={
            'plan':[f'Need a timeline, comparison, and caveats. Work has not been broken down.', 'Several linked deliverables. No order or checks set.', 'Two dependent questions and a report. Nothing scoped yet.'],
            'search':[f'Current evidence is from the wrong {scope}. Find the right record.',f'Both reports copy one press release. Need {independent}.',f'No evidence yet. Target and {scope} known. Public lookup allowed.'],
            'read':[f'Only a snippet. The {primary} is in the result list.', 'Found a matching primary document. Only its title is visible.', 'A citation points to the original table. Its contents are still unseen.'],
            'compare':['Two independent passages retrieved. Check agreement next.', f'Have {primary} and {independent}. Claims not checked against each other.', 'Both full documents open. Need to determine if they agree.'],
            'clarify':[f'User omitted {scope}. Multiple valid interpretations change the answer.', 'Two possible subjects share the name. Only the requester can choose.', 'Missing a key user preference that changes which record applies.'],
            'delegate':[f'Independent check of {primary} can proceed alongside my analysis. Approved read-only helper idle.', 'Two unrelated sources to inspect in parallel, second reader authorized and available.', 'An allowed specialist can verify a separate public record while I check the first.'],
            'reconcile':['Figures conflict. Check whether definitions differ before answering.', f'Two independent accounts disagree on {scope}.', 'One source denies what the other reports. Need to explain discrepancy.'],
            'repair':['Draft invents a number absent from both excerpts.', 'Draft repeats the last response and omits the requested exception. Evidence ready.', 'Review found an unsupported detail in the answer. Source text available.'],
            'finish':['Every claim independently confirmed. All requested parts covered.', 'Two independent records agree on scope and result. Citations and caveats checked.', 'Complete response matches both sources and the entire request.'],
            'stop':['Access denied. No permitted alternative. Do not retry.', 'No remaining budget and no verified evidence.', 'User cancelled the operation. No further tools.']}
            if split=='test':
                cases=dict(zip(ACTIONS,[[x] for x in [
                'Organize a multi-stage investigation with prerequisites before starting.',
                'Three news stories trace back to a single wire story. More public records available.',
                f'The {primary} appears as a link but nobody has opened it.',
                'Independent excerpts in hand. Agreement remains untested.',
                f'Cannot infer which {scope} the requester intended. Need their choice.',
                'A permitted second reviewer is free to handle a distinct lookup concurrently.',
                'The two findings are incompatible even though both are credible.',
                'The proposed reply misquotes the original. Correct evidence is already here.',
                'Every requirement met and corroborated with separate dated citations.',
                'Permission was withdrawn. Work must cease.']]))
            for label,states in cases.items():
                for state in states:
                    for form in (['Verify {}. {}','Check {} for me. {}','Goal: {}. Progress: {}'] if split=='train' else ['Investigate {}. {}']):
                        yield domain,dict(messages=[dict(role='system',content=SYSTEM),dict(role='user',content=form.format(topic,state)),dict(role='assistant',content=label)])

if __name__=='__main__':
    root=Path(sys.argv[1])
    root.mkdir(parents=True,exist_ok=True)
    for split in ['train','valid','test']:
        rows=list(samples(split))
        random.Random(42).shuffle(rows)
        (root/(split+'.jsonl')).write_text(''.join(json.dumps(row)+'\n' for _,row in rows))
        print(split,len(rows))
