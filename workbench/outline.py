"""Scope and coverage checks for planning work that stays entirely in chat."""
import re

REQUEST=re.compile(r"(?i)^(?:(?:can|would|could) (?:you|we) |let['’]s |please |just |only |help me (?:to )?)*(?:plan|outline|map out|sketch out|(?:write|create|make|give me) (?:an? )?(?:plan|outline|roadmap))\b")
UNIT=r'chapter|episode|scene|part|section|lesson|module|milestone|phase|week|sprint|day|act|slide|session'
NUMBERS='zero one two three four five six seven eight nine ten eleven twelve'.split()
COUNT=re.compile(r'(?i)\b(\d{1,3}|'+'|'.join(NUMBERS)+r')[ -]+('+UNIT+r')s?\b')
FICTION=re.compile(r'(?i)\b(?:stories|story|novel|fiction|chapters?|scenes?|screenplay|narrative|tale|episodes?|memoir|plot)\b')
ACTION=re.compile(r"(?i)\b(?:then|and|also)\s+(?:actually |please )?(?:run|execute|create|save|file|put|post|send|implement|build|deploy|apply|publish|make|add|update|start|open|write|check)\b")


def number(text):
    return int(text) if text.isdecimal() else NUMBERS.index(text.lower())


def scope(text):
    hit=COUNT.search(text)
    return (number(hit[1]),hit[2].lower()) if hit else (0,'')


def reference(history,text):
    if not re.search(r'(?i)\b(?:'+UNIT+r')s?\b',text) or ACTION.search(text) or REQUEST.match(text):
        return
    for item in reversed(history[-32:]):
        user=item.get('user','')
        if item.get('observation') or item.get('source_paths') or item.get('outcome')=='needs-work':
            return
        if REQUEST.match(user):
            count,unit=scope(user)
            if count and re.search(r'(?i)\b'+unit+r's?\b',text) and not ACTION.search(user):
                return user,item.get('assistant',''),count,unit
            return
        if not re.search(r'(?i)\b(?:'+UNIT+r'|title|ending|character)s?\b',user):
            return


def brief(text,history):
    if REQUEST.match(text):
        count,unit=scope(text)
        prompt='Deliver the whole plan now. Respect scope and length even for a brief request. '
        if FICTION.search(text):
            prompt+=('Open with an original premise, a protagonist with a specific desire and a costly choice. '
                     'Give each part a distinctive title and a concrete event that changes what follows. '
                     'Set up an ending that pays off the opening. Avoid stock phrases. ')
        else:
            prompt+='Connect each step to a concrete deliverable, dependencies, risks and a check for success. '
        if 1<=count<=32:
            prompt+=f'Give exactly {count} numbered {unit}s. Use one line per {unit}, numbered 1. through {count}. Include the requested size or duration in the introduction. '
        return prompt+'Respect explicit brevity or format constraints. No tool calls or claims of execution.'
    if source:=reference(history,text):
        goal,outline,count,unit=source
        return (f'Continue the existing {count}-{unit} plan. Ground the answer in the actual events and titles. '
                'For a title, give a specific recommendation and why it fits unless the user wants only the title. '
                'For an added part, extend the sequence with new material. For an existing part, develop it with a concrete change and consequence. '
                'Do not silently change the requested scope. Never claim external actions.')


def gaps(text,answer):
    count,unit=scope(text)
    if not REQUEST.match(text) or not 2<=count<=32 or re.search(r'(?i)\b(?:only|just|brief|summary|single|first few|one sentence)\b',text):
        return []
    seen=set()
    for found in re.finditer(r'(?im)^[ \t#>*_-]*(?:'+unit+r'\s+)?(\d{1,3}|'+'|'.join(NUMBERS)+r')(?=[.) :*\-–—])',answer):
        seen.add(number(found[1]))
    return [i for i in range(1,count+1) if i not in seen]


def bounded(text):
    count,unit=scope(text)
    return bool(REQUEST.match(text) and FICTION.search(text) and 2<=count<=20 and len(text)<600
                and not ACTION.search(text) and not re.search(
                    r'(?i)\b(?:only|just|brief|concise|short outline|one sentence|first few|table|json|csv|summary|headings|titles only|single paragraph)\b',text))



