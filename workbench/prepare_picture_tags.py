"""Development only. Convert Makki2104/animetimm resnet18.dbv4-full (GPL-3.0)
revision b58bf63e828e8d795c0d5d3e4366b2eb27dc4ccf to a local FP16 model.
Run in the model directory with onnx and coremltools installed. No runtime downloads.
"""
from pathlib import Path
import csv, hashlib, json
import numpy as np
import onnx
import coremltools as ct
from coremltools.converters.mil import Builder as mb

if hashlib.sha256(Path('model.onnx').read_bytes()).hexdigest() != 'ce22f779ff544d077d7ee38a21466c6c8368f8da6af1b3fe0f56636bb02531a2':
    raise ValueError('Unexpected checkpoint')
labels = Path('selected_tags.csv').read_bytes()
if hashlib.sha1(b'blob %d\0'%len(labels)+labels).hexdigest() != '1c961979f8985e0ea3a4d9ff793c8287377f8745':
    raise ValueError('Unexpected tag order')
names = [row['name'] if row['category']=='0' else '' for row in csv.DictReader(labels.decode().splitlines())]
graph = onnx.load('model.onnx').graph
params = {w.name:onnx.numpy_helper.to_array(w) for w in graph.initializer}

@mb.program(input_specs=[mb.TensorSpec(shape=(1,3,384,384))],opset_version=ct.target.macOS14)
def network(picture):
    rgb = lambda data: np.array(data,dtype='float32').reshape(1,3,1,1)
    values = {'input':mb.real_div(x=mb.sub(x=picture,y=rgb([.485,.456,.406])),y=rgb([.229,.224,.225]))}
    for node in graph.node:
        x = values[node.input[0]]
        op = node.op_type
        attrs = {a.name:list(a.ints) for a in node.attribute}
        if op in ('Conv','Gemm'):
            weights = dict(weight=params[node.input[1]],bias=params[node.input[2]])
        if op in ('Conv','MaxPool'):
            spatial = dict(strides=attrs['strides'],pad_type='custom',pad=attrs['pads'])
        if op=='Conv': y=mb.conv(x=x,**weights,**spatial)
        elif op=='Relu': y=mb.relu(x=x)
        elif op=='MaxPool': y=mb.max_pool(x=x,kernel_sizes=attrs['kernel_shape'],**spatial)
        elif op=='Add': y=mb.add(x=x,y=values[node.input[1]])
        elif op=='GlobalAveragePool': y=mb.reduce_mean(x=x,axes=[2,3])
        elif op=='Flatten': y=x
        elif op=='Gemm': y=mb.linear(x=x,**weights)
        elif op=='Sigmoid': y=mb.sigmoid(x=x,name='scores')
        else: raise ValueError(op)
        values[node.output[0]]=y
    return y

model=ct.convert(network,minimum_deployment_target=ct.target.macOS14,inputs=[ct.ImageType(name='picture',shape=(1,3,384,384),scale=1/255)],skip_model_load=True)
model.user_defined_metadata['generalTags']=json.dumps(names)
model.license='GPL-3.0'
model.short_description='FP16 conversion of https://huggingface.co/Makki2104/animetimm/tree/b58bf63e828e8d795c0d5d3e4366b2eb27dc4ccf/resnet18.dbv4-full'
model.save('PictureTags.mlpackage')
print(model.get_spec().description.input[0],model.get_spec().description.output[0])
