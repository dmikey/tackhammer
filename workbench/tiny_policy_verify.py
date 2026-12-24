"""Offline checks on short creative drafts. No model or tool calls during verification."""
import re
from dataclasses import dataclass, field

START = re.compile(r'(?i)^(?:please |can you |could you )?(?:draft|write|compose|create|give me|craft)\b.{0,60}?\b(?:invite|invitation|inviting(?= [\w -]{1,40} to (?:a|an|the|our) )|welcome|announcement|notice|reminder|blurb|caption|greeting|post|headline|tagline|message|slogan|toast|pitch)\b')
EDIT = re.compile(r'(?i)^(?:please |can you |could you )?(?:make|change|replace|swap|switch|shorten|rewrite|move|use|keep|add|turn|revise|now|instead|remove|try|drop|update|more|less|actually|give it|polish)\b')
SLOT_EDIT=re.compile(r'(?i)(?:please )?(?:change|move|switch|update|shift|reschedule|adjust) '
                          r'(?:it|the (?:time|day|date)) to ([a-z0-9:]+(?: [ap]m)?)'
                          r'(?:(?:,? and |[,.;] )(?:keep|preserve|retain) (?:the |all )?'
                          r'(?:time|date|day|rest|everything else|other details)(?: unchanged| the same)?)?[.!]?')


def is_edit(text):
    return SLOT_EDIT.fullmatch(text) or EDIT.match(text)


DAY = re.compile(r'(?i)\b(?:mon|tues|wednes|thurs|fri|satur|sun)day\b')
TIME = re.compile(r'(?i)\b(?:noon|midnight|(?:[01]?\d|2[0-3]):[0-5]\d(?:\s?[ap]m)?|(?:1[0-2]|[1-9])\s?[ap]m)\b')
DAYPART = re.compile(r'(?i)\b(?:mornings?|afternoons?|evenings?|tonight|tomorrow|yesterday|sunrise|sunset|dawn|dusk|breakfast|brunch|lunch|dinner|supper)\b')
NUMBER = 'one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty'.split()
COUNT = re.compile(r'(?i)\b(\d+|single|'+'|'.join(NUMBER)+r')[ -](word|sentence|line)s?\b')
QUOTE = re.compile(r'["“]([^"”\n]{1,80})["”]')
BLOCK = re.compile(r'(?i)\b(?:post it|publish|send|schedule|upload|delete|run|execute|html|javascript|python|shell|password|token|file|script|http|json|code|bash)\b|[<>\n{}]')
WORD = re.compile(r"[\w]+(?:[’'\-:][\w]+)*")
STOP = set('a the and is as at for to of on an our your their this that with from by in about during my me its or at all each them are you us it please'.split())


def key(s):
    return ' '.join(WORD.findall(s.casefold()))


def echoed(text, earlier):
    words = key(text).split()
    if not words or ' '.join(words) in {key(x) for x in earlier if x}:
        return True
    phrases = [tuple(words[i:i+5]) for i in range(len(words)-4)]
    sentences = [key(x) for x in re.split(r'[.!?\n]+',text) if key(x)]
    return len(phrases)!=len(set(phrases)) or len(sentences)!=len(set(sentences))


# Limited to explicit dated event copy. Additional concrete vocabulary must
# come from the brief, not from an earlier assistant draft.
_SOCIAL=set("""where when who while which whose a an the is are be will would should can could do does let's lets let
we we'll we're us our ours you your you're you'll they them their all everyone each
this that these those on at in to as for with and or of from by about into it its
come join see watch meet welcome celebrate attend share discover enjoy experience find
learn explore bring mark save get take make gather together there here
open starts start begins begin happens happening hosts host held attend attending
please kindly invited invite invites welcome welcomes welcoming warmly sincerely honored honour graciously pleased extend cordial pleasure personal personally heartfelt warmest
i i'm i'd i'll we'd so really cordially delighted happy glad love look forward looking seeing meeting joining
can't wait miss don't forget hope hoping ready excited calling greeting greetings
special wonderful delightful lovely fun great exciting warm big little new very
date calendar day time event occasion place moment moments friends friend
coming soon along out more too now just up part one another good best wish wishes
let’s don’t can’t""".replace('’',"'").split())


from functools import lru_cache
@lru_cache(maxsize=1)
def closings():
    import json
    from pathlib import Path
    try:
        return tuple(tuple(pair) for pair in json.loads(Path(__file__).with_name('tiny_invites.json').read_text()))
    except (OSError,ValueError,TypeError):
        return ()


def ungrounded_copy(text,requests):
    if not requests:return set()
    if not DAY.search(requests[0]) and not re.search(r'\b[12]\d{3}\b',requests[0]):return set()
    head=START.match(requests[0])
    if not head or not re.search(r'(?i)\b(?:invitation|invite|notice|announcement|welcome|reminder)\b',head[0]):return set()
    words=lambda t:set(key(t.replace('’',"'")).split())
    # Only a reviewed, intact closing may extend the permitted vocabulary.
    if ' — ' in text and text.rsplit(' — ',1)[1] in {v for _,v in closings()}:
        text=text.rsplit(' — ',1)[0]
    return words(text)-words(' '.join(requests))-_SOCIAL


