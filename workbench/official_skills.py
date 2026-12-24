"""Install instruction files from the bundled registry only. Never execute server code."""
import asyncio
import hashlib
import os
import re
import tempfile
import profiles


def digest(data):
    return hashlib.sha256(data).hexdigest()


def state(target, provider):
    """A marker grants replacement only while the installed bytes are unchanged."""
    directory=target.parent
    disabled=directory/'SKILL.md.disabled'
    if (directory.resolve()!=directory or target.is_symlink() or disabled.is_symlink()
            or disabled.exists() or (directory/'.managed').is_symlink()):
        return 'local'
    if not target.exists():
        return None
    if not target.is_file() or target.stat().st_size>65535:
        return 'local'
    fingerprint=digest(target.read_bytes())
    if profiles.read(directory,'.managed')!=provider+' '+fingerprint:
        return 'local'
    return fingerprint


def write(target,data,replace):
    with tempfile.NamedTemporaryFile(dir=target.parent,delete=False) as f:
        temp=target.parent/f.name
        try:
            f.write(data)
            f.close()
            if replace:
                os.replace(temp,target)
            else:
                os.link(temp,target)
        finally:
            temp.unlink(missing_ok=True)


async def sync(client,entry,*,refresh=False):
    totals=dict(installed=0,updated=0,current=0,preserved=0,unavailable=0)
    async def one(spec):
        name=spec['name']
        if not re.fullmatch(profiles.NAME,name):
            return 'unavailable'
        target=profiles.HOME/'skills'/name/'SKILL.md'
        provider=entry['id']
        before=state(target,provider)
        if before=='local':
            return 'preserved'
        if before==spec['sha256'] and not refresh:
            return 'current'
        data=await asyncio.wait_for(client.read_resource(spec['uri']),timeout=6)
        if len(data.contents)!=1:
            return 'unavailable'
        text=getattr(data.contents[0],'text',None)
        if not isinstance(text,str) or '\x00' in text:
            return 'unavailable'
        raw=text.encode()
        if (len(raw)>65535 or digest(raw)!=spec['sha256']
                or profiles.parse(text,'skill')[0]!=name):
            return 'unavailable'
        if state(target,provider)!=before:
            return 'preserved'
        if before==spec['sha256']:
            return 'current'
        target.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        if state(target,provider)!=before:
            return 'preserved'
        write(target,raw,before is not None)
        write(target.parent/'.managed',(provider+' '+digest(raw)).encode(),True)
        return 'updated' if before else 'installed'

    for spec in entry.get('skills',[]):
        try:
            result=await one(spec)
        except Exception:
            # One malformed or unavailable resource must not invalidate the tool list.
            result='unavailable'
        totals[result]+=1
    return 'Skills · '+', '.join(f'{n} {k}' for k,n in totals.items() if n)
