"""Bounded local diagrams. Only label data crosses the markup boundary."""
from html import escape
from math import cos,sin,pi
import json,re
from diagram_router import predict

CHARTS={'line','bars','pie'}
KINDS={'flow','tree','cycle','timeline','sequence','state','keyboard'}|CHARTS
COLORS=['#175B75','#087F74','#D76B3B','#5C59B5','#BB4258','#46813D','#A06412','#577690']

def validate(kind,items):
    if kind not in KINDS or not isinstance(items,list) or not 2<=len(items)<=8:
        raise ValueError('Use two to eight entries')
    def label(v):
        if not isinstance(v,str) or not re.fullmatch(r"[\w .,+/#()'&♭♯-]{1,24}",v) or not v.strip():
            raise ValueError('Use short labels')
    for item in items:
        if kind in CHARTS:
            if not isinstance(item,list) or len(item)!=2 or type(item[1]) not in (int,float) or not 0<=item[1]<=1e9:
                raise ValueError('Expected a label and nonnegative value')
            label(item[0])
        else:
            label(item)
    if kind in CHARTS and not any(v for _,v in items):
        raise ValueError('No positive values')

def mermaid(kind,items):
    validate(kind,items)
    def safe(s):
        return ''.join(c if c.isalnum() or c in ' _-.' else f'#{ord(c)};' for c in s)
    if kind in CHARTS:
        if kind=='pie':
            return 'pie showData\n'+'\n'.join(f'  "{safe(k)}" : {v}' for k,v in items)
        labels=', '.join('"'+safe(k)+'"' for k,v in items)
        values=', '.join(str(v) for k,v in items)
        return 'xychart-beta\n  x-axis ['+labels+']\n  '+('bar' if kind=='bars' else 'line')+' ['+values+']'
    names=list(map(safe,items))
    if kind=='sequence':
        actors={v:f'P{i}' for i,v in enumerate(dict.fromkeys(names))}
        return '\n'.join(['sequenceDiagram']+[f'  participant {i} as {v}' for v,i in actors.items()]+[f'  {actors[a]}->>{actors[b]}: {n}' for n,(a,b) in enumerate(zip(names,names[1:]),1)])
    if kind=='timeline':
        return 'timeline\n'+'\n'.join(f'  {i} : {v}' for i,v in enumerate(names,1))
    state=kind=='state'
    lines=['stateDiagram-v2' if state else 'flowchart TD']
    for i,v in enumerate(names):
        lines.append(f'  state "{v}" as N{i}' if state else f'  N{i}["{v}"]')
        if i: lines.append(f'  N{0 if kind=="tree" else i-1} --> N{i}')
    if kind=='cycle': lines.append(f'  N{len(names)-1} --> N0')
    if not state: lines+=['  classDef default fill:#F0F7FA,stroke:#517787,color:#102B41','  classDef startNode fill:#175B75,color:#ffffff','  class N0 startNode']
    return '\n'.join(lines)

