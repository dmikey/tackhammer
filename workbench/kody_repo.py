"""Create-only public GitHub snapshots through Kody's org-scoped Git API."""
import json
import os
import re
import subprocess
import tempfile
from urllib.parse import urlsplit

from kody_package import unpack

ORG = r'[a-z0-9][a-z0-9-]{0,63}'
ENDPOINT = re.compile(r'https://kody\.codes/mcp\?org=('+ORG+')')
SOURCE = re.compile(r'https://github\.com/[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}')
REV = re.compile(r'\b[0-9a-f]{40}\b')
TARGET = re.compile(r'@('+ORG+r')/([a-z0-9][a-z0-9-]{0,63})(?![\w/-])')


def requested(text):
    return bool(re.search(r'(?i)\bkody\b',text) and re.search(r'(?i)\b(?:push|copy|mirror|snapshot|import)\b',text)
                and re.search(r'(?i)\b(?:github|git|source|snapshot|repo|repository)\b',text))


def plan(text):
    from kody_mcp import DISCOVERY
    if DISCOVERY.search(text) or re.search(r"(?i)\b(?:never|not|avoid|instead|publicly|overwrite|replace|delete|force|only explain|dry run)\b",text):
        return None
    sources = SOURCE.findall(text)
    revisions = REV.findall(text)
    targets = TARGET.findall(text)
    if not re.search(r'(?i)\bprivate\b',text) or any(len(x)!=1 for x in [sources,revisions,targets]):
        return None
    org,name = targets[0]
    return dict(source=sources[0].removesuffix('.git'),revision=revisions[0],org=org,name=name)


def route(text,tools,call,receipt):
    spec=plan(text)
    if not spec:
        return 'To copy a public GitHub snapshot to a new private Kody repo, specify its GitHub URL, full commit SHA and @organization/repo. No changes made.'
    if not {'api','search'} <= tools.keys():
        return 'Kody needs search and API access for Git repositories.'
    result=call(kind='call',name='api',digest=tools['api']['digest'],arguments={},repoSnapshot=spec,
                bindings={k:tools[k]['digest'] for k in ('api','search')})
    if not isinstance(result,dict) or 'repoStatus' not in result:
        return 'I couldn’t verify the repository. Check Kody before trying again.'
    if receipt is not None:
        receipt['_receipt']=result['repoStatus']
        if result['repoStatus']=='verified':
            receipt['mcp_card']=result['repoCard']
    return result['output']


def git(directory,*args,header=None,author=None):
    # No local credential helpers, hooks, rewrite rules, traces or inherited tokens.
    env=dict(PATH='/usr/bin:/bin',HOME=directory,GIT_CONFIG_NOSYSTEM='1',GIT_CONFIG_GLOBAL='/dev/null',
             GIT_TERMINAL_PROMPT='0',GIT_ALLOW_PROTOCOL='https',GIT_NO_REPLACE_OBJECTS='1')
    if header:
        env.update(GIT_CONFIG_COUNT='1',GIT_CONFIG_KEY_0='http.extraHeader',GIT_CONFIG_VALUE_0=header)
    if author:
        for role in ('AUTHOR','COMMITTER'):
            env['GIT_'+role+'_NAME']=author['name']
            env['GIT_'+role+'_EMAIL']=author['email']
    p=subprocess.run(['/usr/bin/git','-c','http.followRedirects=false','-c','core.hooksPath=/dev/null',*args],
                     cwd=directory,env=env,capture_output=True,timeout=60)
    if p.returncode:
        raise ValueError('Git operation failed')
    return p.stdout.decode().strip()


def remote_params(remote):
    url=remote['remote']
    u=urlsplit(url)
    if u.scheme!='https' or not u.hostname or u.username is not None or u.query or u.fragment or u.port not in (None,443):
        raise ValueError()
    header=remote['git_extra_header']
    if not header or '\n' in header or '\r' in header:
        raise ValueError()
    return url,header


