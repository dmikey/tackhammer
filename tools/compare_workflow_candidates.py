"""Independent two-turn screening. Never a release authorization."""
import json,os,sys
from pathlib import Path
from run_workflows import main

def heldout():
    controls=json.dumps([dict(id=10,role='textbox',label='Composer'),dict(id=4,role='input',label='Instrument')])
    return {
        '4b-tools':[
            ['List recent Git activity for pelican','','log'],
            ['Read the file named pelican','','read']],
        'web-form':[
            ['Enter "Bassoon" in Instrument',controls,dict(action='type',id=4,text='Bassoon')],
            ['Type "Britten" into Composer',controls,dict(action='type',id=10,text='Britten')]],
        'bot-route':[
            ['Move our recurring lighthouse inspection to Sunday evenings.','','plan'],
            ['Perform one inspection straight away using the current settings.','','run']],
        'plan-critic':[
            ['Archive the certificates','Determine which certificates expired','SCOPE'],
            ['Read expiration dates and verify which are before today','Determine which certificates expired','PASS']],
        'chat':[
            ['Say hello to Lena on her first day at Sandglass. Name her and the company.','', '+Lena;Sandglass'],
            ['Rewrite that as a thank-you. Include thanks and retain her name and company.','', '+Lena;Sandglass;thanks;!hello']],
        'creative-v1/medium':[
            ['Tell me the names of these colors.','Measured mean sRGB #FFFFFF and #000000. ','+black;white'],
            ['Name the new pair.','Measured mean sRGB #FFFFFF and #800080. ','+white;purple;!black']],
        'creative-v1/palette':[
            ['Identify both swatches by their usual names.','Measured mean sRGB #FFA500 and #FFC0CB. ','+orange;pink'],
            ['How would you name both swatches now?','Measured mean sRGB #FFA500 and #008080. ','+orange;teal;!pink']]
    }

if __name__=='__main__':
    root,dest=map(lambda p:Path(p).resolve(),sys.argv[1:3])
    tests=heldout()
    keys=sys.argv[3:] or list(tests)
    weights={}
    for key in keys:
        path=next(p/key for p in (dest,root) if (p/key/'candidate/adapters.safetensors').exists())
        inputs={m['content'].casefold().strip() for split in ('train','valid') for row in (path/(split+'.jsonl')).read_text().splitlines() for m in json.loads(row)['messages'] if m['role']=='user'}
        if any(any((source+task).casefold().strip() in prompt for prompt in inputs) for task,source,_ in tests[key]):
            raise ValueError('Overlapping input')
        weights[key]=str(path)
    suite=dest/('fresh-'+keys[0].replace('/','-')+'.json')
    with suite.open('x') as f:json.dump({k:tests[k] for k in keys},f)
    os.environ.update(TACKHAMMER_FRESH_SUITE=str(suite),TACKHAMMER_TRIAL_WEIGHTS=json.dumps(weights))
    main(root,keys)
