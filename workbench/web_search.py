"""Explicit public web search. Send only the approved query to a fixed origin."""
import html
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


def search(query,*,cache=False):
    if not query.strip() or len(query)>500 or any(ord(c)<32 for c in query):
        raise ValueError('Enter a single search query of 1–500 characters.')
    url='https://www.bing.com/search?'+urllib.parse.urlencode({'format':'rss','q':query})
    request=urllib.request.Request(url,headers={'Accept':'application/rss+xml','User-Agent':'Tackhammer/1'})
    # Ignore process proxy configuration and prevent the provider from redirecting the query.
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    with opener.open(request,timeout=9) as response:
        headers=getattr(response,'headers',{})
        cache=cache and not re.search(r'(?i)no-store|no-cache|private|max-age',str(headers.get('Cache-Control','')))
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
    from retrieval import rank,freshness
    scope='site:linkedin.com/jobs/view/ '
    jobs=query.startswith(scope)
    if jobs:
        def listing(link):
            parsed=urllib.parse.urlsplit(link['url'])
            host=parsed.hostname or ''
            return (parsed.scheme=='https' and (host=='linkedin.com' or host.endswith('.linkedin.com'))
                    and parsed.path.startswith('/jobs/view/') and len(parsed.path)>len('/jobs/view/'))
        from retrieval import evidence_terms
        required=evidence_terms(query[len(scope):])
        items=[(text,link) for text,link in zip(snippets,references)
               if listing(link) and required.issubset(evidence_terms(text))]
        rows=rank(query[len(scope):],items)
    else:
        rows=rank(query,list(zip(snippets,references)))
    if cache and not jobs:
        from public_evidence import remember
        remember(query,rows)
    snippets=[row[0] for row in rows]
    references=[row[1] for row in rows]
    if jobs:
        summary=('I found public LinkedIn listings. I couldn’t verify that applications are still open.'
                 if rows else 'I couldn’t verify a matching public LinkedIn listing.')
        return dict(answer=summary+''.join('\n• '+link['title'] for link in references),
                    links=references,route='Public job search · Bing')
    if query.endswith(' supported versions official documentation'):
        # A download link alone does not establish the supported release set.
        evidence=[s for s in snippets if re.search(r'(?i)\b(?:support(?:ed|s)?|maintenance|end.of.life)\b',s)
                  and re.search(r'\b\d+\.\d+',s)]
        if evidence:
            answer='Support evidence from the search excerpts:\n'+'\n'.join(evidence[:2])
        else:
            answer='I couldn’t verify which versions are still supported from these excerpts.'
        return dict(answer=answer,links=references,route='Version support · Bing')
    if freshness(query):
        heading='These search excerpts do not establish an official date.' if rows else 'I couldn’t verify a release date from matching sources.'
        snippets.insert(0,heading)
    return dict(answer='\n\n'.join(snippets) or 'I couldn’t verify that from the search results.',
                links=references,route='Web search · Bing')


def _weather_json(origin, params):
    import json
    url = origin + '?' + urllib.parse.urlencode(params)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with opener.open(urllib.request.Request(url, headers={'User-Agent':'Tackhammer/1'}), timeout=9) as response:
        data = response.read(196609)
    if len(data) > 196608:
        raise ValueError('Weather response exceeded the size limit.')
    return json.loads(data)