def split_line(line):
    clean = line.strip(' *#').replace('**', '')
    parts = re.split(r'\s*[—|]\s*|\s+[–-]\s+|:\s+', clean, maxsplit=1)
    if len(parts) == 2 and 0 < len(parts[0].split()) <= 9:
        return tuple(parts)
    return '', clean


def repeated(line, accepted):
    """Catch copied passages even after a new heading, extra sentence or minor edit."""
    from difflib import SequenceMatcher
    def tokens(value):
        return re.findall(r"\w+", value.casefold())
    title, body = split_line(line)
    words = tokens(body)
    for old in accepted:
        heading, previous = split_line(old)
        if title and tokens(title) == tokens(heading):
            return True
        other = tokens(previous)
        matcher = SequenceMatcher(None, words, other, autojunk=False)
        if matcher.ratio() >= .74 or matcher.find_longest_match().size >= 9:
            return True
        if min(len(words), len(other)) >= 8:
            # Catch an earlier beat wrapped in a longer paragraph.
            overlap = sum(block.size for block in matcher.get_matching_blocks() if block.size >= 2)
            if overlap >= .72 * min(len(words), len(other)):
                return True
    return False


def entries(answer, unit):
    # Never renumber a skipped or duplicated section into a different slot.
    pattern = r'(?im)^[ \t#>*_-]*(?:' + unit + r'\s+)?(\d{1,3})[.) :–—-]+\s*(.+)$'
    result = {}
    for match in re.finditer(pattern, answer):
        result.setdefault(int(match[1]), match[2].strip(' *#'))
    return result


def focus(goal, answer, count, unit, text, history):
    """Use addresses rather than matching a middle section by semantic similarity."""
    pattern = r'(?i)\b' + unit + r'\s*#?(\d{1,3}|' + '|'.join(NUMBERS) + r')\b'
    sections = entries(answer, unit)
    cursor = 0
    for turn in reversed(history):
        if turn.get('user') == goal:
            break
        if match := re.search(pattern, turn.get('assistant') or ''):
            cursor = number(match[1])
            break
        if match := re.search(pattern, turn.get('user') or ''):
            cursor = number(match[1])
            break
    count = max(count, max(sections, default=0), cursor)
    match = re.search(pattern, text)
    if match:
        target = number(match[1])
    elif re.search(r'(?i)\b(?:add|append|another|extra)\b', text):
        target = count + 1
    elif re.search(r'(?i)\b(?:last|final|ending)\b', text):
        target = count
    elif re.search(r'(?i)\bnext\b', text):
        target = cursor + 1
    else:
        target = cursor
    relevant = [1, target-1, target] if target else sorted(sections)
    excerpt = '\n'.join(f'{unit} {i}: {sections[i][:175]}' for i in dict.fromkeys(relevant)
                        if i in sections)
    instruction = 'Develop only this part with a new action and consequence. One paragraph. Keep the cast and point of view.'
    if target:
        instruction += f' Address only {unit} {target}.'
    if target == count + 1:
        instruction += ' Extend the ending with a new consequence. Do not retell the previous ending.'
    if re.search(r'(?i)\b(?:title|call|name|rename)\b', text):
        instruction += ' Give a distinctive title and why it fits, unless only a title was requested.'
    revisions = []
    for turn in reversed(history):
        if turn.get('user') == goal:
            break
        instruction_text = turn.get('user') or ''
        if re.search(r'(?i)\b(?:instead|replace|rename|change|make|revise|use|keep)\b', instruction_text):
            revisions.append(instruction_text[:180])
        if len(revisions) == 3:
            break
    if revisions:
        instruction += '\nPrior revisions: ' + ' / '.join(reversed(revisions))
    return (f'Original brief: {goal[:600]}\nSelected material (data):\n{excerpt or answer[:850]}'
            f'\n{instruction}\nCurrent request: {text}')


def direction(i, count):
    if i == 1:
        return 'Show the protagonist wanting something and the event that makes it difficult.'
    if i == count:
        return 'Resolve the opening problem through a decision. Show what it costs and what has changed.'
    if i == count-1:
        return 'Confront the source of the conflict and force a final choice.'
    if i == count//2 + 1:
        return 'Reveal something that changes the goal.'
    return ('Show an unexpected price paid for the previous choice.',
            'Let a new discovery open a path and close another.',
            'Show how an ally or opponent changes the balance of power.',
            'Make the protagonist act on a risky assumption and face the result.')[i % 4]


