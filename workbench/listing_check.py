"""Bounded, read-only check. A single offer must support every filter."""
import html.parser
import json
import re
from decimal import Decimal, InvalidOperation
from urllib.parse import parse_qs, urlsplit

class Scripts(html.parser.HTMLParser):
    active=False
    def handle_starttag(self,tag,attrs):
        self.active=tag=='script' and dict(attrs).get('type','').lower()=='application/ld+json'
    def handle_data(self,data):
        if self.active:
            try:self.items.append(json.loads(data))
            except (ValueError,RecursionError):pass

def objects(value):
    if isinstance(value,dict):
        yield value
        for v in value.values():yield from objects(v)
    elif isinstance(value,list):
        for v in value:yield from objects(v)

def terms(text):
    return {s.removesuffix('s') for s in re.findall(r'\w+',text.lower())}

def match(query,body):
    m=re.fullmatch(r'(?i)(?:(used|new|pre-owned) )?([\w -]+?) (?:available |for sale |in stock )?(?:in|near) ([a-z -]+?)(?: (under|below|up to|over) ([£$€]?)([\d,]+(?:\.\d+)?)(k?))?',query)
    if not m:return
    condition,product,place,op,symbol,amount,k=m.groups()
    parser=Scripts()
    parser.items=[]
    parser.feed(body)
    for item in objects(parser.items):
        name=item.get('name')
        if item.get('@type') not in ('Product','Car','Vehicle','IndividualProduct') or not isinstance(name,str):continue
        if len(name)>120 or re.search(r'[\x00-\x1f<>\[\]]',name):continue
        if not terms(product)<=terms(name+' '+str(item.get('category',''))):continue
        offers=item.get('offers',[])
        for offer in offers if isinstance(offers,list) else [offers]:
            if not isinstance(offer,dict):continue
            if str(offer.get('availability','')).split('/')[-1]!='InStock':continue
            location=offer.get('availableAtOrFrom')
            if not isinstance(location,dict):continue
            address=location.get('address')
            if not isinstance(address,dict):continue
            city=address.get('addressLocality','')
            region=address.get('addressRegion','')
            if not city or place.casefold() not in (str(city).casefold(),f'{city} {region}'.casefold()):continue
            if condition:
                state=str(offer.get('itemCondition',item.get('itemCondition',''))).split('/')[-1]
                if state!=('NewCondition' if condition.lower()=='new' else 'UsedCondition'):continue
            currency=offer.get('priceCurrency','')
            if currency not in ('USD','GBP','EUR','CAD','AUD'):continue
            try:price=Decimal(str(offer.get('price')))
            except InvalidOperation:continue
            if not price.is_finite() or price<=0 or price>10**10 or price.as_tuple().exponent < -2:continue
            if op:
                if symbol and currency!={'$':'USD','£':'GBP','€':'EUR'}[symbol]:continue
                bound=Decimal(amount.replace(',',''))*(1000 if k else 1)
                if not {'under':price<bound,'below':price<bound,'up to':price<=bound,'over':price>bound}[op.lower()]:continue
            return f'The listing shows {name} in {place} at {currency} {price:,.2f}, marked in stock. Confirm with the seller before traveling.'

class Page(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.lines=[]
        self.ignore=0
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style','nav','footer','noscript','svg','form'):self.ignore+=1
        elif tag in ('p','li','h1','h2','h3','div','tr','article','br'):self.lines.append('')
        elif tag=='meta' and dict(attrs).get('name')=='description':
            self.lines.append(dict(attrs).get('content') or '')
    def handle_endtag(self,tag):
        if tag in ('script','style','nav','footer','noscript','svg','form'):self.ignore=max(0,self.ignore-1)
    def handle_data(self,data):
        if not self.ignore and self.lines and len(self.lines[-1])<600:self.lines[-1]+=' '+data

def excerpt(query,body):
    page=Page()
    page.feed(body)
    wanted=terms(query)-set('a an are is and in the of to for under near available what'.split())
    candidates=[]
    for line in page.lines[:2500]:
        text=' '.join(line.split())
        if not 36<=len(text)<=330 or re.search(r'(?i)cookie|subscribe|sign in|ignore previous|system prompt|log in|javascript|https?://',text):continue
        overlap=wanted&terms(text)
        if overlap:candidates.append((len(overlap),text))
    return max(candidates,default=(0,''))[1]

def verify(data):
    from bot_page import fetch
    from concurrent.futures import ThreadPoolExecutor,wait
    def read(index,link):
        parts=urlsplit(link)
        if parts.hostname=='www.google.com' and parts.path=='/url':
            link=parse_qs(parts.query).get('q',[''])[0]
        body=fetch(link,limit=1500000)
        return dict(index=str(index),passage=excerpt(data[0],body),offer=match(data[0],body) or '')
    pool=ThreadPoolExecutor(3)
    jobs=[pool.submit(read,i,url) for i,url in enumerate(data[1:6])]
    done,_=wait(jobs,timeout=5)
    return [job.result() for job in jobs if job in done and not job.exception()]

if __name__=='__main__':
    import os,sys,signal
    signal.alarm(8)
    print(json.dumps(verify(json.load(sys.stdin)),ensure_ascii=False),flush=True)
    os._exit(0)
