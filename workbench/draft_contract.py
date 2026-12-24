"""Small, user-only constraints for a contiguous chain of unsent draft edits."""
import re
from collections import Counter
from dataclasses import dataclass
from longform import ACTION, REQUEST, deliverable, draft_issue

DAY = r"\b(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b"
TIME = r"(?<![\d:.])\b(?:0?[1-9]|1[0-2])(?::[0-5]\d)?[ ]*[ap]\.?m\b"
POLL = re.compile(r'(?i)\b(?:(?:what|which) (?:day|date|time) (?:works?|suits?|would|do|is best)|when (?:are you (?:free|available)|would you prefer)|your preferred [\w -]{2,40}\b|(?:preferred|choose (?:a|your)|suggest (?:a|another)) (?:date|day|time)\b)')
SLOTS = {'day': DAY, 'time': TIME}
TONE = r"(?:friendly|friendlier|welcoming|inviting|playful|lively|sincere|cheerful|enthusiastic|conversational|relaxed|shorter|longer|formal|personal|warm(?:er)?|concise|casual|direct|punchier|clearer|polite|professional|briefer|tighter|softer|simpler|gentler|snappier|happier)"
CHANGE = re.compile(
    rf"(?i)(?:(?:please|now|can you|could you) )*(?:"
    r"(?:(?:make|keep) (?:it|this|that|the (?:draft|message|email|invitation|letter)) (?:a bit |more |less )?"
    rf"{TONE}(?: and (?:more |less )?{TONE})?"
    r"|(?:shorten|rewrite|revise|polish|tighten) (?:it|this|that|the (?:draft|message|email|invitation|letter))"
    rf"(?: as (?:an? )?{TONE} (?:invitation|invite|letter|note|email|message|draft)| (?:in|with) (?:an? )?{TONE} (?:voice|tone|style))?)"
    r"(?:[, ]+(?:and )?(?:under|at most|no more than|exactly) \d{1,3} words?)?"
    rf"|change only (?:the )?(?:(?:day|weekday|date) to {DAY}|time to {TIME})"
    r"|(?:remove|drop|omit) (?:the )?(?:date|day|time|weekday)"
    rf"|(?:actually[, ]+|change (?:it|the (?:date|time|day)) to |make it |use |move it to )?(?:{DAY}(?: at {TIME})?|{TIME})(?: instead)?"
    r")(?:[,.!; ]+(?:(?:and|but) )?(?:keep|preserve|retain) (?:all )?(?:the )?(?:everything else|(?:place|location|venue|date|day) and time|time and (?:place|location|venue)|details|facts|timing|rest|other details|other facts)(?: unchanged| the same| intact| as is)?)?[.! ]*")
SENTENCES = r"\b(one|two|three|[1-3])[- ](?:(?:friendly|warm|short|brief|formal|casual|polite|professional) )?sentences?\b"
INVITING = re.compile(rf"(?i)(?:me )?{SENTENCES} (?:inviting|to invite) ")
MESSAGE = re.compile(r'(?i)(?:(?:me|a|an|the|our|my|brief|short|polite|warm|friendly|quick|team|slack|casual|professional|formal|simple|(?:one|two|three|[1-3])[- ]sentence) )*(?:invitation|invite|message|note|announcement|reminder)\b')
TOPIC = re.compile(r"(?i)\b(?:about|regarding|for) (?:an? |the |our |my )?([\w-]+(?: [\w-]+){0,3})")
PLACE = re.compile(r"\b(?:at|in) ((?:[A-Z][\w-]+|[A-Z]\d+)(?: (?:[A-Z][\w-]+|\d+)){0,2})\b")
LIMIT = re.compile(r'(?i)\b(under|at most|no more than|exactly) (\d{1,3}) words?\b')


def key(s):
    return re.sub(r'[\s.]|:00', '', s.lower()).lstrip('0')


