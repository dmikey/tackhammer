"""Small synthetic operator classification set. No benchmark text or solutions."""
from pathlib import Path
import random,json
families={
'copy':['reuses mutable state','aliases the same object','previous results change when iterating','generator returns one shared dictionary','modifying a result corrupts prior values','all yielded lists end up identical','recycling the output buffer','mutates caller data','returns references instead of copies'],
'bounds':['IndexError on rectangular inputs','reads past the end','out of bounds for short arrays','fails indexing narrow data','subscript out of range','loop exceeds available width','raises index error','crashes for asymmetric shapes','bad offsets in rows'],
'order':['outputs are unordered','ordering varies between runs','unstable result order','gives inconsistent ordering','random iteration order','output list is nondeterministic','should sort the result','returns shuffled results','deterministic sorting requested'],
'unique':['values appear twice','returns duplicated items','need distinct elements','repeated keys should occur once','does not deduplicate','redundant entries','duplicates in result','repetition is unexpected','contains duplicate entries'],
'total':['uses the largest item instead of the sum','should accumulate all degrees','counts only the maximum','wrong sum','individual weights instead of total weight','does not combine all terms','need total not max','expected cumulative weight','sums required'],
'empty':['IndexError on empty input','cannot handle empty arrays','fails with zero items','crashes on empty list','missing empty case','no input provided','needs guard for empty sequence','fails if nothing is passed','zero length collection'],
'boundary':['off by one','missing final element','upper bound should be inclusive','last index ignored','excludes endpoint','limit too strict','include equality','final entry skipped','must include stop value'],
'fallback':['incorrect rendering','unknown type conversion','wrong output','does not work correctly','fails with nested expressions','unexpected mathematical result','should support new parameter','raises a TypeError','unsupported operation','inconsistent formatting','fails for symbolic inputs','wrong definition of matching nodes','bug in parser','missing property','cannot simplify expression']}
def prompt(title):
    return 'Choose one Python repair operation: '+', '.join(families)+'. If unsure use fallback. Output one word.\n'+title
def build():
    folder=Path(__file__).resolve().parents[1]/'lora-repair'
    folder.mkdir(exist_ok=True)
    rng=random.Random(7021)
    for split,names in [('train',['stream','get_items','compute','Array.rows','widgets','get_nodes']),('valid',['fn'])]:
        examples=[]
        for label,phrases in families.items():
            for phrase in (phrases[:-1] if split=='train' else phrases[-1:]):
                for name in names:
                    task=rng.choice([name+'() '+phrase,phrase+' in '+name, name+': '+phrase,phrase])
                    examples.append(dict(messages=[dict(role='user',content=prompt(task)),dict(role='assistant',content=label)]))
        rng.shuffle(examples)
        (folder/(split+'.jsonl')).write_text(''.join(json.dumps(r)+'\n' for r in examples))
    config=(folder.parent/'lora-tools-v2/train.yaml').read_text().replace('lora-tools-v2','lora-repair').replace('126','145').replace('224','128')
    (folder/'train.yaml').write_text(config)
if __name__=='__main__':build()
