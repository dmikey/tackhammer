"""Standalone project instructions and Markdown slash prompts."""
from pathlib import Path
import re


def local_text(root,relative,limit=8000):
    root=Path(root).resolve()
    path=root/relative
    try:
        if path.resolve()!=path or not path.is_file() or path.stat().st_size>limit:
            return ''
        return path.read_text(encoding='utf-8').strip()
    except (OSError,UnicodeError):
        return ''


def instructions(root):
    if not root: return ''
    return (local_text(root,'.impulse/instructions.md') or local_text(root,'AGENTS.md'))[:1500]


def expand(root,prompt):
    if not root or not (match:=re.fullmatch(r'/([a-zA-Z][a-zA-Z0-9_-]{0,47})(?:\s+(.*))?',prompt,re.S)):
        return None
    template=local_text(root,'.impulse/commands/'+match[1]+'.md')
    if not template: return None
    template=re.sub(r'\A---\r?\n.*?\r?\n---\r?\n','',template,count=1,flags=re.S)
    args=match[2] or ''
    return template.replace('$ARGUMENTS',args) if '$ARGUMENTS' in template else template+'\n'+args