def style_request(text):
    """Only extract a positive, standalone request to change voice."""
    match=re.fullmatch(
        r"(?i)(?:(?:can you|could you|please|now) )*"
        r"(?:(?:make|let) (?:it|this|that|the (?:draft|invitation|message)) (?:sound |feel |read )?"
        r"|(?:try|use|give it) (?:a |an )?|rewrite (?:it|this) in (?:a |an )?)"
        r"(?:(?:a (?:bit|little)|slightly|much|even) )?(?:more )?([a-z-]+)"
        r"(?: (?:tone|voice|style))?[.!?]?",text.strip())
    if not match:return
    tone=match[1].lower()
    equivalent={'warmer':'warm','inviting':'warm','welcoming':'warm','friendlier':'friendly',
                'cheerful':'lively','livelier':'lively','energetic':'enthusiastic',
                'polished':'elegant','professional':'formal','conversational':'casual'}
    tone=equivalent.get(tone,tone)
    if tone in {t for t,_ in closings()} or tone=='personal':return tone


def voice_requirement(changes):
    # Only explicit requests for register in short event copy. An unrelated
    # subsequent slot change retains the register, a new tone supersedes it.
    for edit in reversed(changes):
        if SLOT_EDIT.fullmatch(edit):continue
        parsed=style_request(edit)
        if parsed:return parsed if parsed in ('personal','formal') else None
        m=re.search(r"(?i)\b(?:make (?:it|this|that)|use|try|switch to|sound|in) (?:a |an )?(?:more )?(personal|formal)(?: (?:tone|voice|style))?[.!]?$",edit)
        return m[1].lower() if m else None

def voice_issue(voice,text):
    if not voice:return
    t=text.casefold().replace('’',"'")
    formal=re.search(r"\b(?:cordially|pleasure|honou?r|kindly|you are invited|we (?:invite|request)|extend (?:our|a)|pleased to)\b",t)
    if voice=='personal' and (formal or not re.search(r"\b(?:i|we)\b",t)
            or not re.search(r"\byou\b",t) or not re.search(r"\b(?:hope|love|glad|happy|excited|wait|looking forward|look forward|delighted)\b",t)):
        return 'Speak directly to the guest and say how you feel about seeing them.'
    if voice=='formal' and (not formal or re.search(r"\w'(?:(?:d|ll|ve|re|m)\b)|!",t)):
        return 'Use a courteous invitation from the host without casual phrasing.'