def resolve_schedule(turns):
    # A replacement invalidates just its own field. Decline compound schedules.
    active = {}
    for turn in turns:
        for slot, pattern in SLOTS.items():
            field = r"(?:day|weekday|date)" if slot == 'day' else 'time'
            if re.search(rf"(?i)\b(?:remove|drop|omit) (?:the )?{field}\b",turn):
                active.pop(slot,None)
            values = list(re.finditer(pattern,turn,re.I))
            if len(values)==2 and re.match(r'(?i)^change ',turn) and turn[values[0].end():values[1].start()].strip().lower()=='to' and key(values[0][0])==key(active.get(slot,'')):
                values=values[1:]
            if len(values)>1:
                return None
            if values:
                match = values[0]
                if re.search(r"(?i)\b(?:not|avoid|except|around|about|roughly|before|after|instead of|maybe|approximately)\s*$",turn[:match.start()]):
                    return None
                active[slot] = match.group()
    return active


def body_tokens(text):
    text = re.sub(r'(?im)^\s*subject:[^\n]*', '', text).strip()
    text = re.sub(r'(?i)^(?:hi|hello|hey|dear|greetings)\b[^,!.\n]{0,36}(?:[,!.]|\n)', '', text)
    text = re.split(r'(?im)^\s*(?:best(?: regards)?|sincerely|warmly|regards|thanks|cheers),\s*$', text)[0]
    return re.findall(r'\w+', text.casefold())


