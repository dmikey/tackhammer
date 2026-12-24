"""Vary the treatment of new poems, preserving deliberate forms and revisions."""
import re
import secrets

def shape(text):
    blocks=re.split(r'\n\s*\n',text.strip())
    return tuple(len(block.splitlines()) for block in blocks)

def echoes(candidate,prior, *, fixed=False):
    def grams(s):
        w=re.findall(r"\w+",s.lower())
        return set(zip(w,w[1:],w[2:]))
    x=grams(candidate)
    return any((len(x & grams(p))>=min(3, max(1, .15*len(x)))) or
               (not fixed and shape(p)==shape(candidate) and sum(shape(p))>=4) for p in prior)

def line_target(prompt):
    if re.search(r'(?i)\b(?:under|at most|at least|between|per stanza|each|or more|or fewer)\b',prompt):
        return 0
    match=re.search(r'(?i)\b(\d+|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fourteen|sixteen)[ -]lines?\b',prompt)
    if not match:
        return 0
    if re.search(r'(?i)\b(?:about|roughly|around)\s*$',prompt[:match.start()]):
        return 0
    n=match[1].lower()
    return int(n) if n.isdigit() and len(n)<4 else dict(zip(
        'two three four five six seven eight nine ten eleven twelve fourteen sixteen'.split(),
        [*range(2,13),14,16])).get(n,0)


def compose(prompt,history,draft):
    direct=re.match(r"(?i)^(?:(?:please|can you|could you|would you|let’s|let's) )*(?:write|compose|give|tell|make|create)(?: me)? (?:a |an |another |one |new |short |little |different |fresh )*poem\b",prompt)
    prior=[]
    for row in reversed(history[-6:]):
        text=row.get('assistant') or ''
        if text.count('\n')<2 or not re.search(r'(?i)\b(poem|poetry|verse|another|one more|make it|rewrite it|retell it)\b',row.get('user','')):break
        prior.append(text)
    change=bool(prior and re.match(r'(?i)^(?:(?:now|please) )?(?:(?:give me |write )?another(?: one| version)?[ ,.]|(?:make|rewrite|retell) (?:it|the poem) )',prompt)
                and not re.search(r'(?i)\b(?:story|song|letter|email|code|file|save|search|send|post|publish|translate|instead of a poem|only|replace|keep the first|keep the last|same words)\b',prompt))
    again=bool(prior and re.fullmatch(r'(?i)(?:write |give me )?(?:another(?: one)?|one more)(?: please)?[.!]?',prompt))
    if not direct and not (again or change):return
    steering=prompt if change and not again else ""
    if change and not again and re.search(r'(?i)\b(?:idea|example|question|topic|recipe|task|name|title|image|photo|drawing|video|game)\b',prompt):
        return
    if again or change:
        base=next((r['user'] for r in reversed(history[-len(prior):]) if 'poem' in r['user'].lower()),None)
        if not base:return
        prompt=base
    if re.search(r'(?i)\b(?:same|this|that|it|above|continue|revise|rewrite|translate|like before|previous|based on|file|save|search|send|publish|post|attached|research|using the|inspired by the last)\b',prompt):return
    fixed=re.search(r'(?i)\b(?:lines?|stanzas?|couplets?|verses?|rhym\w*|sonnet|haiku|meter|form|acrostic|limerick|syllables?)\b',prompt)
    count=line_target(steering) or line_target(prompt)
    if steering:
        prompt+='\nLatest direction (takes priority): '+steering
        if count:prompt+=f'\nUse exactly {count} nonempty lines.'
    approaches=['an overheard exchange with clipped interruptions','an inventory that turns into a confession',
                'a single moment in extreme close-up','an address to an absent listener',
                'a sequence told in reverse','a small comic misunderstanding','the point of view of a bystander']
    layouts=['one continuous stanza with enjambment','tercets and a final single line',
             'one very long line alternating with short fragments','three uneven stanzas','a series of spare couplets']
    retry=''
    if count:
        prompt+=f'\nThe finished poem must have {count} lines. Do not include a title.'
    for attempt in range(3):
        angle=approaches.pop(secrets.randbelow(len(approaches)))
        if steering:
            angle='a fresh concrete image that fits the requested tone'
        layout='' if fixed else 'Try '+layouts.pop(secrets.randbelow(len(layouts)))+'.'
        # Prior wording primes even negative instructions in a small LM.
        # Keep prior text out of generation and compare it only after decoding.
        avoid=', '.join(str(shape(p)) for p in prior[:3]) if not fixed else ''
        system=('Return only the requested poem, no heading or commentary. User constraints take priority. '
                'Anchor the subject in specific actions and physical details. Use deliberate line breaks. '
                'Consider '+angle+'. '+layout+(' Change the stanza lengths from '+avoid if avoid else ''))
        numbered=bool(count and attempt)
        if numbered:
            retry+=f' Number the lines 1 through {count}, one per row. The numbers will be stripped.'
        poem=draft(system+retry,prompt,'',max(512,min(1500,count*14)),.76+attempt*.08,0).strip()
        lines=[line.strip() for line in poem.splitlines() if line.strip()]
        if numbered:
            numbered_lines=[re.match(r'^(\d+)[.)]\s+(.+)$',line) for line in lines]
            if numbered_lines and all(numbered_lines):
                if [int(m[1]) for m in numbered_lines]!=list(range(1,count+1)):
                    retry=' Restart the numbering at 1. Do not skip a number.'
                    continue
                poem='\n'.join(m[2].strip() for m in numbered_lines)
        if count and len(lines)!=count:
            retry=f' The last draft had {len(lines)} lines. Write exactly {count} nonempty lines. No title.'
            continue
        if not poem or (not fixed and len(lines)<3):
            continue
        if not echoes(poem,prior,fixed=bool(fixed)):
            return poem
        retry=' Choose a different speaker, central image and closing turn. Replacing words alone is insufficient.'


