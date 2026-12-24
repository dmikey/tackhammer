"""Fallback for single-collection views, with validated arithmetic actions."""
"""Compile a typed view against a fixed local collection interface."""
HEADER="""'use client'
import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { useRecords } from '../records'
export default function View(){
const { rows, add, update, remove } = useRecords()
"""

import json,re

def design(goal,style,engine,run,m,t,guide):
 system=guide+' You are the planner. Return only one compact JSON object, not TSX. Fields: title (short heading), noun (singular item), addLabel, initial (integer starting count), order (one of original, ascending, descending), summary (one of sum, length, none), unit (short count label), actions (array of objects with label and op). Available ops: increment, decrement, reset, delete. Include exactly the actions requested. Do not add editing. Infer starting count and sort order from the brief.'
 r=run.generate(m,t,[dict(role='system',content=system),dict(role='user',content=goal)],'stream',280,emit=file_stream('view-plan.json',t.decode))
 raw=engine.decoded(t.decode(r['ids']))

 spec=json.loads(raw[raw.index('{'):raw.rindex('}')+1])
 # Independent read of a single high-impact parameter. Never accept generated code here.
 question='What starting count should each newly added record have? Translate number words to digits. Return only the requested integer or ? if unspecified.'
 check=run.generate(m,t,[dict(role='system',content=question),dict(role='user',content=goal)],'stream',8)
 n=engine.decoded(t.decode(check['ids'])).strip()
 if re.fullmatch(r'\d{1,5}',n):spec['initial']=int(n)
 return spec

def compile_view(spec,style):
 ops={'increment':'update(row.id,row.count+1)','decrement':'update(row.id,Math.max(0,row.count-1))','reset':'update(row.id,initial)','delete':'remove(row.id)'}
 def text(x):
  if type(x)!=str or not 1<=len(x.strip())<=80:raise ValueError('Invalid copy')
  return json.dumps(x)
 def literal(x):return '{'+text(x)+'}'
 order={'original':'rows','descending':'[...rows].sort((a,b)=>b.count-a.count)','ascending':'[...rows].sort((a,b)=>a.count-b.count)'}[spec['order']]
 summary={'sum':'rows.reduce((n,r)=>n+r.count,0)','length':'rows.length','none':'null'}[spec['summary']]
 initial=spec['initial']
 if type(initial)!=int or not 0<=initial<=10000 or not 1<=len(spec['actions'])<=5:raise ValueError('Invalid collection')
 def count_unit(name,label):
  text(label)
  single=label
  if re.search(r'(?:xes|ches|shes|sses|zzes)$',label):single=label[:-2]
  elif re.search(r'[^aeiou]ies$',label):single=label[:-3]+'y'
  elif re.search(r'(?<![suio])s$',label):single=label[:-1]
  return '{'+name+'===1?'+text(single)+':'+text(label)+'}'
 text(spec['noun'])
 noun=re.sub(r'(?<=[a-z])(?=[A-Z])',' ',spec['noun']).replace('_',' ')
 noun=re.sub(r'(?i)\s+(card|component|row|record|widget)$','',noun)
 actions=''
 seen=set()
 for x in spec['actions']:
  op=x['op']
  if op in seen:raise ValueError('Repeated action')
  seen.add(op)
  label={'decrement':'Subtract one','reset':'Reset count','delete':'Delete'}.get(op,x['label'])
  if op=='increment' and label.lower() in ('add','increase'):label='Add one'
  actions+='<Button type="button" className="min-h-10" variant="outline" onClick={()=>'+ops[op]+'}>'+literal(label)+'</Button>'
 width,space,gap,title,height,radius=style['layout']
 return HEADER+f"""const [name,setName]=useState('')
const initial={initial}, summary={summary}
return <main className="min-h-screen font-sans px-5 py-12 sm:py-20" style={{{{background:'{style['paper']}',color:'{style['ink']}'}}}}>
 <section className="mx-auto grid" style={{{{maxWidth:{min(900,width)},gap:{gap}}}}}>
 <header className="border-t-4 pt-5" style={{{{borderColor:'{style['accent']}',paddingBottom:{space//2}}}}}>
 <h1 className="font-serif tracking-tight leading-tight" style={{{{fontSize:'clamp(30px,6vw,{title}px)'}}}}>{literal(spec['title'])}</h1>
 {{summary!==null && <p role="status" className="mt-3 text-lg tabular-nums">{{summary}} {count_unit('summary',spec['unit'] if spec['summary']=='sum' else 'items')}</p>}}
 </header>
 <form className="flex flex-wrap gap-3" onSubmit={{e=>{{e.preventDefault();if(name.trim()){{add(name.trim(),initial);setName('')}}}}}}>
 <label htmlFor="entry" className="basis-full font-semibold">{literal(noun)}</label>
 <Input id="entry" className="flex-1 min-w-40 bg-white text-black" style={{{{height:{height}}}}} maxLength={{160}} required value={{name}} onChange={{e=>setName(e.target.value)}}/>
 <Button type="submit" style={{{{height:{height},background:'{style['accent']}',color:'{style['onAccent']}'}}}}>{literal(spec['addLabel'])}</Button></form>
 <ul className="grid gap-3">{{{order}.map(row=><li key={{row.id}}><Card style={{{{borderRadius:{radius}}}}}><CardContent className="flex flex-wrap items-center gap-4">
 <strong className="grow wrap-anywhere">{{row.name}}</strong><span>{{row.count}} {count_unit('row.count',spec['unit'])}</span>
 <div className="flex flex-wrap gap-2">{actions}</div></CardContent></Card></li>)}}</ul>
 </section></main>
}}
"""

from telemetry import file_stream
from pathlib import Path
GUIDE='Generate a minimal, strictly typed React view with shadcn components and Tailwind utilities. Follow the supplied contracts for props and callbacks: pass exactly the required arguments in order, adapting event handlers when needed. Extract repeated markup only when it reduces code. Return only the necessary imports, types, and component code.'

def supports(goal):
    """Only offer this narrow renderer for a single counted collection."""
    text=goal.casefold()
    return bool(re.search(r'\bnext\.?js\b',text) and re.search(r'\bfastify\b',text)
                and re.search(r'\b(list|collection|tracker|board|inventory)\b',text)
                and re.search(r'\b(counts?|counter|votes?|voting|quantity|quantities|increment|score)\b',text)
                and not re.search(r'\b(sqlite|postgres\w*|database|accounts?|users?|auth\w*|login|deploy|port|docker|prisma|upload\w*|multiple|realtime|redis)\b',text))

def build(goal,engine,progress):
    import run,design_lora
    model,tok=engine.resident(False,coding=True)
    style=design_lora.select(engine,model,tok,goal)
    if not style:
        style=dict(paper='#f9fafb',ink='#172033',accent='#125c53',onAccent='#ffffff',layout=[760,40,20,48,44,12])
    progress('Planning the collection and checking its starting value')
    try:
        spec=design(goal,style,engine,run,model,tok,GUIDE)
        page=compile_view(spec,style)
    except (KeyError,ValueError,TypeError,IndexError) as exc:
        raise ValueError('The collection plan failed validation. Nothing was saved.') from exc
    files=json.loads(Path(__file__).with_suffix('.json').read_text())
    files['app/workspace/page.tsx']=page
    return {path:source.encode() for path,source in files.items()}
