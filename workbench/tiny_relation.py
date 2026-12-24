"""Resolve a reverse question only when all candidates can be rechecked locally."""
import re

def inverse(question,history,path):
    from reference_context import frame,find,normalize,safe,wiki_link
    q=normalize(question)
    m=re.fullmatch(r'which (?:one )?(?:of (?:these|those|the two) )?(?:[\w-]+ )?has (.+?) as (?:its|the) ([\w -]+)',q,re.I)
    if not m:
        m=re.fullmatch(r'which (?:one )?of (?:these|those|the two)(?: [\w-]+)? has (?:the )?([\w -]+) (?:of|named|called) (.+)',q,re.I)
        if not m:return
        relation,value=m.groups()
    else:value,relation=m.groups()
    if not re.fullmatch(r"[\w’' -]{2,60}",value):return
    rows=(history or [])[-5:]
    candidates=[]
    for i in range(len(rows)-1,-1,-1):
        row=rows[i]
        if not isinstance(row,dict) or any(row.get(k) for k in ('pending_tool','attachments','origin_chat','source_paths','timer_setup')):break
        slot=frame(row.get('user') or '',rows[:i])
        if not slot or slot[2] or slot[0].casefold()!=relation.casefold():break
        candidates.append(slot[1])
    if len(candidates)<2 or len(set(x.casefold() for x in candidates))!=len(candidates):return
    if 'the two' in q.lower() and len(candidates)!=2:return
    matches=[]
    stamp=path.stat().st_mtime_ns
    for name in candidates:
        hit=find(path,stamp,relation.lower(),name,False)
        if not isinstance(hit,tuple) or len(hit)!=2 or not safe(hit[1]):return
        title,line=hit
        n=re.escape(name)
        r=re.escape(relation)
        # Compare a whole value, never a substring of an entity or a list.
        a=re.fullmatch(rf"(?:the {r}(?: city)? of {n}|{n}['’]s {r}(?: city)?) is (.+?)\.?",line,re.I)
        if not a:a=re.fullmatch(rf"(.+?) is the {r}(?: city)? of (?:the (?:island )?(?:country|republic|kingdom) of )?{n}\.?",line,re.I)
        if not a or not re.fullmatch(r"[\w’' -]+",a[1]) or re.search(r'\b(?:and|or)\b',a[1],re.I):return
        if value.casefold()==a[1].casefold():matches.append((name,title))
    if len(matches)==1:
        name,title=matches[0]
        return dict(route='Offline Wikipedia',answer=name+'.',links=[wiki_link(title)])