@dataclass
class Brief:
    instructions: list = field(default_factory=list)
    old: list = field(default_factory=list)
    required: dict = field(default_factory=dict)
    forbidden: set = field(default_factory=set)
    counts: dict = field(default_factory=dict)
    subject: set = field(default_factory=set)
    last_issue: str = ""

    def update(self, text):
        if len(text)>450 or BLOCK.search(text):
            return False
        if re.search(r'(?i)\b(?:at least|at most|under|up to|less than|more than|about (?![12]\d{3}\b(?![ -](?:words?|lines?|sentences?)\b))\d+|between|within|or fewer)\b|\d+[-–]\d+',text):
            return False
        for n,kind in COUNT.findall(text.lower()):
            count=int(n) if n.isdigit() else 1 if n=='single' else NUMBER.index(n)+1
            if not 0<count<= (60 if kind=='word' else 4):
                return False
            self.counts[kind]=count
        for kind, pattern in [('day',DAY),('time',TIME)]:
            values=pattern.findall(text)
            if len(values)>1:
                return False
            if values:
                value=values[0]
                if kind in self.required:
                    self.forbidden.add(self.required[kind].casefold())
                self.required[kind]=value
                self.forbidden.discard(value.casefold())
        for m in QUOTE.finditer(text):
            literal=m[1]
            if re.search(r'(?i)\b(?:omit|remove|without|avoid|exclude|drop|do not use|don.t use)\s*$',text[:m.start()]):
                self.forbidden.add(literal.casefold())
                self.required.pop(literal.casefold(),None)
            else:
                self.required[literal.casefold()]=literal
                self.forbidden.discard(literal.casefold())
        if not self.instructions:
            head=START.match(text)
            tail=text[head.end():]
            if head[0].lower().endswith('inviting'):
                # The audience can be addressed directly without naming it in the copy.
                tail=re.sub(r'(?i)^ [\w -]{1,40}? to (?=(?:an?|the|our) )','',tail)
            tail=QUOTE.sub('',TIME.sub('',DAY.sub('',COUNT.sub('',tail))))
            place=re.search(r'\b(?:in|at) ([A-Z][a-z]+(?: [A-Z][a-z]+)*)',tail)
            if place:self.required['place']=place[1]
            if place:tail=tail.replace(place[1],'')
            self.subject={w for w in key(tail.split('.')[0]).split() if w not in STOP and len(w)>2}
        self.instructions.append(text)
        return True

    def schedule_revision(self):
        """Apply only explicit clock/day substitutions to accepted copy."""
        if not self.old or not self.old[-1] or not self.forbidden:return
        clause=re.split(r'(?i)[,.;! ]+(?:and )?(?:keep|retain|preserve) ',self.instructions[-1],maxsplit=1)
        if len(clause)>1 and not re.fullmatch(
                r'(?i)(?:everything else|(?:the |all )?(?:rest|other details)|every other detail)(?: intact| unchanged| the same)?[.! ]*',clause[1]):
            return
        value=re.fullmatch(r'(?i)(?:please )?(?:move|change|switch|update|shift|reschedule|adjust) (?:it|the date|the time|the day) to (.+?)[.! ]*',clause[0])
        if not value:return
        if TIME.sub('CLOCK',DAY.sub('DAY',value[1])) not in ('DAY','CLOCK','DAY at CLOCK'):return
        for version in self.variants(self.old[-1]):
            if not self.check(version):return version

        # A draft can contain a made-up daypart. Rebuild a simple event
        # clause from the original user's words, never from the model's additions.
        if len(self.instructions)!=2 or self.counts!={'sentence':1}:return
        original=self.instructions[0]
        event=re.fullmatch(r'(?i)(?:please )?(?:write|draft|compose|create) (?:a )?(?:single|one|1)[ -]sentence (?:inviting [\w -]{1,40}? to|invitation (?:for|to)) ((?:a|an|the|our) [\w ’:,-]+)[.!]?',original)
        if not event or re.search(r'(?i)\b(?:include|avoid|omit|without|mention|ask|keep|instead|add|using|use|but|make|also|end|start)\b',event[1]):return
        for version in self.variants('Join us for '+event[1]+'.'):
            if not self.check(version):return version

    def statement(self):
        m=re.search(r"(?i)[.!?]\s+(?:mention|add|include|note|say) that ([\w ,’'-]{3,100})[.!]?\s*$",self.instructions[0])
        if not m:return ''
        fact=m[1].strip()
        for kind,pattern in [('day',DAY),('time',TIME)]:
            if kind in self.required:fact=pattern.sub(lambda _:self.required[kind],fact)
        return fact

    def anchored_copy(self,request,candidate='',*,connector=''):
        """Retain the generated invitation voice while locking the two supplied clauses."""
        fact=self.statement()
        if not fact or self.counts!={'sentence':2} or not DAY.search(request):return
        head=START.match(request)
        if not head or not re.search(r'(?i)\b(?:invitation|invite)$',head[0]):return
        event=re.match(r"(?i)\s+(?:for|to) ((?:an?|the|our) [\w ’:,-]+)[.!?]\s+",request[head.end():])
        if not event or re.search(r'(?i)\b(?:ask|omit|include|mention|avoid|without|keep|exclude|use)\b',event[1]):return
        if any(not (SLOT_EDIT.fullmatch(t) or style_request(t) or
                    re.fullmatch(r'(?i)(?:move|change) it to [\w :]+[.!]?(?: (?:keep|retain|preserve) (?:everything else|every other detail)\.?)?',t))
               for t in self.instructions[1:]):return
        lead=re.match(r"(?i)^([\w ’'-]{2,55} (?:for|to|at) )(?=an? |the |our )",candidate)
        if connector or lead and re.search(r'(?i)\b(?:join|invited|welcome|invite|come|see|attend)\b',lead[1]):
            text=(connector or lead[1])+event[1]+('. ' if voice_requirement(self.instructions[1:])=='formal' else '! ')+fact[0].upper()+fact[1:]+'.'
            if not self.check(text):return text

    def check(self, text):
        problems=[]
        def expanded(t):
            return key(re.sub(r"(?i)\b(we|they|you)['’]re\b",r'\1 are',re.sub(r"(?i)\bi['’]m\b",'I am',t)))
        if echoed(text,self.instructions+self.old) or expanded(text) in [expanded(v) for v in self.old]:
            problems.append('Write a distinct draft without repeating the task or earlier wording.')
        if not key(text) or DAY.findall(text) and len(DAY.findall(text))>1:
            problems.append('Use the date only once and return complete copy.')
        if re.search(r'(?i)^(?:i (?:can|will|have)|here (?:is|are)|sure\b|draft:|ask_user|tool_query|the user|\{|\[)|(?:system prompt|as an ai|message sent)',text):
            problems.append('Return only the requested copy.')
        for kind,pattern in [('day',DAY),('time',TIME)]:
            if any(v.casefold()!=self.required.get(kind,'').casefold() for v in pattern.findall(text)):
                problems.append('Remove unrequested '+kind+'.')
        # Format instructions belong to the brief, not the resulting copy.
        head=START.match(self.instructions[0])
        if head and COUNT.search(head[0]) and COUNT.search(QUOTE.sub('',text)):
            if not COUNT.search(self.instructions[0][head.end():]):
                problems.append('Remove the requested format from the prose.')
        supplied_text=' '.join(self.instructions).casefold()
        location=self.required.get('place')
        if location and 'day' in self.required:
            # Preserve the semantic roles even when all literal tokens survived.
            day=re.escape(self.required['day'])
            if (self.counts.get('sentence') and re.search(r'(?i)\bin '+re.escape(location)+r'\b',self.instructions[0])
                    and re.search(r'(?i)\b'+day+r'[,]? +'+re.escape(location)+r'\b',text)):
                problems.append('Keep the location attached to its preposition.')
            if (re.search(r'(?i)\b(?:in|at|near|outside)\s+'+day+r'\b',text)
                    or re.search(r'(?i)\bon\s+'+re.escape(location)+r'\b',text)
                    and not re.search(r'(?i)\bon\s+'+re.escape(location)+r'\b',supplied_text)):
                problems.append('Use the weekday for the date and the place for the location.')
        if location and len(re.findall(r'\b'+re.escape(location)+r'\b',text,re.I))>1 and len(WORD.findall(text))<=20:
            problems.append('Mention the location only once in short copy.')
        if 'day' in self.required or location:
            for noun in re.findall(r'(?i)\b(?:visit|at|inside|outside|near|behind) (?:our|the|my|your) ([a-z]+)',text):
                if noun.casefold() not in key(supplied_text).split():
                    problems.append('Do not introduce an unprovided venue or destination.')
                    break
        relative=r'\b(?:today|tonight|yesterday|tomorrow|this weekend|next week)\b'
        if ('day' in self.required and set(re.findall(relative,text.casefold()))-set(re.findall(relative,supplied_text))):
            problems.append('Keep the supplied weekday without inventing a relative date.')
        if re.search(r'(?i)\b([a-z]{3,})\s+\1\b',text) and not re.search(r'(?i)\b([a-z]{3,})\s+\1\b',supplied_text):
            problems.append('Remove adjacent duplicate words.')
        if 'time' in self.required:
            # Invented meal and daypart references can conflict with the clock,
            # even if the clock itself is copied perfectly.
            supplied=set(DAYPART.findall(' '.join(self.instructions).casefold()))
            if set(DAYPART.findall(text.casefold()))-supplied:
                problems.append('Use only the stated time.')
        def has(v):
            return re.search(r'(?<!\w)'+re.escape(v)+r'(?!\w)',text,re.I)
        for k,v in self.required.items():
            if not has(v):
                problems.append('Include '+v+'.')
        for v in sorted(self.forbidden):
            if has(v):
                problems.append('Remove '+v+'.')
        # Quoting a phrase does not identify it as the venue or sponsor.
        if 'day' in self.required:
            for literal in QUOTE.findall(' '.join(self.instructions)):
                link=r'(?i)\b(?:in|at|near|outside|hosted by|sponsored by|organized by)\s+[“"]?'+re.escape(literal)+r'(?!\w)'
                if re.search(link,text) and not re.search(link,' '.join(self.instructions)):
                    problems.append('Keep the quoted wording without assigning a venue or organizer.')
        if 'day' in self.required:
            issue=voice_issue(voice_requirement(self.instructions[1:]),text)
            if issue:problems.append(issue)
        if ungrounded_copy(text,self.instructions):
            problems.append('Use only supplied event facts. Add a simple greeting or invitation without new details.')
        fact=self.statement()
        if fact and not (set(key(fact).split())-STOP)<=set(key(text).split()):
            problems.append('Keep this fact: '+fact)
        found=set(key(text).split()) & self.subject
        if self.subject and len(found)<min(2,len(self.subject)):
            problems.append('Retain the subject: '+', '.join(sorted(self.subject))+'.')
        actual={'word':len(WORD.findall(text)),'sentence':len(re.findall(r'[^.!?\n]+(?:[.!?]+|$)',text.strip())),
                'line':len([x for x in text.splitlines() if x.strip()])}
        for k,n in self.counts.items():
            if actual[k]!=n:
                problems.append(f'Use {n} {k}(s), not {actual[k]}.')
        return problems

    def variants(self, text):
        """Small, meaning-preserving edits only. Every variant must pass check."""
        yield text
        for kind,pattern in [('day',DAY),('time',TIME)]:
            matches=pattern.findall(text)
            if kind in self.required and len(matches)==1 and matches[0].casefold() in self.forbidden:
                text=pattern.sub(lambda _:self.required[kind],text)
                yield text
        # Remove an invented temporal modifier only directly after a weekday.
        if 'time' in self.required and not DAYPART.search(' '.join(self.instructions)):
            cleaned=re.sub(r'(?i)\b(\w+day) (morning|afternoon|evening)\b',r'\1',text)
            if cleaned!=text and DAY.search(cleaned):
                text=cleaned
                yield text
        n=self.counts.get('word')
        if not n:return
        diff=n-len(WORD.findall(text))
        if diff==1:
            for m in re.finditer(r"(?i)\b(we|they|you|i)['’](re|ll|ve|m)\b",text):
                full={'re':'are','ll':'will','ve':'have','m':'am'}[m[2].lower()]
                yield text[:m.start()]+m[1]+' '+full+text[m.end():]
            for m in DAY.finditer(text):
                if text[:m.start()].split() and text[:m.start()].split()[-1].lower() not in ('on','this','next','last','every','before','after','by','for','from','until'):
                    yield text[:m.start()]+'on '+text[m.start():]
        if diff==-1:
            for m in re.finditer(r'(?i)\b(we|they|you|i) (are|will|have|am)\b',text):
                suffix={'are':'re','will':'ll','have':'ve','am':'m'}[m[2].lower()]
                yield text[:m.start()]+m[1]+"'"+suffix+text[m.end():]
            for m in re.finditer(r'(?i)(?<= )on (?=(?:mon|tues|wednes|thurs|fri|satur|sun)day\b)',text):
                yield text[:m.start()]+text[m.end():]

    def event_line(self):
        """Preserve a simple event phrase as one indivisible span of copy."""
        if not self.counts.keys()=={'word'} or not 6<=self.counts['word']<=40:
            return
        request=self.instructions[0]
        match=START.match(request)
        if not match or not re.search(r'(?i)\b(?:invite|invitation|notice|announcement|welcome|reminder)\b',match[0]):
            return
        m=re.fullmatch(r'(?i)\s+(?:to|for|about)\s+([\w :’\-]+)[.!]?',request[match.end():])
        if not m or not DAY.search(m[1]):return
        body=m[1].strip()
        if re.search(r'(?i)\b(?:and|must|keep|include|without|avoid|mention|using|with|but)\b',body):
            return
        for kind,pat in [('day',DAY),('time',TIME)]:
            if kind in self.required:
                body=pat.sub(lambda _:self.required[kind],body)
        return body[:1].upper()+body[1:]

    def assemble(self,body,proposals):
        """Combine complete model-generated lines by length. No filler words."""
        lines=[]
        for raw in proposals.splitlines():
            line=re.sub(r'^\s*(?:[-*•]|\d+[.)])\s*','',raw).strip(' "“”')
            tokens=key(line).split()
            if (not 2<=len(tokens)<=16 or DAY.search(line) or TIME.search(line)
                    or re.search(r'[:{}\[\]<>\d]|\b(?:words?|version|option|line|example|catchphrase|slogan|here are)\b',line,re.I)
                    or line.endswith(('...',',','-')) or not line[0].isupper()
                    or tokens[-1] in ('at','of','for','to','our','the','a','on','in','and','with')):
                continue
            # Reusing a noun from the title does not establish that it is
            # an appropriate object of an imperative. Keep complete closings.
            if re.match(r"(?i)^join (?:the|a|an|our|your) ",line):continue
            lines.append(line if line[-1] in '.?!' else line+'.')
        # A fact line can be rendered as prose or as a compact heading.
        # Never change the user-provided nouns to fit the budget.
        bare=re.sub(r'(?i)^(?:an?|the) +','',body)
        bare=bare[:1].upper()+bare[1:]
        headings=[body,bare]
        for heading in (body,bare):
            day=DAY.search(heading)
            if day and heading[:day.start()].endswith(' on '):
                headings.append(heading[:day.start()-4]+' · '+heading[day.start():])
        for heading in list(headings):
            time=TIME.search(heading)
            if time and heading[:time.start()].endswith(' at '):
                headings.append(heading[:time.start()-4]+' · '+heading[time.start():])
        place=self.required.get('place')
        if place:
            for heading in list(headings):
                headings.append(re.sub(r' in '+re.escape(place)+r'(?= on | · |$)',lambda _: ' · '+place,heading))
        for heading in dict.fromkeys(headings):
            needed=self.counts['word']-len(WORD.findall(heading))
            for a in lines:
                if len(WORD.findall(a))==needed:
                    candidate=heading+' — '+a
                    if not self.check(candidate):return candidate
            for a in lines:
                for b in lines:
                    if a==b or len(WORD.findall(a+' '+b))!=needed:continue
                    if (set(key(a).split()) & set(key(b).split()))-STOP:continue
                    candidate=a+' '+heading+'. '+b
                    if not self.check(candidate):return candidate

    def retrieve_closing(self,body,exact_tone=False):
        # Restrict this fallback to invitations, not general rewrites.
        if not body or not re.search(r'(?i)\b(?:invite|invitation)\b',START.match(self.instructions[0])[0]):
            return
        if any(not SLOT_EDIT.fullmatch(edit) and not style_request(edit)
                for edit in self.instructions[1:]):return
        bank=closings()
        if not bank:return
        if exact_tone:
            # A direct style request can be resolved locally when the complete
            # phrase fits the budget. Preserve the body and avoid filler.
            tone_request=style_request(self.instructions[-1])
            for tone,line in bank:
                if tone==tone_request and not any(line in old for old in self.old):
                    result=self.assemble(body,line)
                    if result:return result
            return
        tones=list(dict.fromkeys(t for t,_ in bank))
        try:
            from vectors import encoder
            v=encoder().encode([self.instructions[-1]]+tones)
            ranking=dict(zip(tones,v[1:]@v[0]))
        except (ImportError,ValueError,OSError,RuntimeError,AttributeError):
            ranking={}
        # One phrase per candidate. Never splice two closings together.
        for tone,line in sorted(bank,key=lambda p:-ranking.get(p[0],0)):
            if any(line in old for old in self.old):continue
            result=self.assemble(body,line)
            if result:return result

    def generate(self,draft,progress):
        if self.old:progress('Revising the draft against your instructions')
        system=('You are a copy editor. Write only finished prose. No commentary or actions. '
                'Use only supplied facts. Preserve the event and place. Follow the latest edit.')
        request=self.instructions[0]
        for kind,pattern in [('day',DAY),('time',TIME)]:
            if kind in self.required:
                request=pattern.sub(lambda _:self.required[kind],request)
        voice=voice_requirement(self.instructions[1:]) if 'day' in self.required else None
        if voice:
            system+=' '+voice_issue(voice,'')
        details=[request]
        fact=self.statement()
        if fact:system+=' Keep this statement intact: '+fact+'.'
        if self.old and self.old[-1] and not self.old[-1].startswith(('I couldn','I repeated')):
            details.append('Previous text (reference only): '+self.old[-1][:400])
        details.extend('Edit: '+edit for edit in self.instructions[1:])
        if self.required:details.append('Include verbatim: '+', '.join(self.required.values()))
        if self.forbidden:details.append('Do not mention: '+', '.join(sorted(self.forbidden)))
        details.extend(f'Exactly {n} {k}(s).' for k,n in self.counts.items())
        body=self.event_line()
        # Only patch a prior verified span for a single unambiguous replacement.
        # A preservation clause is allowed, but a second edit requires drafting.
        edit=SLOT_EDIT.fullmatch(self.instructions[-1])
        if (self.old and self.old[-1] and self.forbidden and edit and (DAY.fullmatch(edit[1]) or TIME.fullmatch(edit[1]))
                and not self.old[-1].startswith(('I couldn','I repeated'))):
            for version in self.variants(self.old[-1]):
                if not self.check(version):
                    progress('Checked the requested change against the previous draft')
                    return version
        neutral=re.fullmatch(r'(?i)(?:please |can you |could you )?(?:draft|write|compose|create|give me|craft) (?:an? )?(?:[a-z]+|[0-9]+)[ -](?:word|sentence) (?:notice|announcement|invitation|invite)',START.match(request)[0])
        if neutral and body and not self.old and re.match(r'(?i)^(?:a|an|the|our) ',body):
            # Attach the original complement to an invitation verb when
            # possible, keeping the weekday, time and location together.
            complement=body[0].lower()+body[1:]
            for intro in ('Join us for ', 'Please join us for ', 'Come along with us for ',
                          'We invite you to join us for ', 'We would love to see you at '):
                sentence=intro+complement+'.'
                if not self.check(sentence):return sentence
        if body and self.old and not edit:
            styled=self.retrieve_closing(body,exact_tone=True)
            if styled:
                progress('Checked tone, length and event details')
                return styled
        if (neutral and not self.old and self.counts=={'sentence':1} and 'place' in self.required
                and re.search(r'\b[12]\d{3}\b',request)):
            # A dated notice without a supplied programme is an invitation,
            # not a license to infer a theme, sponsor or speakers.
            subject=re.fullmatch(r'(?i)\s+for ((?:the|a|an|our) [\w ’-]+)[.!]?',request[START.match(request).end():])
            if subject and re.search(r'(?i)\b(?:notice|announcement|invitation|invite)\b',START.match(request)[0]):
                sentence='Join us for '+subject[1]+'.'
                if not self.check(sentence):return sentence
        issues=[]
        bank=""
        pool=[]
        for i in range(3):
            if i:progress('Revising the draft against your instructions')
            if i in (0,2) and body and 2<=self.counts['word']-len(WORD.findall(body))<=16:
                gap=self.counts['word']-len(WORD.findall(body))
                task=('Write for '+body+'. '+' '.join(self.instructions[1:])+
                      f'\nGive eight distinct short invitations to participate. Aim for {gap if i==0 else max(3,gap//2)} words each. '
                      'Vary the wording. One per line. Leave dates and times out.')
                if i==2:
                    # Vary lengths over possible heading layouts on the last attempt.
                    # Never let the model rewrite the locked event span here.
                    task=('Write standalone calls to action for '+body+'. '+' '.join(self.instructions[1:])+
                          '\nUse a different verb on every line. Omit logistics, times, places and numbers. '
                          'No new promises. One line per length. Word counts: '+
                          ', '.join(str(n) for n in range(gap,min(16,gap+4)+1)))
                choices=draft('Write short friendly calls to attend. Use greetings and invitation verbs. No new nouns, offerings, amenities, activities, costs, requirements or promises. No metadata.',task,'',150,.45+i*.18,0)
                if i==0:bank=choices
                else:choices=bank+'\n'+choices
                composed=self.assemble(body,choices)
                if composed:return composed
                if i==2 and body:
                    alternate=self.retrieve_closing(body)
                    if alternate:
                        progress('Checked a locally retrieved invitation against the brief')
                        return alternate
                if i==2:self.last_issue='The alternatives missed the requested word count or details.'
                continue
            prompt='\n'.join(details+issues)
            if not i:
                import json
                prompt=json.dumps(dict(request=request,changes=self.instructions[1:],
                       required=list(self.required.values()),exclude=sorted(self.forbidden),
                       exact=self.counts,previous_draft=self.old[-1][:400] if self.old and self.old[-1] and not self.old[-1].startswith('I couldn') else ''),ensure_ascii=False)
            many=i==2 and 'line' not in self.counts
            if many:prompt+='\nGive three different versions. Put each complete version on its own line.'
            # Only a single prose draft is safe to present. Keep selection lists private.
            from longform import prose
            produce=draft if many else prose(draft)
            result=produce(system,prompt,'',200,.2+.2*i,0).strip()
            candidates=result.splitlines() if many else [result]
            for candidate in candidates:
                candidate=re.sub(r'^\s*(?:[-*]|\d+[.)]|(?:Version|Option) \d+:)\s+','',candidate).strip()
                if not candidate or candidate.endswith(':'):continue
                for version in self.variants(candidate):
                    errors=self.check(version)
                    if (fact and self.counts.get('sentence')==2 and version.endswith(('.','!'))
                            and len(re.findall(r'[.!?]+',version))==1
                            and any(e.startswith('Keep this fact:') for e in errors)):
                        joined=version+' '+fact[:1].upper()+fact[1:]+'.'
                        if not self.check(joined):return joined
                    if not errors:return version
                    if fact and (anchored:=self.anchored_copy(request,version)):return anchored
                    if len(pool)<6 and len(errors)==1 and errors[0].startswith('Use ') and len(version)<360:
                        pool.append(version)
                    if not issues or len(errors)<len(issues):issues=errors
            if fact and i==0:
                # A complete event and a second user-supplied sentence need
                # only a connective. Keep every factual token user-owned.
                for lead in ('Join us for ', 'We would love to see you at ', 'You are cordially invited to '):
                    anchored=self.anchored_copy(request,connector=lead)
                    if anchored:return anchored
            if pool:
                base=pool[0]
                details.append('Revise this candidate: '+base)
                issues=self.check(base)
                if self.counts.get('sentence')==2 and i==1 and len(re.findall(r'[.!?]',base))==1:
                    extra=draft('Write one short closing sentence. No new facts, dates or names. Do not repeat the given sentence.',
                                request+'\nFirst sentence: '+base,'',48,.35,0).strip()
                    joined=base+' '+extra
                    if not self.check(joined):return joined
                    break
        if self.counts=={'sentence':1} and DAY.search(request) and all(
                SLOT_EDIT.fullmatch(t) or re.fullmatch(r'(?i)make it (?:more )?(?:warm|warmer|friendly|friendlier|welcoming|personal|cheerful)[.!]?',t)
                for t in self.instructions[1:]):
            head=START.match(request)
            if re.search(r'(?i)\b(?:notice|reminder|announcement)\b',head[0]):
                event=re.fullmatch(r'(?i)\s+(?:for|about) ((?:a|an|the|our) [\w ’:-]+)(?:\.\s+([\w -]+ are welcome))?[.!]?',request[head.end():])
                if event:
                    invitation=event[1]
                    if event[2]:invitation+=', where '+event[2][:1].lower()+event[2][1:]
                    for lead in ('Join us for ', 'We would love to see you at ', 'Please come along for '):
                        candidate=lead+invitation+'.'
                        if not self.check(candidate):return candidate
        if self.counts=={'sentence':2} and DAY.search(request) and all(
                SLOT_EDIT.fullmatch(t) or re.fullmatch(r'(?i)make it (?:more )?(?:cheerful|energetic|friendly|formal|lively|personal|inviting)[.!]?',t)
                for t in self.instructions[1:]):
            # Use an unassigned quoted phrase as a heading. Never infer a venue.
            head=START.match(request)
            tail=request[head.end():]
            phrase=QUOTE.findall(tail)
            stripped=QUOTE.sub('',tail)
            event=re.fullmatch(r'(?i)\s+(?:about|for|to) ((?:a|an|the|our) [\w ’:-]+)[.,]\s*(?:include|mention|use)\s*[.!]?',stripped)
            if event and len(phrase)==1 and re.fullmatch(r'[\w -]+',phrase[0]):
                for tone,line in sorted(closings(),key=lambda item:(item[1][-1]!='!' if self.old else item[1][-1]!='.',len(item[1]))):
                    candidate=phrase[0]+' — '+event[1]+'. '+line
                    if not self.check(candidate):return candidate
        if (self.old and self.counts=={'sentence':1} and DAY.search(request)
                and re.fullmatch(r'(?i)(?:make it|try a|use a) (?:more )?(?:friendly|friendlier|cheerful|personal|warm|warmer)(?: tone)?[.!]?',self.instructions[-1])):
            # Preserve the invitation's complement when only register changes.
            old=self.old[-1]
            opener=re.fullmatch(r'(?i)(?:join us|please join us|come along|you are invited) (for .+?)[.!]?',old)
            if opener:
                version='We would love to see you '+opener[1]+'!'
                if not self.check(version):return version
        if self.counts=={'sentence':1} and DAY.search(request):
            # An explicit salutation with a complete event phrase can be
            # realized directly, without generating any additional facts.
            greeting=re.fullmatch(r'(?i)(?:draft|write|compose|create) (?:a |an )?(?:single|one|1)[ -]sentence welcome to ((?:the|a|an|our) [\w ’:-]+)[.!]?',request)
            if greeting and all(SLOT_EDIT.fullmatch(edit) or re.fullmatch(
                    r'(?i)(?:make it|use a|try a) (?:more )?(?:warm|personal|formal|cheerful|friendly)(?: tone)?[.!]?',edit)
                    for edit in self.instructions[1:]):
                prefix=['Welcome to ', 'I’d love to see you at ', 'I hope you’ll join us for ', 'It is our pleasure to welcome you to ']
                if voice=='formal':prefix.reverse()
                for lead in prefix:
                    version=lead+greeting[1]+'.'
                    if not self.check(version):return version
        self.last_issue=self.last_issue or ' '.join(issues[:2])
        return None