async def perform(client,packet,descriptor,review,event,target):
    def reply(text,status='failed',**kwargs):
        return json.dumps(dict(repoStatus=status,output=text,**kwargs))
    d=packet['repoSnapshot']
    endpoint=ENDPOINT.fullmatch(target)
    if not endpoint or endpoint[1]!=d.get('org'):
        return reply('Connect the official Kody MCP URL with ?org= for the requested organization. No changes made.')
    if (not SOURCE.fullmatch(d['source']) or not REV.fullmatch(d['revision']) or not re.fullmatch(ORG,d['name'])
            or packet['name']!='api' or packet['arguments']!={} or
            packet.get('bindings')!={k:descriptor(k)['digest'] for k in ('api','search')}):
        return reply('The source or tools changed. No changes made.')
    if not review('once'):
        return reply('Skipped. No repository created.','cancelled')
    async def api(op,**params):
        r=await client.call_tool('api',dict(operationId=op,params=params))
        return unpack(r.model_dump(mode='json',by_alias=True,exclude_none=True))
    name=d['name']
    label='@'+d['org']+'/'+name
    async def find():
        return [x for x in (await api('repoList'))['repos'] if x['name']==name]
    changed=False
    phase='check Kody capabilities'
    try:
        event('Kody · checking repository tools and workspace')
        ops=['repoList','repoCreate','repoGetGitRemote','metaGetCurrentUser']
        result=await client.call_tool('search',{'entity':['capability:'+op for op in ops]})
        data=result.model_dump(mode="json",by_alias=True,exclude_none=True)
        content=' '.join(block.get('text','') for block in data.get('content',[]))
        if data.get('isError') or not all('capability:'+op in content for op in ops) or 'Error resolving' in content:
            raise ValueError()
        phase='verify the organization'
        if (await api('metaGetCurrentUser'))['org']['slug']!=d['org']:
            raise ValueError()
        if await find():
            return reply(label+' already exists. I left it untouched.')
        with tempfile.TemporaryDirectory() as directory:
            phase='fetch the public GitHub revision'
            event('Git · fetching the approved source tree')
            git(directory,'init','--bare','--quiet')
            git(directory,'fetch','--quiet','--no-tags','--depth=1',d['source']+'.git',d['revision'])
            if git(directory,'rev-parse','FETCH_HEAD')!=d['revision']:
                raise ValueError()
            tree=git(directory,'rev-parse','FETCH_HEAD^{tree}')
            files=len(git(directory,'ls-tree','-r',tree).splitlines())
            if not files:raise ValueError()
            event('Kody · creating a new private repository')
            phase='confirm repository creation'
            changed=True
            created=await api('repoCreate',name=name,description='Snapshot of '+d['source']+' at '+d['revision'])
            rid=created['repo_id']
            async def privacy():
                rows=await find()
                if len(rows)!=1 or rows[0]['repo_id']!=rid or rows[0]['visibility']!='private':
                    raise ValueError()
            phase='verify private visibility'
            await privacy()
            phase='obtain temporary Git access'
            remote=await api('repoGetGitRemote',repo_id=rid,scope='write')
            if remote['repo_id']!=rid or remote['name']!=name or remote['scope']!='write':
                raise ValueError()
            url,header=remote_params(remote)
            def transfer(*args):
                return git(directory,*args,header=header)
            phase='confirm an empty remote'
            if transfer('ls-remote',url):raise ValueError()
            commit=git(directory,'commit-tree',tree,'-m','Snapshot of '+d['source']+' at '+d['revision'],author=remote['git_author'])
            phase='confirm the Git push'
            event('Git · pushing one snapshot without history')
            transfer('push','--quiet',url,commit+':refs/heads/main')
            phase='verify the remote commit and tree'
            event('Kody · checking the uploaded source and privacy')
            with tempfile.TemporaryDirectory() as check:
                git(check,'init','--bare','--quiet')
                git(check,'fetch','--quiet','--no-tags',url,'HEAD',header=header)
                if (git(check,'rev-parse','FETCH_HEAD')!=commit or git(check,'rev-parse','FETCH_HEAD^{tree}')!=tree
                        or git(check,'rev-list','--count','FETCH_HEAD')!='1'):
                    raise ValueError()
                git(check,'fsck','--full','--no-dangling',commit)
            await privacy()
            message=f'Verified {files} files in the private Kody repository {label}.'
            item=dict(title=label,status='Private',reference=commit[:10],subtitle=f'{files} files · Git tree verified',
                      metadata='Source commit '+d['revision'][:10],url=None)
            card=dict(server='Kody',action='Git repository',items=[item],remaining=0,
                      details=json.dumps(dict(**d,tree=tree,commit=commit,repo_id=rid),indent=2))
            return reply(message,'verified',repoCard=card)
    except Exception:
        suffix='Check '+label+' before retrying. I didn’t repeat the write.' if changed else 'No repository was created.'
        return reply('I couldn’t '+phase+'. '+suffix)
