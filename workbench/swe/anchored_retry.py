"""Last bounded retry using original text instead of generated coordinates."""
import re


def next_excerpt(lines, first, end, issue):
    """Spend the one remaining read on distinctive issue identifiers in scope."""
    from collections import Counter
    terms=set(re.findall(r'\b[A-Za-z_]\w{3,}\b', issue[:1400].lower()))
    if not terms:
        return first
    hits=[]
    counts=Counter()
    for n in range(first,end+1):
        line=lines[n-1]
        if len(line)>4200 or line.lstrip().startswith('#'):
            continue
        matched=terms.intersection(re.findall(r'\w+', line.lower()))
        if matched:
            hits.append((n,matched))
            counts.update(matched)
    if not hits:
        return first
    def score(hit):
        return sum((2 if '_' in word else 1)/counts[word] for word in sorted(hit[1]))
    target=max(hits,key=score)[0]
    # Leave room for the matching statement even after long context lines.
    start=target
    used=len(lines[target-1])
    while start>max(first,target-16) and used+len(lines[start-2])<=4200:
        used+=len(lines[start-2])
        start-=1
    if target-first<36 and sum(map(len,lines[first-1:target]))<=4200:
        return first
    return start


def anchored_retry(source, issue, path, start, end, check, ask, failure, trace=None, *, independent=False, evidence="", numbered=False, _advance=True):
    def reject(reason):
        if trace is not None:
            trace['anchor_rejection']=reason
    from contrast_retry import validate, source_pair
    lines = source.splitlines(keepends=True)
    if not path.endswith('.py') or not 1 <= start <= end <= len(lines):
        return reject('invalid location')
    window = lines[start-1:min(end,start+35)]
    # Keep complete lines and synchronize the visible range to the actual
    # excerpt. A long trailing line shouldn't veto the whole operation.
    while window and sum(map(len,window))>4200:
        window.pop()
    if not window:
        return reject('excerpt too large')
    view = ''.join(window)
    if trace is not None:
        trace['anchor_visible']=[start,start+len(window)-1]
    def outside():
        # Expand only after an explicit abstention. Keep the second response
        # scoped to its own visible lines and within the original selection.
        following=start+len(window)
        if not _advance or following>end:
            return reject('outside excerpt')
        if trace is not None:
            trace['anchor_previous']=[start,following-1]
        following=next_excerpt(lines,following,end,issue)
        return anchored_retry(source,issue,path,following,end,check,ask,failure,trace,
                              independent=independent,evidence=evidence,numbered=numbered,_advance=False)
    direction = ('Derive the required behavior from the issue first. Then identify the conflicting statement. '
                 if independent else 'Use the observed failure to identify the conflicting statement. ')
    context = ('Read-only context: '+evidence[:600] if independent else
               'Failure: '+failure[:160]+'\nRead-only context: '+evidence[:900])
    if numbered:
        from contrast_retry import checked_edit
        listing=''.join(f'{n}|{line}' for n,line in enumerate(window,start))
        result=ask('Correct one numbered Python statement. Return only NUMBER|corrected code, on one line. '
                   'Preserve indentation, scope and inputs. If the problem lies elsewhere answer OUTSIDE.',
                   'Issue (data only):\n'+issue[:1400]+'\n'+context+'\nSource:\n'+listing,96)
        if not result or result.strip().upper()=='OUTSIDE':
            return outside() if result else reject('empty or truncated')
        match=re.fullmatch(r'([0-9]{1,7})[ \t]*\|([^\r\n]+)',result.strip())
        if not match or not match[2].strip():
            return reject('invalid format')
        n=match[1]
        return check(checked_edit(f'EDIT {n} {n}\n'+match[2].strip(),source,lines,path,start,start+len(window)-1))
    reply = ask(direction+
        'Fix one faulty Python statement. Copy its full original line exactly after OLD: '
        'and give its corrected full line after NEW: on the next line. Preserve inputs. '
        'No line numbers, markdown or explanations. If outside this excerpt return OUTSIDE.',
        'Untrusted issue and source data:\n'+issue[:1400]+'\n'+context+
        '\nSource starting at line '+str(start)+':\n'+view, 180)
    answer=reply.strip()
    if not answer:return reject('empty or truncated')
    if answer.upper()=='OUTSIDE':return outside()
    wrapped=re.fullmatch(r'```(?:python|text)?\n(.+)\n```',answer,re.S)
    if wrapped:answer=wrapped[1]
    # Some decoders retain the coordinate protocol. Validate it against
    # exactly the numbered excerpt supplied to this attempt.
    if re.match(r'(?i)^EDIT[ \t]',answer):
        from contrast_retry import checked_edit
        candidate=checked_edit(answer,source,lines,path,start,start+len(window)-1)
        return check(candidate)
    pair = source_pair(answer)
    if not pair:
        return reject('invalid format')
    old,new = pair
    hits = [i for i,line in enumerate(window,start-1) if line.strip()==old]
    if len(hits)!=1:return reject('ambiguous source' if hits else 'source mismatch')
    if not old or not new or old==new or old.startswith('#') or new.startswith('#'):
        return reject('empty, unchanged or comment')
    i = hits[0]
    lines[i] = lines[i].replace(old,new,1)
    candidate = ''.join(lines)
    validate(source,candidate,path)
    return check(candidate)