def svg(kind,items):
    validate(kind,items)
    if kind=='keyboard':
        from chord_diagram import render
        return render(items)
    n=len(items)
    h=max(316 if kind=='pie' else 0,88+60*n)
    out=[f'<svg xmlns="http://www.w3.org/2000/svg" width="720" height="{h}" viewBox="0 0 720 {h}" font-family="system-ui,Helvetica,Arial,sans-serif" role="img" style="font-variant-numeric:tabular-nums">',
         f'<rect width="720" height="{h}" rx="20" fill="#F6F9FA"/>']
    def text(x,y,s,size=16,color='#102B41',weight=500,anchor='start',limit=None):
        fit=''
        if limit and len(str(s))*size*0.72>limit:
            fit=f' textLength="{limit}" lengthAdjust="spacingAndGlyphs"'
        out.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}"{fit} font-size="{size}" font-weight="{weight}" fill="{color}">{escape(str(s))}</text>')
    def path(d,color='#698390',w=2):
        out.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{w}" stroke-linejoin="round"/>')
    titles=dict(flow='Process',cycle='Cycle',tree='Hierarchy',timeline='Timeline',sequence='Sequence',state='States',bars='Comparison',line='Trend',pie='Composition')
    summary=', '.join(f'{k}: {v}' for k,v in items) if kind in CHARTS else ' → '.join(items)
    out.append(f'<title>{titles[kind]}</title><desc>{escape(summary)}</desc>')
    text(32,39,titles[kind],23,weight=700)
    path('M32 55 H688','#CBDADF',1)
    if kind in CHARTS:
        total=sum(v for _,v in items)
        peak=max(v for _,v in items)
        theta=-pi/2
        points=[]
        for i,(name,v) in enumerate(items):
            y=87+i*60
            color=COLORS[i] if kind=='pie' else '#146D75'
            text(40 if kind=="line" else 32,y,name,16,limit=208)
            text(350,y,v,15,'#102B41',650,'end',94)
            if i+1<n: path(f'M32 {y+24} H350','#DEE7EC',1)
            if kind=='bars':
                for width,fill in [(296*v/peak,color)]:
                    out.append(f'<rect x="388" y="{y-16}" width="{width:.2f}" height="22" rx="6" fill="{fill}"/>')
            if kind=='pie':
                out.append(f'<circle cx="370" cy="{y-6}" r="6" fill="{color}"/>')
                def point(t):return f'{549+90*cos(t):.3f} {(h+30)/2+90*sin(t):.3f}'
                end=theta+2*pi*v/total
                if v: path(f'M{point(theta)} A90 90 0 0 1 {point((theta+end)/2)} A90 90 0 0 1 {point(end)}',color,34)
                theta=end
            if kind=='line':
                points.append((391+286*i/(n-1),h-50-(h-135)*v/peak))
                text(20,y,i+1,12)
        if points:
            path('M391 85 V'+str(h-50)+' H677','#C3D3DB')
            path('M'+' L'.join(f'{x:.2f} {y:.2f}' for x,y in points),COLORS[0],3)
            for i,(x,y) in enumerate(points):
                out.append(f'<circle cx="{x}" cy="{y}" r="5" fill="#087F74"/>')
                text(x,h-28,items[i][0] if all(len(k)<=4 for k,_ in items) else i+1,12,anchor='middle',limit=36)
    else:
        for i,v in enumerate(items):
            x=92 if i and kind=='tree' else 32
            y=70+i*60
            if i:
                if kind=='tree':path(f'M52 112 V{y+21} H92')
                else:path(f'M60 {y-18} V{y-2} m-5 -6 l5 6 5 -6')
            fill='#175B75' if not i else '#E3EFF2'
            out.append(f'<rect x="{x}" y="{y}" width="{646-x}" height="42" rx="10" fill="{fill}"/>')
            text(x+17,y+27,f'{i+1:02}',14,'#B5EBDD' if not i else '#087F74',700)
            text(x+68,y+28,v,18,'white' if not i else '#102B41',600,limit=450)
        if kind=='cycle':path(f'M646 {y+21} H681 V91 H648 m6 -5 l-6 5 6 5','#087F74')
    return '\n'.join(out+['</svg>'])

HINTS={
    'keyboard':r'piano|keyboard chord',
    'pie':r'pie chart|donut chart|doughnut chart',
    'bars':r'bar chart|bar graph|column chart',
    'line':r'line chart|line graph',
    'timeline':r'timeline|chronology',
    'cycle':r'cycle|feedback loop',
    'sequence':r'sequence diagram',
    'state':r'state machine|state diagram',
    'tree':r'org chart|hierarchy|tree diagram',
    'flow':r'flowchart|flow chart|process diagram|workflow'
}

def diagram(request,fmt,chat):
    question=request['instruction'].strip()
    header,sep,body=question.partition(':')
    old=request.get('artifact')
    if old and len(question)<=1200:
        updated=edit(old,question)
        if updated:
            return dict(artifact=updated,answer='Updated the diagram.',route='Local diagrams')
    if old or len(question)>1200 or request.get('artifact_resume'):
        return None
    explicit=[k for k,p in HINTS.items() if re.search(r'\b(?:'+p+r')\b',header,re.I)]
    if len(explicit)>1: return None
    kind=explicit[0] if explicit else predict(header)
    # Do not force an arbitrary drawing or a complex graph into a linear layout.
    if kind=='other' or (not explicit and fmt=='svg' and not re.search(r'(?i)\b(chart|plot|diagram|graph|visuali[sz]e)\b',header)):
        return None
    if re.search(r'(?i)\b(branch|if|decision|subgraph|swimlane|nested|fork|edge labels?|palette|color|colou?r|style)\b',question):
        return None
    if re.search(r'(?i)\bsvg\b',header) and not re.search(r'(?i)\bmermaid\b',header):
        fmt='svg'
    if kind=='keyboard' and fmt!='svg':return None
    if not explicit and kind not in CHARTS and not (sep and ('->' in body or '→' in body)):return None
    items=None
    if sep and body.strip():
        if kind in CHARTS:
            entries=re.split(r'[,;\n]',body.strip())
            values=[re.fullmatch(r'\s*(.+?)\s*[:= ]\s*(\d+(?:\.\d+)?)\s*',x) for x in entries]
            if all(values):
                items=[[m[1].strip(),float(m[2]) if "." in m[2] else int(m[2])] for m in values if m]
        elif kind=='keyboard':
            items=re.split(r'[,\s]+',body.strip().rstrip('.'))
        elif re.search('→|->',body):
            items=[s.strip() for s in re.split('→|->',body.strip().rstrip('.'))]
        elif kind in {'cycle','timeline','flow'} and ',' in body:
            items=[x.strip() for x in body.strip().rstrip('.').split(',')]
    if items is None:
        # Unstructured quantities and branching diagrams retain the general
        # artifact generator. Never manufacture measurements or entities.
        if kind in CHARTS or kind=='keyboard' or sep or not explicit: return None
        if kind not in {'timeline','cycle','flow','state'}:return None
        task=dict(instruction='Extract the ordered '+kind+' labels from this request. Return just a JSON array of 2 to 8 strings. Use only verbatim labels, no new steps. Each at most 24 characters. Request: '+question,
                  root='',mode=request.get('mode','Automatic'),_conversation_only=True,
                  network_allowed=False,history=[],_fixture_hits=[])
        reply=chat(task)
        if reply.get('error') or reply.get('route')=='Redirected': return reply
        try: items=json.loads(reply.get('answer') or '')
        except ValueError:return None
        if not isinstance(items,list):return None
        offset=0
        for item in items:
            if not isinstance(item,str):return None
            position=question.find(item,offset)
            if position<0:return None
            offset=position+len(item)
    theme=chart_theme(header) if fmt=='svg' and kind in CHARTS else None
    try: source=document(kind,items,fmt,theme)
    except ValueError:return None
    return dict(artifact=dict(title=header[:56],format=fmt,source=source),
                artifact_pdf=bool(re.search(r'(?i)\bpdf\b',question)),answer='Created the diagram.',route='Local diagrams')


