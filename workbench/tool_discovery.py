"""Map clear conversational requests to installed Tackhammer tools.

The return value describes an action. Only the caller can dispatch read-only
workspace tools or request approval for external tools.
"""
import re

ADDRESSEE = r'(?:(?:can|could|would|will) you\s+)?(?:please\s+)?'
WEB_ACTION = r'(?:search|browse|check|look on)\s+(?:the\s+)?(?:internet|web|online)'
WEB = re.compile(r'^'+ADDRESSEE+WEB_ACTION+r'(?:\s+(?:for|about)\s+(?P<query>.+))?[?! .]*$',re.I|re.S)
LOOKUP = re.compile(r'^'+ADDRESSEE+r'(?:look up|find)\s+(?P<query>.+?)\s+(?:online|on the web|on the internet)[?! .]*$',re.I|re.S)

GIT = {
    '/status':r'(?:(?:show|check|tell) (?:me )?(?:the )?)?(?:git status|the current branch|current branch|what branch (?:am i|are we) on|what (?:is|are) (?:my |the )?(?:uncommitted|working tree) changes)',
    '/diff':r'(?:(?:show|review) (?:me )?(?:the )?)?(?:git diff|working tree diff|staged diff|working tree changes)',
    '/log':r'(?:(?:show|list) (?:me )?(?:the )?)?(?:git log|recent (?:git )?commits|commit history)',
    '/files':r'(?:show|list|browse) (?:me )?(?:the )?(?:workspace|project|repository|repo) files',
}


def clean_query(query):
    return query.strip().rstrip('?!.').strip()


def discover(message,pending=None):
    text=message.strip()
    if text.lower()=='/web' or text.lower().startswith('/web '):
        return 'web',text[4:].strip()
    git = re.fullmatch(ADDRESSEE+r'(?:(?:run|show|check|get|inspect) (?:me )?(?:the )?)?git (status|diff|log)(?: (?:for|in) (?:this|the) (?:repo|project))?[!.?]*',text,re.I)
    if git: return 'workspace','/'+git[1].lower()
    match=WEB.fullmatch(text) or LOOKUP.fullmatch(text)
    if match:
        return 'web',clean_query(match['query'] or '')
    if re.fullmatch(ADDRESSEE+r'(?:search online|do a web search)[?! .]*',text,re.I):
        return 'web',''
    if text.lower() in ('/search','/search in workspace'):
        return 'search',''
    for command,pattern in GIT.items():
        if re.fullmatch(ADDRESSEE+pattern+r'[?! .]*',text,re.I):
            return 'workspace',command
    read=re.fullmatch(ADDRESSEE+r'(?:read|open|show (?:me )?the contents of)\s+[`"]?([\w./@+-]+\.[\w]+(?:#cell=\d+|:\d+(?:-\d+)?)?)[`"]?[?!. ]*',text,re.I)
    if read:
        return 'workspace','/read '+read[1]
    search=re.fullmatch(ADDRESSEE+r'(?:search|find)\s+(?:(?:the\s+)?(?:workspace|repo(?:sitory)?|codebase)\s+(?:for\s+)?(?P<first>.*?)|(?P<last>.*?)\s+in\s+(?:the\s+)?(?:workspace|repo(?:sitory)?|codebase))[?!. ]*',text,re.I)
    if search:
        return 'search',clean_query(search['first'] or search['last'] or '')
    if pending not in ('web','search') or text.startswith('/'):
        return None
    if re.fullmatch(r'(?:no|no thanks|never mind|nevermind|cancel|forget it|stop|skip it|don.t search|cancel (?:that|the search))[?!. ]*',text,re.I):
        return 'cancel',''
    if re.match(r'^(?:actually\b|instead\b|what model\b|which model\b|what can you do\b)',text,re.I):
        return None
    if not text or len(text)>500 or '\n' in text or '\r' in text:
        return None
    explicit=re.fullmatch(r'(?:search for|look up|search about|find information on)\s+(.+)',text,re.I)
    if explicit:
        return pending,clean_query(explicit[1])
    if re.match(r"^(?:hello|hi|hey|yo|thanks?|thank you|good (?:morning|afternoon|evening)|ok(?:ay)?|sure|yes|no|please|can (?:you|we)|could you|would you|let.s|create|make|write|fix|edit|run|explain|tell me|help|don.t|do not|stop|cancel|i (?:want|need))\b",text,re.I):
        return None
    from intent import likely_topic
    if re.search(r'\w',text) and likely_topic(text):
        return pending,clean_query(text)
    return None


def inventory(has_workspace,online=True):
    tools=['recurring chat follow-ups while Tackhammer is open (/schedule every 15 minutes check progress, /schedule list, edit, pause, resume, remove). Only direct user requests create timers. Never claim a timer was saved without a receipt', 'Bash in an Apple VM (requires an explicit command)']
    if online: tools.insert(0,"web search (asks for a query and approval)")
    if has_workspace:
        tools += ['workspace search', 'source reads', 'Git status, diff and log', 'reviewable file patches']
    return '; '.join(tools)

