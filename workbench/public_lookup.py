"""Recover public information requests without sending a transcript or an assistant draft."""
import http.client
import json
import re
from retrieval import PRIVATE

ORG = r'(?:school|university|college|library|museum|hospital|clinic|department|city hall|courthouse|airport|hotel|restaurant|pharmacy|park|theatre|theater|center|centre|office|zoo|store|bank|station|district)'
NUMBER = r'(?:main |office |public )?(?:phone(?: number)?|telephone(?: number)?|contact number)'
ENTITY = rf"([\w .&'-]{{2,90}}? {ORG})(?: in ([\w ,.-]{{2,55}}))?"
BLOCK = re.compile(r"(?i)\b(?:personal|confidential|local|only|restricted|mobile|cell|home|direct|staff|student|employee|patient|fax|then|send|call|text|message|not|don’t|no internet|no web|no search|local only|using|from|profile|attached|file|password|account|saved|contacts|prompt|code|write|example|fictional)\b")

def eligible(req):
    return (req.get('operation') in ('chat','side') and req.get('mode')!='Literal'
            and not any(req.get(k) for k in ('scheduled_delivery','pending_tool','timer_candidate','image_notes','pdf_pages','handoffs','relative','attachments','bot_run_id')))

def directory(req):
    if not eligible(req):return
    text=req['instruction'].strip().rstrip('?.!')
    if len(text)>210 or BLOCK.search(text):return
    text=re.sub(r'(?i)^(?:(?:please|(?:can|could|would|will) you) )*(?:(?:find|get|give|tell|show|look up)(?: me)? |what(?: is|.s) )?(?:the )?', '', text)
    match=re.fullmatch(rf'(?i){NUMBER} (?:of|for|at) (?:the )?{ENTITY}',text) or re.fullmatch(rf"(?i){ENTITY}(?:'s)? {NUMBER}",text)
    if not match:return
    entity,place=match.groups()
    if PRIVATE.search(entity+' '+(place or '')) or re.search(r'\d',text):return
    if req.get('network_allowed') is not True or req.get('permissions') not in ('Auto','Ask first'):
        return dict(route='Tackhammer',answer='Internet access is off. I need a live source to verify the main number.',_receipt='waiting')
    query=entity+(' in '+place if place else '')+' phone number'
    return dict(route='Tackhammer',web_query=query,lookup_id='directory',provider='Bing and matching public pages',
                answer='Check the public listing for '+entity+' and verify its main number.',_receipt='waiting')

def recover(req,result):
    if not eligible(req) or not isinstance(result,dict) or not isinstance(result.get('answer'),str) or req.get('network_allowed') is not True or req.get('permissions') not in ('Ask first','Auto'):return
    if result.get('response_state','conversation')!='conversation' or any(result.get(k) for k in ('_receipt','mcp_card','mcp_receipt','sources','created','outputs','links','error','web_query','pending_tool','browser_goal','artifacts','files','tool_calls')):return
    answer=result.get('answer') or ''
    if not re.search(r"(?i)\b(?:i (?:can['’]t|cannot|don['’]t know|don['’]t have|am unable)|i['’]m (?:not sure|unable)|i couldn['’]t)\b",answer[:180]):return
    text=req['instruction'].strip()
    if len(text)>180 or PRIVATE.search(text) or BLOCK.search(text) or re.search(r"(?i)\b(?:you|we|i|me|they|it|this|that|he|she|his|her|their|here|nearby|people|person|lives|medical|birth|owner|user|name|family|child|location)\b",text):return
    if not re.fullmatch(r"(?i)(?:what|which|where|when|how (?:many|much|old|long)|who (?:won|invented|founded|wrote)) [\w ,.?'’-]+",text):return
    return dict(route='Tackhammer',web_query=text,provider='Bing',answer='I need a live source to verify this. Review the search terms.',_receipt='waiting')

def number(html,entity,place):
    # Match one named record, never an arbitrary number elsewhere on a directory page.
    digits=set()
    for raw in re.findall(r'\{[^{}]{1,1800}\}',html.replace('\\"','"')):
        if '"phone_number"' not in raw and '"telephone"' not in raw:continue
        try: row=json.loads(raw)
        except ValueError:continue
        if str(row.get('name','')).casefold()!=entity.casefold():continue
        if not all(isinstance(row.get(k,''),str) for k in ('city','state')):continue
        location=re.findall(r'\w+',str(row.get('city','')+' '+row.get('state','')).casefold())
        if place and not set(re.findall(r'\w+',place.casefold())).issubset(location):continue
        val=str(row.get('phone_number') or row.get('telephone',''))
        if re.fullmatch(r'(?:\+?1[ .-]?)?\(?\d{3}\)?[ .-]?\d{3}[ .-]?\d{4}',val):
            digits.add(re.sub(r'\D','',val)[-10:])
    if len(digits)==1:
        n=digits.pop()
        return n[:3]+'-'+n[3:6]+'-'+n[6:]

def lookup(req):
    from web_search import search
    from bot_page import fetch
    query=req['instruction']
    match=re.fullmatch(rf'(?i){ENTITY} phone number',query)
    if not match or not eligible(dict(req,operation='chat')) or req.get('online_approved') is not True or req.get('network_allowed') is not True or req.get('permissions') not in ('Ask first','Auto'):
        raise ValueError('Approve the public directory lookup first.')
    entity,place=match.groups()
    # Prefer the regional education namespace when supplied, with an
    # unfiltered search as a fallback. Never derive a host from a model answer.
    state=place.split()[-1].lower() if place else ''
    scoped=entity.lower().endswith(' school') and re.fullmatch('[a-z]{2}',state)
    links=[]
    if scoped:
        try:links=search(f'"{entity}" site:k12.{state}.us').get('links',[])
        except (OSError,ValueError):pass
    if not any(entity.casefold() in link['title'].casefold() for link in links):
        links=search(entity).get('links',[])
    for link in links[:2]:
        if entity.casefold() not in link['title'].casefold():continue
        try: phone=number(fetch(link['url'],limit=4_000_000),entity,place)
        except (OSError,ValueError,http.client.HTTPException):continue
        if phone:return dict(route='Public directory',answer=entity+' lists **'+phone+'** as its main phone number.',links=[link])
    return dict(route='Public directory',answer='I couldn’t verify a matching main number in these results.',links=links)
