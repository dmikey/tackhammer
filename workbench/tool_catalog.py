"""In-process tool discovery. Retrieval is advisory and cannot grant access."""
from functools import lru_cache
import re

# Name, availability, internal search text, and small public usage hint.
CARDS=(
 ('environment','local','cached SDK compiler toolchain runtime versions offline','/environment · inspect the VM tool cache'),
 ('debug','project','diagnose failure compiler error debug code modules','/debug · check the project in the offline VM'),
 ('format-check','project','format indent whitespace style newline','/format-check · check source whitespace'),
 ('stop-preview','local','stop server shutdown local preview','/stop-preview · close the local preview'),
 ('status','project','git status working tree modified files branch','/status · current Git changes'),
 ('diff','project','git compare changes patch staged unstaged lines','/diff · inspect line changes'),
 ('serve','project','preview local web server port node.js rust golang VM browser','/serve PORT · preview an offline guest server'),
 ('commit','project','git commit staged files local repository','/commit subject · commit staged files locally'),
 ('versions','local','artifact changes version history timeline','/versions · inspect artifact revisions'),
 ('log','project','git history recent commits revisions','/log · recent commits'),
 ('read','project','read file contents lines source path','/read path · inspect a file'),
 ('search','project','find search implementation code symbols functions repository','/search query · find source'),
 ('files','project','list files folders directories project','/files · list source files'),
 ('bash','local','shell terminal run command bash script','/bash command · run in the VM'),
 ('web','online','web search news internet lookup information online','/web query · search online'),
 ('browser','online','browser open website navigate inspect click web page forms','/browser URL · open the browser'),
 ('email','local','email newsletter draft campaign HTML mail preview','/email format | subject | message · unsent draft'),
 ('schedule','local','schedule reminder repeating recurring task timer every interval','/schedule every 15 minutes message · chat timer while open'),
 ('wiki','library','offline encyclopedia wikipedia article reference','/wiki topic · offline articles'),
 ('image','local','draw paint picture image illustration generate artwork render','/image description · request local artwork'),
 ('skills','local','available skills instructions plugins profiles','/skills · installed skills'),
 ('agents','local','agent profiles specialist roles agents','/agents · available roles'),
 ('data','local','spreadsheet workbook csv xlsx rows columns table','Attach CSV or XLSX and ask a question'),
)
@lru_cache(maxsize=1)
def index():
    from vectors import encoder
    model=encoder()
    return model.encode([c[2] for c in CARDS]) if model else None

def search(query,workspace=False,online=False,library=False,allowed=None):
    text=' '.join(query[:500].casefold().split())
    scopes={'local'}
    if workspace: scopes.add('project')
    if online: scopes.add('online')
    if library: scopes.add('library')
    candidates=[(i,c) for i,c in enumerate(CARDS) if c[1] in scopes and (allowed is None or c[0] in allowed)]
    if not candidates or not text: return []
    tokens=set(re.findall('[a-z0-9]+',text))-set('can could you do me with the for a an what tools use how to i my in'.split())
    if not tokens: return []
    try:
        from vectors import encoder
        matrix=index()
        sims=matrix@encoder().encode([text])[0] if matrix is not None else None
    except (ImportError,OSError,ValueError): sims=None
    ranked=[]
    for i,(name,_,tags,hint) in candidates:
        overlap=len(tokens.intersection(tags.split()))
        score=(float(sims[i]) if sims is not None else 0)+min(.5,.24*overlap)+.35*(name in tokens)
        if score>=.4 or overlap:
            ranked.append((score,name,hint))
    ranked.sort(reverse=True)
    return [(name,hint) for score,name,hint in ranked[:3] if score>=ranked[0][0]-.27]

def lookup(text,request):
    from offline_library import DEFAULT
    return search(text,bool(request.get('root')),request.get('network_allowed') is True,DEFAULT.is_file())

def hints(text,request):
    return ' · '.join(hint for _,hint in lookup(text,request)) or 'Use /tools followed by a task to find a matching tool.'
