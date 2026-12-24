"""Verify a tracker item through a discovered read-only MCP tool."""

import json
import re
from urllib.parse import urlsplit


SEARCH_LIMIT = 25
REFERENCE_LINE = re.compile(r'Tackhammer ref: th-[A-Za-z0-9_-]+')


def _arguments(tool, mode, ref, item):
    schema = tool.get('schema')
    if not isinstance(schema, dict) or not isinstance(schema.get('properties'), dict):
        return None
    fields = schema['properties']
    if mode == 'get':
        key = next((name for name in ('id', 'issueId', 'taskId', 'identifier')
                    if name in fields), None)
        arguments = {key: ref} if key else None
    else:
        arguments = dict(query=item['title'], team=item['team'], limit=SEARCH_LIMIT)
    required = schema.get('required', [])
    if (arguments and arguments.keys() <= fields.keys() and isinstance(required, list)
            and all(isinstance(key, str) and key in arguments for key in required)):
        return arguments
    return None


def _lookup(exchange, index, mode, kind, ref, item):
    name = f'{mode}_{kind}' if mode == 'get' else f'list_{kind}s'
    discovery = exchange(index, kind='discover', query=f'{name} {mode} {kind} by title id team')
    tools = discovery.get('tools') if isinstance(discovery, dict) else None
    if not isinstance(tools, list):
        return None
    candidates = [tool for tool in tools if isinstance(tool, dict) and tool.get('name') == name]
    if len(candidates) != 1:
        return None
    tool = candidates[0]
    digest = tool.get('digest')
    if tool.get('read_only') is not True or not isinstance(digest, str) or not digest:
        return None
    arguments = _arguments(tool, mode, ref, item)
    if arguments is None:
        return None
    result = exchange(index, kind='call', name=name, digest=digest, arguments=arguments)
    if not isinstance(result, dict) or result.get('failed') is not False:
        return None
    output = result.get('output')
    data = json.loads(output) if isinstance(output, str) else output
    if isinstance(data, dict) and 'structuredContent' in data:
        return data['structuredContent']
    return data


def _team(record):
    team = record.get('team')
    return team.get('name') if isinstance(team, dict) else team


def _receipt(record):
    identifier, url = record.get('identifier') or record.get('id'), record.get('url')
    if not isinstance(identifier, str) or not identifier.strip() or not isinstance(url, str):
        return None
    parsed = urlsplit(url)
    if parsed.scheme not in ('https', 'http') or not parsed.hostname or parsed.username is not None:
        return None
    return dict(record, identifier=identifier)


def _results(data, kind):
    if isinstance(data, dict):
        page = data.get('pageInfo') or {}
        if not isinstance(page, dict):
            return None
        next_page = data.get('hasNextPage', page.get('hasNextPage'))
        if (data.get('hasNextPage') is True or page.get('hasNextPage') is True
                or data.get('truncated') or data.get('nextCursor')
                or (next_page is not False and data.get('cursor'))):
            return None
        data = data.get(f'{kind}s')
    if isinstance(data, list) and len(data) < SEARCH_LIMIT and all(isinstance(row, dict) for row in data):
        return data
    return None


def _get(exchange, index, kind, ref, item):
    row = _lookup(exchange, index, 'get', kind, ref, item)
    if isinstance(row, dict) and isinstance(row.get(kind), dict):
        row = row[kind]
    if isinstance(row, dict) and ref in (row.get('id'), row.get('identifier'), row.get('uuid')):
        return row
    return None


def _matches(row, item):
    return (isinstance(row, dict) and row.get('title') == item['title']
            and _team(row) == item['team'] and isinstance(row.get('description'), str)
            and row['description'].split() == item['description'].split())


def _possible_match(row, item):
    if row.get('title') != item['title'] or _team(row) not in (None, item['team']):
        return False
    description = row.get('description')
    if not isinstance(description, str):
        return True
    # A list entry can omit the end of a long description, including its marker.
    text = ' '.join(description.split()).removesuffix('…').removesuffix('...').rstrip()
    return ' '.join(item['description'].split()).startswith(text)


def readback(exchange, index, ref, item):
    """Return a verified record, or None when the tracker cannot establish it.

    With a known id, fetch exactly that item. Without one, require a unique,
    complete match to the marker-bearing description in the scoped search.
    """
    if not isinstance(item, dict):
        return None
    title, description, team = (item.get(key) for key in ('title', 'description', 'team'))
    if not all(isinstance(value, str) and value.strip() for value in (title, description, team)):
        return None
    kind = item.get('kind', 'issue')
    if kind not in ('issue', 'task') or (ref is not None and (not isinstance(ref, str) or not ref.strip())):
        return None
    if ref is None and not REFERENCE_LINE.fullmatch(description.strip().splitlines()[-1].strip()):
        return None

    try:
        if ref:
            row = _get(exchange, index, kind, ref, item)
            return _receipt(row) if _matches(row, item) else None

        rows = _results(_lookup(exchange, index, 'list', kind, ref, item), kind)
        if rows is None:
            return None
        candidates = [row for row in rows if _possible_match(row, item)]
        if len(candidates) != 1:
            return None
        row = candidates[0]
        if not _matches(row, item) or _receipt(row) is None:
            ref = row.get('identifier') or row.get('id') or row.get('uuid')
            if not isinstance(ref, str) or not ref.strip():
                return None
            row = _get(exchange, index, kind, ref, item)
        return _receipt(row) if _matches(row, item) else None
    except (OSError, ValueError, EOFError, RuntimeError):
        return None
