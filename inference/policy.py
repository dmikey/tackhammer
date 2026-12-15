"""Read-only interpreter for Impulse schema metadata, without executable model loads."""
from pathlib import Path
import json,math,struct
from inference.lookup import FEATURES

schema=json.loads(Path(__file__).with_name('impulse-schema.json').read_text())['value']
if schema['features']!=FEATURES or schema['policy']['type']!='regression_tree':
    raise ValueError('Unexpected scheduler schema')
tree=schema['policy']['tree']

def predict(features):
    if len(features)!=8 or not all(map(math.isfinite,features)):
        raise ValueError('Expected eight finite features')
    node=tree
    while 'feature' in node:
        x=features[FEATURES.index(node['feature'])]
        x=struct.unpack('f',struct.pack('f',x))[0]
        node=node['le' if x<=node['threshold'] else 'gt']
    return node['value']