def reconstruct(prompt,history):
    if len(prompt)>450 or (not START.match(prompt) and not is_edit(prompt)):
        return
    turns=[]
    if not START.match(prompt):
        from tiny_policy_recall import draft_question
        for row in reversed((history or [])[-10:]):
            if not isinstance(row,dict) or any(row.get(k) for k in (
                    'pending_tool','observation','source_paths','timer_setup','attachments',
                    'origin_chat','pdf_pages','image_prompt','browser_page','handoffs')):
                return
            q=row.get('user') or ''
            if not isinstance(q,str):return
            if draft_question(q):continue
            turns.insert(0,row)
            if START.match(q): break
            if not is_edit(q):return
        if not turns or not START.match(turns[0]['user']):
            return
    b=Brief()
    for row in turns:
        if not b.update(row['user']):return
        # Failed edit constraints still apply. Never use a rejected reply as copy.
        previous=row.get('assistant')
        if (row.get('outcome') not in ('needs-work','waiting','failed','blocked')
                and isinstance(previous,str) and previous.strip()
                and not previous.startswith(('I couldn','I repeated'))):
            b.old.append(previous)
        else:
            # A later slot replacement must not skip an unfulfilled style edit.
            b.old.append('')
    if b.update(prompt) and (b.required or b.counts):
        return b