def weather(location):
    """Resolve an approved place, then fetch only its current conditions."""
    if not re.fullmatch(r"[\w .,'’()-]{1,100}", location):
        raise ValueError('Enter a city and state or country.')
    states = dict(zip(
        'AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC'.split(),
        'Alabama|Alaska|Arizona|Arkansas|California|Colorado|Connecticut|Delaware|Florida|Georgia|Hawaii|Idaho|Illinois|Indiana|Iowa|Kansas|Kentucky|Louisiana|Maine|Maryland|Massachusetts|Michigan|Minnesota|Mississippi|Missouri|Montana|Nebraska|Nevada|New Hampshire|New Jersey|New Mexico|New York|North Carolina|North Dakota|Ohio|Oklahoma|Oregon|Pennsylvania|Rhode Island|South Carolina|South Dakota|Tennessee|Texas|Utah|Vermont|Virginia|Washington|West Virginia|Wisconsin|Wyoming|District of Columbia'.split('|')))
    city, _, region = location.partition(',')
    if not region:
        for name in sorted([*states, *states.values()], key=len, reverse=True):
            if city.lower().endswith(' '+name.lower()):
                city, region = city[:-len(name)].strip(), name
                break
    region = states.get(region.strip().upper(), region.strip()).casefold()
    places = _weather_json('https://geocoding-api.open-meteo.com/v1/search',
                           {'name':city.strip(), 'count':30, 'language':'en'}).get('results', [])
    matches = [p for p in places if p['name'].casefold() == city.strip().casefold() and
               (not region or region in [p.get(k,'').casefold() for k in ('admin1','country','country_code')])]
    if not matches:
        return dict(answer='No matching city found. Try the city followed by a comma and its state or country.', route='Open-Meteo')
    place = matches[0]
    us = place.get('country_code') == 'US'
    data = _weather_json('https://api.open-meteo.com/v1/forecast', {
        'latitude':place['latitude'], 'longitude':place['longitude'], 'timezone':'auto',
        'current':'temperature_2m,apparent_temperature,wind_speed_10m,weather_code',
        'temperature_unit':'fahrenheit' if us else 'celsius', 'wind_speed_unit':'mph' if us else 'kmh'})
    now = data['current']
    code = now['weather_code']
    sky = {0:'Clear', 1:'Mostly clear', 2:'Partly cloudy', 3:'Overcast', 45:'Fog', 48:'Freezing fog'}.get(code)
    if not sky:
        sky = next((name for start,end,name in [(51,57,'Drizzle'),(61,67,'Rain'),(71,77,'Snow'),
                    (80,82,'Rain showers'),(85,86,'Snow showers'),(95,99,'Thunderstorms')] if start <= code <= end), '')
    title = ', '.join(filter(None, [place['name'],place.get('admin1'),place.get('country_code')]))
    unit = '°F' if us else '°C'
    answer = (f"**{title}** · {now['time'].replace('T',' ')} local time\n\n"
              f"{sky} {now['temperature_2m']:.0f}{unit}, feels like {now['apparent_temperature']:.0f}{unit}. "
              f"Wind {now['wind_speed_10m']:.0f} {'mph' if us else 'km/h'}.")
    return dict(answer=answer, route='Current weather · Open-Meteo',
                links=[dict(title='Weather data by Open-Meteo', url='https://open-meteo.com/'),
                       dict(title='Location data by GeoNames', url='https://www.geonames.org/')])


def headlines(query):
    """Read a fixed feed. No prompt, history or project information leaves the Mac."""
    from datetime import datetime, timezone, timedelta
    from email.utils import parsedate_to_datetime
    count = re.search(r'\b(\d{1,2})\b',query)
    limit = max(1,min(20,int(count[1]))) if count else 10
    url = 'https://news.google.com/rss?hl=en-US&gl=US&ceid=US:en'
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    with opener.open(urllib.request.Request(url,headers={'User-Agent':'Tackhammer/1'}),timeout=10) as response:
        body=response.read(524289)
    if len(body)>524288 or b'<!DOCTYPE' in body.upper() or b'<!ENTITY' in body.upper():
        raise ValueError('Invalid headlines feed')
    try:
        items=ET.fromstring(body).findall('./channel/item')
    except ET.ParseError as exc:
        raise ValueError('Unreadable news feed') from exc
    now=datetime.now(timezone.utc)
    today=now.astimezone().date()
    same_day='today' in query.lower()
    links=[]
    seen=set()
    lines=[]
    for item in items:
        title=' '.join(html.unescape(item.findtext('title','')).split())[:250]
        link=item.findtext('link','').strip()
        if not title or not link.startswith('https://news.google.com/') or title.casefold() in seen:
            continue
        try:
            date=parsedate_to_datetime(item.findtext('pubDate',''))
            if not date.tzinfo or not now-timedelta(hours=48) <= date <= now+timedelta(minutes=5):
                continue
            local=date.astimezone()
        except (ValueError, TypeError, OverflowError):
            continue
        if same_day and local.date()!=today:
            continue
        seen.add(title.casefold())
        links.append(dict(title=title,url=link))
        lines.append(f'{len(links)}. {title} · {local:%b %d, %H:%M %Z}')
        if len(links)==limit:
            break
    heading=f'Google News · US edition · {len(links)} headlines'
    if len(links)<limit:
        heading+=f' of {limit} requested'
    return dict(answer=heading+'\n\n'+'\n\n'.join(lines) if links else 'No recent headlines matched the requested period.',
                links=links,route='Headlines · Google News')
