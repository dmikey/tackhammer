"""Edit one notebook source field without rewriting other cells or outputs."""
import ast
import json
import re

DECODER=json.JSONDecoder()
SELECTOR=re.compile(r'(.+\.ipynb)#cell=([1-9][0-9]*)$',re.I)

def split_path(relative):
    match=SELECTOR.fullmatch(relative)
    return (match[1],int(match[2])-1) if match else (relative,None)

def whitespace(text,index):
    while index<len(text) and text[index].isspace():
        index+=1
    return index

def members(text,index,opening):
    index=whitespace(text,index)
    if text[index]!=opening: raise ValueError('Unexpected notebook JSON structure.')
    index=whitespace(text,index+1)
    while index<len(text) and text[index] not in ']}':
        key=None
        if opening=='{':
            key,index=DECODER.raw_decode(text,index)
            index=whitespace(text,index)
            if text[index]!=':': raise ValueError('Malformed notebook field.')
            index=whitespace(text,index+1)
        value,stop=DECODER.raw_decode(text,index)
        yield key,index,stop,value
        index=whitespace(text,stop)
        if text[index]!=',': break
        index=whitespace(text,index+1)

def cell_source(text,cell):
    notebook=json.loads(text)
    if notebook.get('nbformat')!=4:
        raise ValueError('Notebook editing supports nbformat 4.')
    collection=next((field for field in members(text,0,'{') if field[0]=='cells'),None)
    if collection is None: raise ValueError('Notebook has no cells.')
    for i,(_,begin,_,data) in enumerate(members(text,collection[1],'[')):
        if i!=cell: continue
        source=next((part for part in members(text,begin,'{') if part[0]=='source'),None)
        if source is None: raise ValueError('Notebook cell has no source.')
        return source,data
    raise ValueError('That cell does not exist. Cell numbers start at 1.')

def read_cell(text,cell):
    (_,_,_,value),data=cell_source(text,cell)
    return ''.join(value) if isinstance(value,list) else value,data.get('cell_type')

def replace_cell(text,cell,updated):
    (_,start,end,value),data=cell_source(text,cell)
    if data.get('cell_type')=='code':
        try: ast.parse(updated)
        except SyntaxError as error:
            raise ValueError('The proposed Python cell has invalid syntax. Cells using IPython magics may need a manual edit.') from error
    encoded=json.dumps(updated.splitlines(keepends=True) if isinstance(value,list) else updated,ensure_ascii=False)
    return text[:start]+encoded+text[end:]
