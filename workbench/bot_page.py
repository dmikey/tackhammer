"""One user-pinned static page per run. No authentication, scripts or redirects."""
import http.client
import ipaddress
import json
import re
import socket
import ssl
import sys
from urllib.parse import urlsplit


def destination(url):
    if len(url)>500 or not url.isascii() or re.search(r'[\x00-\x20\x7f?#\\]',url):
        raise ValueError('Use a public HTTPS URL without query parameters.')
    parts=urlsplit(url)
    host=parts.hostname or ''
    if (parts.scheme!='https' or host!=parts.netloc.lower() or
            not re.fullmatch(r'(?:[a-z0-9-]+\.)+[a-z]{2,63}',host) or
            host.endswith(('.local','.internal','.localhost','.home','.lan'))):
        raise ValueError('Choose a public HTTPS page without credentials or ports.')
    return host,parts.path or '/'


def fetch(url, *, limit=500000):
    host,path=destination(url)
    # Connect only to the approved resolution. TLS still checks the original host.
    addresses=[ipaddress.ip_address(a[4][0]) for a in socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)]
    if not addresses or any(not a.is_global or a.is_multicast or a.is_reserved or
                            getattr(a,'ipv4_mapped',None) for a in addresses):
        raise PermissionError('The bot can only read public addresses.')
    ip=next((a for a in addresses if a.version==4),addresses[0])
    ctx=ssl.create_default_context()
    with socket.create_connection((str(ip),443),timeout=8) as sock, ctx.wrap_socket(sock,server_hostname=host) as tls:
        tls.sendall(f'GET {path} HTTP/1.1\r\nHost: {host}\r\nUser-Agent: Tackhammer/1\r\nAccept: text/html\r\nConnection: close\r\n\r\n'.encode('ascii'))
        with http.client.HTTPResponse(tls) as response:
            response.begin()
            if response.status!=200 or response.headers.get_content_type()!='text/html':
                raise ValueError(f'Page returned HTTP {response.status}. Use a direct public HTML URL.')
            data=response.read(limit+1)
            if len(data)>limit: raise ValueError('Page exceeds the size limit.')
            return data.decode('utf-8','replace')


def inspect(url):
    destination(url)
    print(json.dumps(dict(bot_step='page',url=url)),file=sys.__stdout__,flush=True)
    if json.loads(sys.stdin.readline()).get('bot_allowed') is not True:
        raise PermissionError('Review this bot’s Internet and page permissions.')
    try:
        html=fetch(url)
    except http.client.HTTPException as error:
        raise ValueError('Could not read the public page.') from error
    print(json.dumps(dict(bot_page=html)),file=sys.__stdout__,flush=True)
    text=json.loads(sys.stdin.readline()).get('text')
    if not text:raise ValueError('No page text was verified. Check permissions or inspect it interactively.')
    return url+'\n'+page_metadata(html)+'\n'+text


def page_metadata(html):
    """Small source-only audit. No link follows, scripts, cookies or extra requests."""
    from html.parser import HTMLParser
    from collections import Counter

    class Audit(HTMLParser):
        title = ''
        capturing = False
        def __init__(self):
            super().__init__()
            self.counts = Counter()
            self.meta = {}

        def handle_starttag(self, tag, attrs):
            fields = dict(attrs)
            self.counts[tag] += 1
            if tag == 'title':
                self.capturing = True
            elif tag == 'meta':
                name = (fields.get('name') or fields.get('property') or '').lower()
                if name in ('description','robots','og:title','og:description'):
                    self.meta[name] = (fields.get('content') or '')[:220]
            elif tag == 'link' and 'canonical' in (fields.get('rel') or '').lower().split() and fields.get('href'):
                self.counts['canonical'] += 1
            elif tag == 'img' and 'alt' not in fields:
                self.counts['missing alt'] += 1

        def handle_endtag(self, tag):
            if tag == 'title':
                self.capturing = False

        def handle_data(self, data):
            if self.capturing:
                self.title = (self.title + data)[:120]

    audit = Audit()
    audit.feed(html)
    audit.close()
    stats = ', '.join(f'{k}: {audit.counts[k]}' for k in ('h1','h2','canonical','img','missing alt'))
    fields = {'title':audit.title, **audit.meta}
    return 'Static HTML only · '+stats+'\n'+'\n'.join(k+': '+' '.join(v.split()) for k,v in fields.items() if v.strip())
