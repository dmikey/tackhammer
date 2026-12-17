"""Generate synthetic context contrasts. No user conversations or connection names."""
from pathlib import Path
import sys,csv
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'workbench'))
from mcp_intent import features
import json
families=json.loads((Path(sys.path[0])/'mcp-examples.json').read_text())
writer=csv.writer(sys.stdout,lineterminator='\n')
writer.writerow([*features('',0,0),'intent'])
for label,templates in families.items():
    for i,text in enumerate(templates):
        for j,(prefix,suffix,active,catalog) in enumerate([('','',1,0),('please ','',1,1),('so ',' right now',1,i%2),('','',0,0)]):
            phrase=prefix+text+suffix
            if j==2 and len(text)>8:phrase=phrase[:8]+phrase[9:]
            writer.writerow([*features(phrase,active,catalog).values(),label if active else 'other'])