def lyric_form(prompt):
    """Only original lyric requests, not music questions, playback or programming."""
    head=re.match(r"(?i)^(?:(?:please|can you|could you) )*(?:write|compose|create|make|give)(?: me)? (?:an? |some |original |short |new |fresh |[0-9]+[ -]line )*(?:(country|rap|hip[ -]?hop|pop|folk|blues|rock|soul) )?(?:song|lyrics?|rap|verse|chorus|hook)\b",prompt)
    if not head or re.search(r'(?i)\b(?:code|function|app|file|post|send|publish|existing|above|rewrite|translate|similar to|lyrics (?:of|from)|style of)\b',prompt):
        return
    if head[0].lower().endswith(('verse','hook')) and not head[1]:return
    return (head[1] or ('rap' if head[0].lower().endswith('rap') else 'song')).lower()


def lyrics(prompt,draft):
    genre=lyric_form(prompt)
    if not genre:return
    options={
        'rap':('Let an internal rhyme cross the bar line. Leave breath before a punch line.',
               'Alternate a dense pocket with a clipped reply. Turn the last image into wordplay.'),
        'country':('Use conversational stresses. Make an ordinary object change meaning in the last chorus.',
                   'Start in the middle of a conversation. Turn a small detail into the hook.'),
        'pop':('Build from short, syncopated lines into a singable hook with open vowels.',
               'Use a call and response hook. Let the bridge turn the question around.'),
        'song':('Contrast intimate verses with a refrain that changes meaning.',
                'Let the melody breathe. Use a concrete image and make the last line answer the first.')
    }
    if genre.startswith('hip'):genre='rap'
    count=line_target(prompt)
    if count>48:return
    directions=secrets.SystemRandom().sample(options.get(genre,options['song']),2)
    for attempt,direction in enumerate(directions+['Keep the rhythm simple and exact.']):
        system=('Write original lyrics only. Obey the requested form and length first. '+direction+
                ' Each verse moves forward. Only a deliberate hook may recur. No commentary.'+
                (' No title or section labels.' if count else ''))
        task=prompt
        if count:
            task+=f'\nReturn exactly {count} lines. No title or headings.'
            if attempt:task+=f' Number each line from 1 to {count} and stop.'
        value=draft(system,task,'',max(260,count*24),.75,0).strip()
        if count:value=re.sub(r'(?m)^\s*\d+[.)]\s*','',value)
        lines=[line.strip().casefold() for line in value.splitlines() if line.strip()]
        if not lines or count and len(lines)!=count:continue
        if len(lines)>3 and len(set(lines))*2<len(lines):continue
        if any(a==b==c for a,b,c in zip(lines,lines[1:],lines[2:])):continue
        if re.search(r'(?im)^\s*(?:TOOL_QUERY|ASK_USER|<think>|[{])',value):continue
        return value