def rewrite_issue(previous, text):
    # Ignore cosmetic changes and new repetitions. This is a minimum change
    # check, not an attempt to predict the emotional tone from word choice.
    old, new = body_tokens(previous), body_tokens(text)
    def phrases(words):
        return Counter(zip(words, words[1:], words[2:], words[3:]))
    existing = phrases(old)
    if any(count > max(1, existing[phrase]) for phrase, count in phrases(new).items()):
        return 'Remove the repeated wording and say each idea once.'
    if len(old)>=6 and any(new[i:i+len(old)]==old for i in range(len(new)-len(old)+1)):
        return 'Actually revise the main sentence. Do not wrap the previous wording in an introduction.'
    if sum((Counter(new) - Counter(old)).values()) < min(4, max(2, len(old)//5)):
        return 'Actually revise the main sentence. Use fresh wording beyond the greeting and subject.'


@dataclass
class Contract:
    turns: list
    active: dict
    previous: str

    @property
    def stylistic(self):
        return self.previous and re.search(
            r'(?i)\b(?:make|rewrite|revise|polish)\b', self.turns[-1]
        ) and not re.search(rf'(?i){DAY}|{TIME}|\b(?:shorter|briefer|tighter|concise)\b', self.turns[-1])

    def clean(self,text):
        """Drop invented template salutation lines. Never guess an identity."""
        if '[' not in self.turns[0]:
            text=re.sub(r'(?im)^[ \t]*(?:(?:hi|hello|dear|hey) +)?\[(?:(?:recipient|your|sender|first|full)(?:[’\x27]s)? +)?name\][,!]?[ \t]*$','',text)
            text=re.sub(r'\n{3,}', '\n\n',text).strip()
        return text

    def event_span(self):
        """Recover a simple event complement from user text, never generated logistics."""
        if len(self.turns[0].split('. '))>1:return ''
        event=re.search(r'(?i)\b(?:invite|invitation) (?:for|to) ((?:a|an|the|our|my) [\w ’:,-]+)[.!]?$',self.turns[0])
        if not event and INVITING.search(self.turns[0]):
            event=re.search(r'(?i)\b(?:inviting|invite) [\w ’-]{1,45}? to ((?:a|an|the|our|my) [\w ’:,-]+)[.!]?$',self.turns[0])
        if not event:return ''
        # A request for a response is an instruction, not part of the event name.
        span=re.split(r'(?i)\s+and ask\b',event[1],maxsplit=1)[0].strip()
        if re.search(r'(?i)\b(?:keep|include|mention|make|using|words?|sentences?|avoid|omit)\b',span):return ''
        for slot,pattern in SLOTS.items():
            if re.search(pattern,span,re.I) and slot not in self.active:return ''
            span=re.sub(pattern,self.active.get(slot,''),span,flags=re.I)
        return span

    def issue(self, text):
        count=re.search(SENTENCES,self.turns[0],re.I)
        if count:
            wanted={'one':1,'two':2,'three':3}.get(count[1].lower(),int(count[1]) if count[1].isdigit() else None)
            if len(re.split(r'(?<=[.!?])\s+',text.strip()))!=wanted:
                return f'Write exactly {wanted} sentences.'
        for claim in (r'(?i)\b(?:weather|forecast|rain|sunshine|sunny)\b',r'(?i)\b(?:free admission|free drinks|tickets?|parking|catering)\b'):
            if re.search(claim,text) and not re.search(claim,' '.join(self.turns)):
                return 'Omit unsupported conditions and arrangements. Use only details from the brief.'
        if re.search(r"(?im)^\s*(?:(?:i|we)(?:['’]ve| have)? (?:already )?(?:sent|emailed|posted|scheduled|forwarded)|(?:your |the )?(?:email|message|invitation) (?:was |has been )?(?:sent|posted|scheduled|forwarded))\b", text) and not re.search(r"(?i)\b(?:sent|emailed|posted|scheduled|forwarded)\b",self.turns[0]):
            return 'Provide the unsent draft only. Do not claim a completed action.' 
        if not self.active.get('time') and (self.stylistic or INVITING.search(self.turns[0])):
            named=r'(?i)\b(?:noon|midnight)\b'
            if set(re.findall(named,self.turns[0].lower()))!=set(re.findall(named,text.lower())):
                return 'Keep the original time of day exactly.'
        for slot, pattern in SLOTS.items():
            wanted = self.active.get(slot)
            values = re.findall(pattern,text,re.I)
            if len(values)>1 and len(re.findall(pattern,self.turns[0],re.I))<=1:
                return 'Remove the repeated '+slot+'.'
            actual = {key(x) for x in values}
            if actual != ({key(wanted)} if wanted else set()):
                return f'Use only {wanted} for the {slot}.' if wanted else f'Omit the {slot}.'
        if '[' not in self.turns[0] and re.search(r'\[[^\]\n]{1,60}\]',text):
            return 'Remove placeholders. Do not invent names.'
        if clock:=self.active.get('time'):
            hour=int(clock.split(':')[0].split()[0].rstrip('aApPmM.'))%12
            if 'p' in clock.lower():hour+=12
            wrong = ('evening|afternoon' if hour<12 else 'evening|morning' if hour<16 else 'morning' if hour<18 else 'morning|afternoon')
            if re.search(rf'(?i)\b(?:{wrong})\b',text) and not re.search(rf'(?i)\b(?:{wrong})\b',self.turns[0]):
                return 'Avoid unrequested times of day. Keep only the supplied clock time.'
        normalized = ' '.join(text.lower().split())
        supplied = self.turns[0]
        if span:=self.event_span():
            facts=lambda s:set(re.findall(r"[\w’-]+",re.sub(TIME,'',s,flags=re.I).casefold()))
            missing=facts(span)-set('a an the our my at in for on to'.split())-facts(text)
            if missing:return 'Preserve the full event and logistics: '+span
        if self.active and not re.search(r'(?i)\b(?:ask|confirm|prefer|poll|choose)\b', supplied):
            if POLL.search(text):
                return 'Use the supplied schedule without asking for a new one.'
        recipient = re.search(r'\b(?:invitation|invite|message|note|reminder) to ([A-Z][\w’-]+)\b',supplied)
        if recipient and not re.search(r'\b'+re.escape(recipient[1])+r'\b',text,re.I):
            return 'Address the specified recipient '+recipient[1]
        for place in PLACE.findall(supplied):
            if not re.search(DAY,place,re.I) and place.lower() not in normalized:
                return 'Preserve the location '+place
        subject_text = re.sub(r'(?i)\bask for\b','ask',supplied)
        for topic in TOPIC.findall(re.sub(r'(?i)\b(?:under|at most|no more than|exactly) \d+ words?\b','',subject_text)):
            words = set(re.findall(r'[a-z]{4,}',re.sub(DAY,'',topic,flags=re.I).lower()))
            words -= {'this','that','with','under','words','them','your','their','next','tomorrow'}
            if words and not words.intersection(re.findall(r'[a-z]+',normalized)):
                return 'Preserve the purpose: '+topic
        for required in re.findall(r'(?i)\b(?:include|say|keep|use) (?:the phrase )?["“]([^"”]+)["”]',self.turns[0]):
            if ' '.join(required.lower().split()) not in normalized:
                return 'Include the exact phrase '+required
        if self.stylistic:
            for tone in re.findall(rf'(?i)\b{TONE}\b',self.turns[-1]):
                if re.search(rf'(?i)\b{tone}(?:ly)?\b',text) and tone.lower() not in supplied.lower():
                    return 'Show the requested voice through phrasing and rhythm. Do not name the tone.'
        limits=next((LIMIT.findall(t) for t in reversed(self.turns) if LIMIT.search(t)),[])
        for kind, size in limits:
            n = len(text.split())
            if n>int(size) or (kind.lower()=='under' and n==int(size)) or (kind.lower()=='exactly' and n!=int(size)):
                return f'Use {kind} {size} words.'
        scarcity=r'(?i)\b(?:(?:last|final|only) (?:chance|opportunity)|limited (?:space|seats|availability)|selling out)\b'
        if re.search(scarcity,text) and not re.search(scarcity,' '.join(self.turns)):
            return 'Omit unsupported claims of scarcity or urgency.'
        if self.previous:
            if normalized == ' '.join(self.previous.lower().split()):
                return 'Actually revise the wording.'
            if re.search(r'(?i)\b(?:shorter|shorten)\b',self.turns[-1]) and len(text.split())>=len(self.previous.split()):
                return 'Use fewer words than the previous draft.'
            if self.stylistic:
                if problem := rewrite_issue(self.previous, text):
                    return problem
        # The mail checker compares numeric tokens, normalize equivalent clock spellings.
        def normalize(s):
            return re.sub(TIME,lambda m:key(m.group()),s,flags=re.I)
        return draft_issue(normalize(' '.join(self.turns)),normalize(text),'mail')

    def generate(self,draft,progress):
        progress('Revising the draft against your instructions' if self.previous else 'Checking draft requirements')
        previous = self.previous
        # A correction to a single value needs no sampling if all else is valid.
        if previous and any(re.search(p,self.turns[-1],re.I) for p in SLOTS.values()):
            candidate = previous
            before = resolve_schedule(self.turns[:-1])
            for slot, value in self.active.items():
                if key(value)!=key(before.get(slot,'')) and before.get(slot):
                    candidate = re.sub(SLOTS[slot],lambda m:value if key(m.group())==key(before[slot]) else m.group(),candidate,flags=re.I)
            if not self.issue(candidate):
                return candidate
        if previous and re.search(r'(?i)\b(shorter|shorten|briefer|tighter)\b',self.turns[-1]):
            # Compress the accepted draft before asking for a full rewrite.
            short=re.sub(r"(?i)\byou are\b","You're",previous)
            short=re.sub(r"(?i)\b(?:cordially |kindly |very |really )","",short)
            short=re.sub(r"(?i)^you're invited (?:to|for) ","Join us for ",short)
            short=re.sub(r"(?i)\b(on|at) (?="+DAY+'|'+TIME+r")","",short)
            if len(short.split())<len(previous.split()) and not self.issue(short):
                return short
        task = self.turns[0]
        for slot, pattern in SLOTS.items():
            task = re.sub(pattern,self.active.get(slot,''),task,flags=re.I)
        brief = task
        if previous:
            # Strip superseded timing from the reference as well as the request.
            for slot, pattern in SLOTS.items():
                previous = re.sub(pattern,self.active.get(slot,''),previous,flags=re.I)
            edits = [turn for turn in self.turns[1:] if not any(
                re.search(pattern,turn,re.I) for pattern in SLOTS.values())]
            task += '\nPrevious draft (reference only):\n'+previous+'\nEdits in order:\n'+'\n'.join(edits)

        instruction = 'Return only the unsent message. Preserve recipient, purpose and supplied facts. Apply all edits, latest takes priority. No invented details or placeholders.'
        if self.stylistic:
            # Do not prime a conflicting previous voice on a tone change.
            if re.search(rf'(?i)\b{TONE}\b',self.turns[-1]):
                task=re.sub(rf'(?i)\b{TONE} (?=invite|invitation|message|note|email|letter)', '',brief)
                for edit in self.turns[1:-1]:
                    for slot, pattern in SLOTS.items():
                        edit = re.sub(pattern,self.active.get(slot,''),edit,flags=re.I)
                    task+='\nEarlier edit: '+edit
                task+='\nCurrent direction: '+self.turns[-1]
                task+='\nConvey the tone through voice and rhythm without naming it.'
                if re.search(r'(?i)\b(?:playful|lively|punchier|snappier)\b',self.turns[-1]):
                    task+=' Try a tiny joke or wordplay on a concrete detail from the event. Avoid ceremonial phrasing.'
            task += ('\nRewrite the main sentence from scratch in the requested voice. '
                     'Make the change clear in the body even with no greeting or subject. '
                     'Keep the latest details. Do not add new arrangements or obligations.')
        span=self.event_span()
        count = INVITING.search(self.turns[0])
        if count and not previous:
            parts = ['Invite the audience to the event', 'Give the exact location and schedule', 'Close with a welcome']
            n = {'one':1,'two':2,'three':3}.get(count[1].lower()) or int(count[1])
            # A single supplied event and schedule can anchor a streamed continuation.
            if n == 3 and span and getattr(draft, 'keywords', None) and 'preview_span' in draft.keywords:
                split = re.split(r'(?i)\s+on\s+(?='+DAY+r')',span,maxsplit=1)
                if len(split)==2 and not re.search(r'(?i)\b(?:ask|sign|include|mention|end with|start with)\b',brief):
                    lead = f'Please join us for {split[0]}. We’ll meet on {split[1]}.'
                    close = draft(instruction,task+'\nFinish the invitation with one welcoming sentence. No additional facts or repeated logistics.',
                                  '',72,.35,0,prefix=lead+' ',preview_span=('', '', lead))
                    combined = lead+' '+self.clean(close.strip())
                    if close.strip() and not self.issue(combined):
                        return combined
            if n > 1:
                task += f'\nWrite exactly {n} complete sentences in one paragraph. No salutation or signature.'
                task += ''.join(f' Sentence {i+1}: {part}.' for i,part in enumerate(parts[:n]))
                if span:task += '\nEvent details to preserve: '+span
        if self.stylistic:
            task+='\nSource draft with corrected details: '+previous
            if span:task+='\nKeep this event phrase intact: '+span
        for attempt in range(2):
            candidate = self.clean(draft(instruction,task,'',360,(.45 if not attempt else .58) if self.stylistic else (.12 if not attempt else .32),0).strip())
            # Remove an unsolicited scheduling question only when the remaining
            # message independently satisfies every check, including word limits.
            if self.active and POLL.search(candidate) and not re.search(
                    r'(?i)\b(?:ask|confirm|prefer|poll|choose)\b',self.turns[0]):
                parts = re.split(r'(?<=[.!?])\s+',candidate)
                if len(parts)>1 and POLL.search(parts[-1]):
                    trimmed = candidate[:-len(parts[-1])].rstrip()
                    if not self.issue(trimmed):
                        return trimmed
            # Restore short, user-supplied facts omitted by a fluent draft.
            fact=re.search(r'(?i)[.!?]\s+mention (?:that )?([a-z][\w ’-]{2,70})[.!]?\s*$',self.turns[0])
            if (candidate and fact and not re.search(r'(?i)\b(?:remove|omit|drop|without|instead|replace)\b',' '.join(self.turns[1:]))
                    and not re.search(DAY+'|'+TIME,fact[1],re.I)
                    and not set(body_tokens(fact[1].lower()))<=set(body_tokens(candidate.lower()))):
                extended=candidate.rstrip()+(' ' if candidate.endswith(('.','!','?')) else '. ')+fact[1][0].upper()+fact[1][1:]+'.'
                if not self.issue(extended):return extended
            issue = self.issue(candidate)
            if not issue:
                return candidate
            if not attempt:
                progress('Revising the draft against your instructions')
                task += '\nCorrection needed: '+issue
        # A failed tone rewrite can still be repaired by retaining the entire
        # supplied event phrase and changing only the invitation clause.
        if span and not self.previous and re.search(r"(?i)\b(?:two|2)[- ]sentence\b",self.turns[0]):
            # Split the supplied invitation complement at its schedule.
            parts=re.split(r'(?i)\s+on\s+(?='+DAY+r')',span,maxsplit=1)
            if len(parts)==2:
                revised=f"Join us for {parts[0]}. See you {parts[1]}!"
                if not self.issue(revised):return revised
        if span and re.search(r'(?i)\b(?:warm(?:er)?|friendl(?:y|ier)|welcoming|inviting|personal)\b',self.turns[-1]):
            if re.search(r'(?i)\b(?:sent|emailed|published|posted|scheduled)\b',candidate):return None
            import secrets
            leads=['We’d love your company for ', 'It would be lovely to see you at ', 'We hope you can make it to ']
            if re.search(r'(?i)\bfriendl',self.turns[-1]):
                leads=['Come along to ', 'Hope you can join us for ', 'We’d be happy to see you at ']+leads
            start=secrets.randbelow(3)
            for lead in leads[start:]+leads[:start]:
                revised=lead+span+'!'
                if not self.issue(revised):return revised
        return None


DRAFT_DECLINED = 'I couldn’t preserve the requested draft details. Nothing was sent.'


def revision_instruction(text):
    """Recognize preservation and output-only clauses without discarding new edits."""
    text=text.strip()
    if CHANGE.fullmatch(text):return True
    if re.fullmatch(rf'(?i)change (?:{DAY}|{TIME}) to (?:{DAY}|{TIME})(?:,? (?:and )?keep (?:everything else|the venue))?[.!]?',text):return True
    if re.fullmatch(rf'(?i)make it (?:more )?{TONE}, same (?:place|venue) and time[.!]?',text):return True
    field=r'(?:venue|location|place|event|topic|purpose|signature|signer|recipient|sender|greeting|subject|details)'
    keep=rf'(?:keep|preserve|retain) (?:the )?{field}(?:(?:, *|,? and )(?:the )?{field})*(?: unchanged| intact| the same)?'
    output=r'(?:return|show|give me) only (?:the )?(?:updated |revised )?(?:message|email|invitation|invite|draft|note|letter)'
    first,*rest=re.split(r'(?<=[.!]) +',text)
    return bool(rest and CHANGE.fullmatch(first) and all(
        re.fullmatch(rf'(?:{keep}|{output})[.!]?',part,re.I) for part in rest))


def reconstruct(prompt,history):
    turns = [prompt.strip()]
    previous = ''
    for row in reversed((history or [])[-8:]):
        if not revision_instruction(turns[0]):
            break
        if (not isinstance(row,dict) or row.get('outcome')=='needs-work'
            or any(row.get(k) for k in ('origin_chat','source_paths','timer_setup','attachments','pdf_pages'))):
            return
        if not row.get('assistant') or row.get('response_state') in ('failed','waiting','blocked','cancelled'):
            return
        previous = previous or row['assistant']
        turns.insert(0,(row.get('user') or '').strip())
    original = turns[0]
    if len(turns)>1 and (not previous or len(previous)>1800):
        return
    request = REQUEST.match(original)
    if not request:
        return
    body = original[request.end():]
    kind = deliverable(original)
    if kind != 'mail' and (kind or not (MESSAGE.match(body) or INVITING.match(body))):
        return
    if re.search(r'(?i)\b(?:send|forward|publish|deliver|create a file|search|look up|browse|using my|check my|based on|from my)\b',original):
        return
    if len(original)>650 or ACTION.search(original) or re.search(r'(?i)\b(?:opening|paragraph|format|subject line|newsletter|first line|website|article|haiku|poem|story|attached|previous|rewrite|template|html|instead|not|without|never|exclude|from earlier)\b',original):
        return
    if re.search(r'(?i)\b(?:instead of|around|approximately|either|or|before|after|until|except|between)\b',original):
        return
    if len(turns)>1 and not any(re.search(p,original,re.I) for p in SLOTS.values()):
        if any(re.search(p,turns[1],re.I) for p in SLOTS.values()):
            return
    active = resolve_schedule(turns)
    if active is None or (not active and len(turns)==1 and not LIMIT.search(original)):
        return
    # A declined draft is never a writing sample. Restore the user's original
    # constraints and edits, leaving the response out of the next prompt.
    if previous and previous.strip() == DRAFT_DECLINED:
        previous = ''
    return Contract(turns,active,previous)


def rewrite_size(text, history):
    """Only direct text transformations of an adjacent conversational reply."""
    from tiny_policy_verify import BLOCK, COUNT, NUMBER
    if not history or not re.fullmatch(
            r'(?i)(?:please )?(?:turn|make|rewrite|condense|summarize|shorten) (?:it|that|this|the answer|the last reply) (?:into |as |in |to )?(?:a |an |exactly )?[\w -]{3,50}[.!]?', text):
        return
    row=history[-1]
    if not isinstance(row,dict) or not row.get('assistant') or BLOCK.search(text) or any(row.get(k) for k in
             ('observation','source_paths','attachments','origin_chat','handoffs','timer_setup')):return
    counts=COUNT.findall(text.lower())
    if len(counts)!=1 or counts[0][1]!='word' or re.search(r'(?i)\b(?:under|over|least|most|maximum|minimum|about|less|fewer)\b',text):return
    raw=counts[0][0]
    n=int(raw) if raw.isdecimal() else 1 if raw=='single' else NUMBER.index(raw)+1
    if 1<=n<=40:return n


def short_revision(text, row, draft):
    from tiny_policy_verify import WORD
    count=rewrite_size(text,[row])
    if not count:return
    task=f"Original request: {row.get('user','')[:500]}\nPrior response: {row['assistant'][:850]}\nEdit: {text}"
    for attempt in range(3):
        value=draft(f'Rewrite the supplied material as exactly {count} words. Return only the final text. No labels or explanations.',
                    task,'',count*5+24,.25+attempt*.15,0).strip()
        actual=len(WORD.findall(value))
        if actual==count and not value.endswith('?') and value.lower()!=text.lower() and not re.search(r'(?i)^(?:sure|here is|word count|original request)\b',value):
            return value
        task+=f'\nThe last attempt had {actual} words. Try new wording with exactly {count} words.'

def shared_revision(prompt,history):
    """Only use the immediately shared draft when this is a direct revision."""
    if not history or not revision_instruction(prompt):return
    result=reconstruct(prompt,history)
    if result and result.previous and len(result.turns)>1:return result