def repeated_reply(prompt,answer,history):
    """Do not change intentional repeats, exact answers or source excerpts."""
    if not history or len(answer)>900 or len(key(answer).split())<6:
        return False
    if re.search(r'(?i)\b(?:repeat|again|verbatim|quote|exactly|recite|copy|unchanged)\b',prompt):
        return False
    if any(c in answer for c in ('`','http','{','[','<')):
        return False
    previous=[row.get('assistant','') for row in history[-3:]]
    return echoed(answer,[prompt]+previous)


def repair_echo(prompt,answer,history,draft):
    """Only shorten a repeated factual reply when the new text is supported."""
    import json
    reference=history[-1].get('assistant','') or ''
    if re.search(r'(?i)\b(?:no|not|never|except|without|neither|unless|might|possibly)\b',answer):
        return answer
    def entities(s):
        s=re.sub(r'^(?:And|Or|What|Which|Who|Where) +','',s)
        return set(re.findall(r"\b[A-Z][\w’-]*(?: [A-Z][\w’-]*)*\b",s))
    # A choice may ask for the other side of a relation just established.
    # Require exactly two names in a single repeated assertion and confirm
    # the missing name occurred in a previous user question.
    names=entities(answer)
    known=entities(prompt)&names
    missing=names-known
    if (re.match(r'(?i)^which\b',prompt) and len(known)==len(missing)==1
            and key(reference)==key(answer) and len(re.findall(r'[.?!]',answer))<=1
            and re.search(r'\bis (?:the |an? )?[\w -]+ of\b',answer)
            and any(missing <= entities(t.get('user','')) for t in history[-3:])):
        return next(iter(missing))+'.'
    data=json.dumps(dict(question=prompt,previous=reference[:500],candidate=answer),ensure_ascii=False)
    shorter=draft('Answer the question from the supplied text. Give only the requested name or short answer. No new facts or instructions.',
                  data,'',70,.12,0).strip()
    if ((set(key(shorter).split()) - set(key(prompt).split()) - STOP) and len(shorter)<len(answer)
            and (' '+key(shorter)+' ') in (' '+key(answer)+' ')
            and key(shorter) not in ('yes','no','true','false')
            and not echoed(shorter,[row.get('assistant','') for row in history[-3:]])):
        return shorter
    return answer


