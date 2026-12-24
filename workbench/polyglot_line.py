"""Single-line proposals for localized repairs. Always require normal patch review."""
from pathlib import Path
import re

LANGUAGES={'rs':'Rust','go':'Go','ts':'TypeScript','tsx':'TypeScript',
           'js':'JavaScript','mjs':'JavaScript','cjs':'JavaScript','jsx':'JavaScript','sol':'Solidity','py':'Python','java':'Java','c':'C','cpp':'C++','cc':'C++','cxx':'C++','cs':'C#',
           'swift':'Swift','kt':'Kotlin','kts':'Kotlin','h':'C','hpp':'C++',
           'ex':'Elixir','exs':'Elixir','rb':'Ruby','sql':'SQL','sh':'Shell','bash':'Shell',
           'vue':'Vue','svelte':'Svelte','html':'HTML','css':'CSS'}

def language_for(path):
    return LANGUAGES.get(Path(path).suffix.lower()[1:])

def prompt(language,goal,line):
    return f'{language} repair: {goal}\nReturn only one corrected line, no indentation.\n{line.strip()}'

# Accept exactly one operator substitution. Never trust regenerated identifiers,
# literals, delimiters, comments, or extra statements from the model.
TOKEN=re.compile(r'(?<![!<>=+*/%-])(?:[<>]=?|[+*/-])(?![!<>=+*/%-])')
def checked(before,after):
    a,b=list(TOKEN.finditer(before)),list(TOKEN.finditer(after))
    if len(a)!=1 or len(b)!=1 or a[0][0]==b[0][0]: return False
    if any(x in before for x in ('"', "'", chr(96), '//','/*','*/','->','=>')): return False
    if before[:a[0].start()].strip() in ('','return') or not before[a[0].end():].strip(): return False
    if not any(a[0][0] in group and b[0][0] in group for group in
               ({'>','>='},{'<','<='},{'+','-'},{'*','/'})): return False
    return before[:a[0].start()]+b[0][0]+before[a[0].end():]==after

def locate(source,goal,path):
    language=language_for(path)
    if not language or len(goal)>400 or '\n' in goal: return
    lines=source.splitlines(keepends=True)
    numbers=re.findall(r'(?i)\bline\s+#?(\d+)\b',goal)
    if numbers:
        if len(numbers)!=1 or len(numbers[0])>7: return
        index=int(numbers[0])-1
    else:
        quoted=re.findall(r'`([^`]+)`',goal)
        matches=[i for i,l in enumerate(lines) if l.strip() in quoted]
        if len(matches)!=1: return
        index=matches[0]
    if not 0<=index<len(lines): return
    line=lines[index].strip()
    if not line or len(line)>160 or len(TOKEN.findall(line))!=1: return
    if not re.match(r'^(?:return\s+|if\b|require\(|[a-zA-Z_]\w*\s+[+*/<>-])',line): return
    return language,lines,index,line

def available(home):
    return next((name for name in ('repair10','polyglot')
                 if (home/f'workbench/lora-{name}/adapter/adapters.safetensors').is_file()),None)

def propose(source,goal,path,loader,hint=""):
    target=locate(source,goal,path)
    if not target: return
    language,lines,i,line=target
    from run import generate
    import engine
    current=available(engine.HOME)=='repair10'
    if not current and language in ('Python','Java','C','C++','C#'): return
    model,tok=loader(True,adapter='repair10' if current else 'polyglot')
    row=generate(model,tok,prompt(language,goal+' '+hint if hint else goal,line),'stream',48)
    result=engine.decoded(tok.decode(row['ids'])).strip()
    if len(row['ids'])>=48 or not checked(line,result): return
    lines[i]=lines[i].replace(line,result,1)
    return ''.join(lines),row,'Qwen3 0.6B · '+language+' line repair'
