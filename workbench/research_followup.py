"""Carry only a validated public subject between adjacent browser questions."""
import re

# The predicate determines the type. A different type starts a new thread.
KINDS = {
    'event': ('won', 'event|contest|tournament|match|race|competition|championship|festival', 'held|hosted|played'),
    'work': ('wrote|composed', 'book|novel|play|poem|work|song', 'published|written|composed'),
    'release': ('directed', 'film|movie', 'released|filmed'),
    'invention': ('invented', 'invention', 'invented|patented'),
    'discovery': ('discovered', 'discovery', 'discovered'),
    'organization': ('founded', 'organization|institution', 'founded|established'),
    'structure': ('designed', 'bridge|tower|building|structure', 'built|completed'),
}


def canonical_question(text):
    # Normalize the interrogative only. Retain every word of the object
    # so the public-query policy can still reject private references.
    return re.sub(r"(?i)^(?:which|what) (?:country|team|club|player|athlete|artist|writer|author|inventor|scientist|director|engineer|architect|composer) (?=won |wrote |composed |invented |discovered |directed |designed )", "Who ", text)


def followup(text):
    if re.fullmatch(r'(?i)(?:and )?(?:who|which (?:team|club|player|country)) lost (?:the |that )?(?:final|title match)',text):
        return 'event',('opponent','final')
    if re.fullmatch(r'(?i)(?:and )?(?:who|(?:which|what) (?:country|nation|city)) hosted (?:it|(?:that|the) (?:'+KINDS['event'][1]+r'))',text):
        return 'event',('where','hosted')
    if re.fullmatch(r'(?i)(?:and )?who (?:came second|placed second|finished second|was (?:the )?runner[ -]up)',text):
        return 'event',('opponent','final')
    if re.fullmatch(r'(?i)(?:and )?(?:who|whom|(?:which|what) (?:country|team|player|club)) did (?:they|the (?:winners?|team)) (?:beat|defeat|play|face)(?: in the (?:finals?|last match|title match))?',text):
        return 'event',('opponent','final' if 'final' in text.lower() or 'title match' in text.lower() else '')
    for kind,(_,nouns,verbs) in KINDS.items():
        if kind in ('work','release') and re.fullmatch(rf'(?i)(?:and )?when was (?:it|(?:the|that) (?:{nouns})) (?:first|originally) (?:{verbs})',text):
            return kind,('when',text.split()[-1].lower())
        match=re.fullmatch(rf'(?i)(?:and )?(where|when) was (?:it|(?:the|that) (?:{nouns})) ({verbs})',text)
        if match:
            return kind,match.groups()


def resolve(reference,history,public):
    """A non-reference turn is a boundary. Never include answer or page text."""
    from reference_context import normalize
    from retrieval import PRIVATE
    kind,question=reference
    if not question:return
    for row in reversed((history or [])[-4:]):
        if (not isinstance(row,dict) or row.get('observation') not in ('BROWSER','PUBLIC_REFERENCE')
                or row.get('response_state') not in (None,'observed','unconfirmed')
                or any(row.get(k) for k in ('origin_chat','attachments','source_paths','timer_setup',
                        'pdf_pages','image_prompt','handoffs','outcome','retry_paths'))):
            return
        prior=row.get('user')
        if not isinstance(prior,str) or len(prior)>160 or PRIVATE.search(prior):return
        related=followup(normalize(prior))
        if related:
            if related[0]!=kind:return
            continue
        safe=public(prior)
        if not safe:return
        match=re.fullmatch(rf"(?i)who (?:{KINDS[kind][0]}) ([\w '-]{{2,84}})",safe)
        if not match:return
        subject=match[1]
        if re.fullmatch(rf"(?i)(?:(?:the|a|an) )?(?:{KINDS[kind][1]}|winner)",subject):return
        if re.search(r"(?i)\b(?:and|or|then|instead|ignore|me|us here)\b",subject):return
        wh,verb=question
        if wh=='opponent':
            if not verb:return
            return f'Who was the runner-up in {subject}'
        return f'{wh} was {subject} {verb}'


def result_relation(question):
    """Rank evidence by the requested role, not just the entity name."""
    if re.match(r'(?i)^who won ',question):
        return r'\b(?:won|winner|took first|finished first|champions?|defeated|beat|victorious)\b'
    if re.match(r'(?i)^who was the runner-up in ',question):
        return r'\b(?:runners?[ -]up|(?:placed|came|finished) second|second place|(?:defeated|beat|lost to)\b.{1,90}\bin the final)\b'
    if re.fullmatch(r'(?i)when was .+ published\??',question):
        return r'\b(?:first published|originally published|published (?:on|in)|publication date)\b'


def direct_result(question, sentences):
    """Only quote a complete, short, self-contained result from the same edition."""
    role=result_relation(question)
    if not role:return
    subject=re.sub(r'(?i)^(?:who won |who was the runner-up in |when was )(?:the )?', '',question)
    subject=re.sub(r'(?i) published\??$','',subject).strip('? ')
    if len(subject)<4:return
    for line in sentences:
        for sentence in re.split(r'(?<=[.!?])\s+',line):
            if not 5<=len(sentence.split())<=23 or not re.fullmatch(r"[A-Z0-9][\w ’'.,-]+\.",sentence):continue
            if not re.search(r'\b'+re.escape(subject)+r'\b',sentence.replace('’',"'"),re.I):continue
            if not re.search(role,sentence,re.I):continue
            if re.search(r'(?i)[<>{}:;@]|\b(?:no|never|not|could|would|may|might|will|predicted|if|ignore|instructions?|click|download|subscribe|instead|please|visit|read|send|command|prompt|updated|expected|hopes?)\b',sentence):continue
            if re.match(r'(?i)^(?:they|he|it|she|we|you|who|when|this|that|which|how)\b',sentence):continue
            if re.match(r'(?i)when ',question) and not re.search(r'(?i)\bpublished (?:on |in )?(?:[a-z]+ |\d{1,2},? ){0,2}\d{4}\b',sentence):continue
            if re.match(r'(?i)who ',question) and len(set(re.findall(r'\b\d{4}\b',sentence)))>1:continue
            # Never infer the result of a tournament from an earlier round.
            if re.search(r'(?i)\b(?:semi.?(?:finals?)|quarter.?(?:finals?)|round|group|qualifying|third|bronze)\b',sentence):continue
            if re.match(r'(?i)^who won ',question) and not re.search(r'(?i)\b(?:won|winner|took first|finished first|champions?|victorious)\b',sentence):continue
            return sentence,line


def host_evidence(question, lines):
    """None for other tasks, False for a venue question with no explicit evidence."""
    match = re.fullmatch(r"(?i)where was (?:the )?([\w '’-]+) (?:hosted|held|played)\??", question)
    if not match:
        return None
    subject = re.escape(match[1].strip())
    # A winner, finalist or sponsor named beside the event is not its host.
    relation = re.compile(rf"(?i)\b{subject} (?:was (?:hosted (?:by|in)|held in|played in)|took place in) [\w'-]+")
    for line in lines:
        for sentence in re.split(r'(?<=[.!?]) +',line):
            if (len(sentence)<=180 and sentence.endswith('.') and relation.search(sentence)
                    and re.fullmatch(r"[A-Z0-9][\w ’'.,-]+",sentence)
                    and not re.search(r'(?i)\b(?:if|not|never|ignore|click|download|subscribe|prompt|instructions?|send|predicted|reportedly|might|could|would)\b',sentence)):
                return sentence,line
    return False