# Semantic colors keep chart data, text and separators independent.
CHART_THEMES = {
    'dark': ('#151A26','#F2F5FB','#86DED0','#617188','#A6B7EE'),
    'warm': ('#FFF6EA','#422615','#AC4223','#DBC2AA','#7A4330'),
    'forest': ('#EFF6ED','#19362B','#21634F','#B6CDBC','#547732'),
    'violet': ('#F6F3FF','#30204F','#6545B3','#CEC3E8','#8D407D'),
}

def chart_theme(text):
    match=re.search(r'(?i)\b(dark|warm|forest|violet)\s+(?:theme|mode)\b',text)
    return match[1].lower() if match else None

def document(kind,items,fmt,theme=None):
    import base64
    source=(svg if fmt=='svg' else mermaid)(kind,items)
    if fmt=='svg' and kind in CHARTS and theme:
        bg,ink,mark,rule,point=CHART_THEMES[theme]
        colors={'#F6F9FA':bg,'#102B41':ink,'#146D75':mark,'#175B75':mark,'#087F74':point,
                '#CBDADF':rule,'#DEE7EC':rule,'#C3D3DB':rule}
        source=re.sub(r'((?:fill|stroke)=")(#[A-F0-9]{6})"',lambda m:m[1]+colors.get(m[2],m[2])+'"',source)
        source=source.replace('<svg ',f'<svg data-theme="{theme}" ',1)
    data=base64.b64encode(json.dumps([kind,items],ensure_ascii=False).encode()).decode()
    if fmt=='svg':
        return source.replace('</svg>',f'<metadata>layout:{data}</metadata></svg>')
    return source+'\n%% layout:'+data


def edit(old,question):
    import base64
    import binascii
    source=old['source']
    fmt=old['format']
    marker=re.search(r'(?:<metadata>|%% )layout:([A-Za-z0-9+/=]{1,4096})',source)
    change=re.fullmatch(r'(?i)(?:please )?(?:change|rename|replace|set) ["“]?(.+?)["”]? (?:to|with) ["“]?(.+?)["”]?[.!]?',question)
    restyle=re.fullmatch(r'(?i)(?:please )?(?:change|set|update|swap|recolor)(?: (?:it|this|the chart))? to (?:a )?(dark|warm|forest|violet|light) (?:mode|theme)[.!]?',question)
    if not marker or not (change or restyle):return None
    try:
        kind,items=json.loads(base64.b64decode(marker[1],validate=True))
        saved=re.match(r'<svg data-theme="([a-z]+)"',source)
        theme=saved[1] if saved else None
        if theme and theme not in CHART_THEMES:return None
        if not isinstance(kind,str) or kind not in KINDS or document(kind,items,fmt,theme)!=source:return None
        if restyle:
            if kind not in CHARTS or fmt!='svg':return None
            target=restyle[1].lower()
            return dict(old,source=document(kind,items,fmt,None if target=='light' else target))
        before,after=change.groups()
        keys=[v[0] if kind in CHARTS else v for v in items]
        targets=[i for i,k in enumerate(keys) if k.casefold()==before.casefold()]
        if len(targets)!=1:return None
        i=targets[0]
        if kind in CHARTS:
            if re.fullmatch(r'\d+(?:\.\d+)?',after):items[i][1]=float(after) if '.' in after else int(after)
            else:items[i][0]=after
        else:items[i]=after
        return dict(old,source=document(kind,items,fmt,theme))
    except (ValueError,TypeError,binascii.Error,RecursionError):
        return None