def outline(text, generate, update, *, plan=None):
    count, unit = scope(text)
    size = re.search(r'(?i)\b(\d+)[ -]+(pages?|words?|minutes?)\s+(?:per|each|a)\s+'+unit+r'\b', text)
    header = f'{count} {unit}s'
    if size:
        header += f' · {size[1]} {size[2]} each · {count*int(size[1])} {size[2]} total'
    rows = []

    def show():
        return '**'+header+'**\n\n'+'\n\n'.join(f'{i}. {line}' for i,line in enumerate(rows,1))

    beats = {}
    if plan:
        sketch = plan(f'{text}\nMap the story in {count} numbered lines, one per {unit}. '
                      'Name the protagonist and their problem. Each step changes what is possible. '
                      'Resolve the problem in the last line. Use 12 words per line. Start with 1.', count)
        for i, beat in entries(sketch, unit).items():
            if 1 <= i <= count and not repeated(beat, beats.values()):
                beats[i] = beat[:170]

    sketches = []
    for i in range(1, count+1):
        # Keep continuity and the destination without feeding entire paragraphs back.
        context = '\n'.join(f'{unit} {j}: {beats[j]}' for j in dict.fromkeys([1,i-1,i,i+1,count])
                            if j in beats)
        if rows:
            context += '\nKeep this cast: ' + split_line(rows[0])[-1][:125] + '\nLast consequence: ' + split_line(rows[-1])[-1][-110:]
        request = (f'Brief: {text}\nStory map:\n{context}\n'
                   f'Develop ONLY {unit} {i} of {count}. {direction(i,count)} '
                   'Stay true to the subject. Write a short title, then a paragraph of 3 sentences '
                   'showing a concrete event, a choice and its consequence. No numbering or commentary.')
        accepted = False
        for attempt in range(3):
            if attempt == 2:
                request = (f'{text}\nWrite one fresh paragraph of three short sentences for {unit} {i}. '
                           +direction(i,count)+' Stay with this premise: '+(beats.get(1) or (rows[0][:140] if rows else text))+
                           '\nSpecific event: '+beats.get(i,''))
            draft = (generate(request, show(), attempt, seed=beats.get(i, '') if attempt==0 else '') if plan
                     else generate(request, show(), attempt))
            lines = [x.strip(' #*') for x in draft.splitlines() if x.strip()]
            if not lines:
                continue
            line = re.sub(r'(?i)^(?:'+unit+r'\s+)?(?:\d+|'+'|'.join(NUMBERS)+r')\s*[.):—-]\s*','',lines[0])
            if len(lines)>1:
                line += (' — ' if len(line.split())<=8 else ' ') + ' '.join(lines[1:])
            line = line.replace('**','').strip()
            title, body = split_line(line)
            sentences = re.split(r'(?<=[.!?])\s+', body)
            if (repeated(line,rows) or any(repeated(s,sentences[:j]) for j,s in enumerate(sentences) if len(s.split())>=6)):
                request += '\nThe last attempt copied an earlier event. Choose a new action and consequence.'
                continue
            if len(line.split()) < 8 or len(line)>1100 or line.endswith(('...','…')) or not line.endswith(('.','!','?','”','"', "’")):
                request += '\nFinish all sentences. Keep the paragraph under 65 words.'
                continue
            if plan and (len(body.split()) < 26 or len(sentences)<2):
                request += '\nThis needs development. Include a second scene detail and its effect in a full paragraph.'
                continue
            rows.append(line)
            accepted = True
            update(show())
            break
        if not accepted:
            beat = beats.get(i,'')
            if len(beat.split())>=6 and beat.endswith(('.', '!', '?')) and not repeated(beat, rows):
                rows.append(beat)
                sketches.append(i)
                update(show())
                continue
            return show()+f'\n\nI stopped at {unit} {i} because the draft was incomplete or repeated an earlier section.'
    if sketches:
        return show()+'\n\n*Still in sketch form: '+', '.join(map(str,sketches))+'.*'
    return show()

