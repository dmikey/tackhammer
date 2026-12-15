import json
from inference.collect import load,mx
from run import generate
from inference.metal_attention import enable
from inference.adapter_bank import AdapterBank
from inference.metal_next_prefix import ReuseStream
model,tok=load('model-fast')
bank=AdapterBank(model)
for adapter in [None,'exact-edit/adapter','workbench/lora-chat/adapter','workbench/lora-tools-v2/adapter']:
    bank.select(adapter)
    prompts=['\n'.join(f'item_{i} = {i*7}' for i in range(32))+'\n'+q for q in [
        'Change item_5 to 6. Output the first ten lines only.',
        'Write a Python test for the relationship between these numbers.',
        'What is the sum of the first three values?',
        'Create a JSON sample of four elements.']]
    for active in (False,True):
        enable(model,active)
        stream=ReuseStream(64*1024**2)
        for i,prompt in enumerate(prompts):
            row=generate(model,tok,prompt,'stream',40,prefix_stream=stream,prefix_revision=adapter)
            print(json.dumps(dict(adapter=adapter,direct=active,key=i,**row)),flush=True)
