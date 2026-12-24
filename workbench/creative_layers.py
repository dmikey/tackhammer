"""Reviewed Qwen3 and Qwen3.5 routes. Weights live in the packaged runtime, never the project."""
from functools import lru_cache
import json
from pathlib import Path
import re

@lru_cache(maxsize=1)
def manifest():
    return json.loads(Path(__file__).with_name('creative-v1.json').read_text())


def choose(small,domains,request,hits):
    if (not request.get('creative_enabled',True) or hits or request.get('handoffs')
            or request.get('pdf_pages') is not None or request.get('_media_context')
            or request.get('spoken_style') or request.get('instruction','').startswith(('/','$','@'))):
        return None
    if request.get('image_notes'):
        if small and request['image_notes'].startswith('Measured mean sRGB') and re.search(
                r'(?i)\b(?:palette|colou?rs?|hues?|sRGB|hex|tones?|contrast)\b',request['instruction']):
            return 'palette'
        return None
    if set(domains)-{'dialogue','humor','writing'}:
        return None
    if not domains or domains[0] in {'dialogue','humor'} or not small:
        return 'voice'


def parts(home,base,small,kind,verify):
    if (small,kind) not in ((True,'palette'),(True,'voice'),(False,'voice'),(True,'lite')):
        raise ValueError('Incompatible creative layer')
    def check(p,expected):
        st=p.stat()
        identity=(st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns)
        if p.is_symlink() or not verify(p,expected,identity):
            raise ValueError('Creative layer identity mismatch')
    result=[]
    voices={'lite':('lite',.55),'voice':('conversation',.65) if small else ('heavy',1.)}
    recipe=[('palette',.75),('medium',.25)] if kind=='palette' else [voices[kind]]
    for name,weight in recipe:
        folder=home/'creative-v1'/name
        proof=manifest()[name]
        check(base/'model.safetensors',proof['base'])
        for f in ('adapter_config.json','adapters.safetensors'):
            check(folder/f,proof[f])
        result.append((folder,weight))
    return result