def select_action(message):
    """High precision intent hints. Never authorizes execution."""
    text=' '.join(message.lower().split())
    if not text or re.search(r"\b(?:don.t|do not|never|instead of|avoid|without|cancel|stop|ignore)\b",text):
        return 'chat'
    if re.match(r'^(?:please )?(?:explain|teach|how (?:do|does|can|would|to)|what (?:is|does) (?:a |an |the )?(?:git |bash|shell|terminal|commit|diff)|hello\b|hi\b|hey\b|thanks\b|do you understand)',text):
        return 'chat'
    # Resolve the requested operation before broad nouns like "files" or "branch".
    # Advice and hypothetical questions must not be turned into tool requests.
    if re.match(r"^(?:why (?:do|would|should)|what (?:would|happens)|can you explain|describe how|what is the (?:idea|meaning|purpose|difference)|how is .+ different from|is .+ (?:the same as|equivalent to))\b",text):
        return 'chat'
    if re.search(r'\b(?:terminal|shell|bash|command line)\b',text) and re.search(
            r'\b(?:print|output|invoke|execute|issue|run)\b',text):
        return 'bash'
    if re.search(r'\b(?:mention|mentions|refer to|reference|import|include|use|contain|call)s?\b',text) and re.search(
            r'\b(?:files|modules|documents|tests|scripts|sources|classes)\b',text):
        return 'search'
    if re.search(r'\b[\w/-]+\.[\w]{1,12}\b',text) and re.search(
            r'\b(?:say|says|verbatim|inside|text of|text in|written in|full text|contents of)\b',text):
        return 'read'
    if re.search(r'\b(?:edits?|changes?|staging|index|commit|working copy|source|code|git|lines?)\b',text) and re.search(
            r'\b(?:before (?:and|vs\.?|versus) after|additions?|deletions?|insertions?|removed lines?|inserted lines?|delta|inline changes?|side by side)\b',text):
        return 'diff'
    if re.search(r'\b(?:git|repository|repo|commit|checkout)\b',text) and re.search(
            r'\b(?:snapshots|chronology|timeline|commit dates|past versions)\b',text):
        return 'log'
    # Changes and attribution take precedence over the resource being listed.
    if re.search(r'\b(?:who|author|committer)\b',text) and re.search(
            r'\b(?:landed|committed|authored|merged|pushed)\b',text):
        return 'log'
    if re.search(r'\b(?:git|worktree|working tree|branch|paths?|files?|repo|checkout)\b',text) and re.search(
            r'\b(?:local modifications?|changed locally|local changes?|uncommitted|unstaged|staged|untracked)\b',text):
        if not re.search(r'\b(?:diff|patch|hunks?|side by side|line by line)\b',text):
            return 'status'
    if re.search(r'\b(?:documents|assets|resources|scripts|sources|guides|templates)\b',text) and re.search(
            r'\b(?:which|enumerate|inventory|listing|list|available|exist|checked in)\b',text):
        return 'files'
    if re.search(r'\b(?:online|internet|web|google|bing)\b',text) and re.search(r'\b(?:look|find|check|search|google|browse|fetch|get|look up)\b',text):
        return 'web'
    if re.search(r'\b(?:run|execute|launch|invoke)\b',text):
        return 'bash'
    direct=discover(message)
    if direct:
        tool,arg=direct
        return arg.split()[0][1:] if tool=='workspace' else tool
    if re.search(r'\b(?:grep|locate|references?|defined|definition|implemented|usages?|calls?|declared|symbol|method)\b',text):
        return 'search'
    if re.search(r'\b(?:print|view|read|open|show|display|contents?|cat|inspect)\b',text) and re.search(r'(?:[\w/-]+\.\w{1,12}|dockerfile|makefile|gemfile|procfile|readme|license)\b',text):
        return 'read'
    if re.search(r'\b(?:diffs?|hunks?|patch(?:es)?|line by line|compare|added lines|removed lines|lines? did|line changes)\b',text):
        return 'diff'
    if re.search(r'\b(?:commits|changesets?|revisions?|history|committed|git log|(?:last|latest|recent|previous|newest) commit)\b',text):
        return 'log'
    if re.search(r'\b(?:branch|dirty|modified|uncommitted|unstaged|staged|untracked|worktree|working tree|pending changes|git status|changed files|files changed|awaiting commit)\b',text):
        return 'status'
    if re.search(r'\b(?:files|folders|filenames|paths|tree|directory|directories|repo contents)\b',text) and re.search(r'\b(?:list|show|enumerate|what|which|browse|print|display)\b',text):
        return 'files'
    if re.search(r'\b(?:search|find|where)\b',text) and re.search(r'\b(?:code|project|repo|source|workspace|module)\b',text):
        return 'search'
    return None
