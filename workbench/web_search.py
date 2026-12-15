"""Explicit public web search. Send only the approved query to a fixed origin."""
import html
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


def search(query):
    if not query.strip() or len(query)>500 or any(ord(c)<32 for c in query):
        raise ValueError('Enter a single search query of 1–500 characters.')
    url='https://www.bing.com/search?'+urllib.parse.urlencode({'format':'rss','q':query})
    request=urllib.request.Request(url,headers={'Accept':'application/rss+xml','User-Agent':'Tackhammer/1'})
    # Ignore process proxy configuration and prevent the provider from redirecting the query.
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    with opener.open(request,timeout=9) as response:
        body=response.read(196609)
    if len(body)>196608:
        raise ValueError('Search response exceeded the size limit.')
    if b'<!DOCTYPE' in body.upper() or b'<!ENTITY' in body.upper():
        raise ValueError('Unexpected search response.')
    root=ET.fromstring(body)
    references=[]
    snippets=[]
    for item in root.findall('./channel/item')[:6]:
        link=item.findtext('link','')
        parsed=urllib.parse.urlsplit(link)
        if parsed.scheme not in ('http','https') or not parsed.hostname or parsed.username or parsed.password:
            continue
        title=html.unescape(item.findtext('title','')).strip()[:130] or parsed.hostname
        description=html.unescape(re.sub('<[^>]+>','',item.findtext('description',''))).strip()[:240]
        references.append(dict(title=title,url=link))
        snippets.append(f"{title}\n{description}" if description else title)
    return dict(answer='\n\n'.join(snippets) or 'The search provider returned no results.',
                links=references,route='Web search · Bing')