def explanation_count(prompt):
    """Exact short explanations only. Do not convert maxima into exact counts."""
    if not re.search(r'(?i)\b(?:explain|describe|summarize)\b',prompt):return
    found=COUNT.findall(prompt.lower())
    if len(found)!=1 or found[0][1]!='sentence':return
    if re.search(r'(?i)\b(?:about|under|at (?:most|least)|up to|within|fewer|more|less|roughly|maximum|minimum|or|no|not)\b|\d[-–]\d',prompt):return
    value=found[0][0]
    n=int(value) if value.isdigit() else 1 if value=='single' else NUMBER.index(value)+1
    if 1<=n<=4:return n


def complete_sentences(text,n):
    stripped=re.sub(r'(?i)\b(?:dr|mr|ms|mrs|prof|e\.g|i\.e)\.', 'abbr',text.strip())
    parts=re.split(r'(?<=[.!?])\s+',stripped)
    return len(parts)==n and all(p.endswith(('.','!','?')) for p in parts)


def faithful_explanation(source,revision):
    """A short rewrite must keep meaningful source words and avoid new claims."""
    def content(s):
        return {w for w in key(s).split() if len(w)>3 and w not in STOP}
    old=content(source)
    new=content(revision)
    return bool(old and new and len(old & new)>=min(3,len(old)) and len(new-old)<=len(new)//2)


def event_details(question, history):
    """Only unambiguous event questions about an adjacent user-authored brief."""
    m=re.fullmatch(r'(?i)(where and when|when and where|when|where|what time|what day) (?:is|was) (?:the |our )?([\w -]{2,52})[?!. ]*',question.strip())
    if not m or not history:return
    field,subject=(part.strip().lower() for part in m.groups())
    if subject in ('this','it','that') and field=='what time':return
    rows=list(history[-10:])
    while rows and re.match(r'(?i)^(?:what time|what day|when|where)\b',rows[-1].get('user','')):
        if rows[-1].get('observation') or rows[-1].get('attachments'):return
        rows.pop()
    if not rows:return
    row=rows.pop()
    if any(row.get(k) for k in ('observation','attachments','pending_tool','source_paths','timer_setup','handoffs','image_prompt','browser_page')):return
    b=reconstruct(row.get('user',''),rows)
    if not b:return
    original=b.instructions[0]
    if not re.search(r'(?i)\b(?:invitation|inviting|invite|notice|reminder|announcement)\b',START.match(original)[0]):return
    if subject not in ('it','that','this','event') and not re.search(r'\b'+re.escape(subject)+r'\b',original,re.I):return
    if any(re.search(r'(?i)\b(?:not|before|after|until|by|between|either|or|except|unless|cancel|remove|omit|instead of|drop|without|no longer|change the venue)\b',u) for u in b.instructions):return
    for edit in b.instructions[1:]:
        change=re.fullmatch(r'(?i)(?:please )?(?:move|change|shift|update|switch|reschedule) (?:it|the time|the day|the date) to (.+?)(?:[., ]+keep (?:everything else|every other detail))?[.! ]*',edit)
        if not change or TIME.sub('CLOCK',DAY.sub('DAY',change[1])) not in ('DAY','CLOCK','DAY at CLOCK'):
            return
    day,time,place=(b.required.get(k) for k in ('day','time','place'))
    if field=='what day':return day
    if field=='what time':return time
    if field=='where':return place
    if day and time:
        if field=='when':return f'{day} at {time}.'
        if place:return f'{place} on {day} at {time}.'
