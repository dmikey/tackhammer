"""Local composition only. No recipients, tracking pixels or mail transport."""
from base64 import b64encode
from email.message import EmailMessage
from email.policy import SMTP
from html import escape
import json,re
from urllib.parse import urlsplit
from specialist_intent import predict

# Explicit choices are authoritative. Free-form descriptions can use the local adapter.
TYPES={'gmail draft':'personal','personal':'personal','reply':'personal','newsletter':'digest',
       'news blast':'news','announcement':'news','campaign':'launch','product launch':'launch',
       'event invitation':'invite','invitation':'invite','review':'request'}
STYLES={
    'personal':('','reply','', '#19554b'),
    'digest':('Newsletter','read','Read the full story','#15584f'),
    'news':('Announcement','details','View the update','#254485'),
    'launch':('In focus','explore','Explore the details','#703d78'),
    'invite':('Invitation','register','View event details','#8c391b'),
    'request':('For review','review','Review the details','#334962')}
HELP='Use /email format | subject | message. Add a fourth field with an optional HTTPS link. You can include paragraphs and bullet points in the message.'
def select(kind,home,loader):
    explicit=TYPES.get(kind.casefold())
    if explicit: return explicit
    if (home/'workbench/lora-mail/adapter/adapters.safetensors').is_file():
        try:
            obj=predict(loader,'mail','Email format and CTA JSON.\n'+kind,28)
            key=obj.get('style')
            if isinstance(key,str) and key in STYLES and obj.get('cta')==STYLES[key][1]: return key
        except (OSError,ValueError,RuntimeError): pass
    return None

def content(body):
    pieces=[]
    listing=False
    for raw in body.splitlines():
        line=raw.strip()
        if not line: continue
        bullet=line.startswith(('- ','* ','• '))
        if listing and not bullet: pieces.append('</ul>')
        if bullet and not listing: pieces.append('<ul style="margin:0 0 18px;padding-left:23px">')
        listing=bullet
        if bullet: pieces.append('<li style="margin-bottom:7px">'+escape(line[2:])+'</li>')
        elif line.startswith('## '): pieces.append('<h2 style="font-size:20px;line-height:1.3;margin:24px 0 10px">'+escape(line[3:])+'</h2>')
        else: pieces.append('<p style="margin:0 0 16px">'+escape(line)+'</p>')
    return ''.join(pieces)+('</ul>' if listing else '')

def draft(text,home,loader):
    def reply(answer,**kw): return dict(answer=answer,route='Local email draft',**kw)
    args=[s.strip() for s in text.partition(' ')[2].split('|')]
    if len(args) not in (3,4) or not all(args[:3]): return reply(HELP)
    kind,subject,body=args[:3]
    link=args[3] if len(args)>3 else ''
    return render(kind,subject,body,link,home,loader)

def render(kind,subject,body,link,home,loader):
    def reply(answer,**kw): return dict(answer=answer,route='Local email draft',**kw)
    if len(kind)>160 or len(subject)>200 or len(body)>30000 or re.search(r'[\x00-\x1f\x7f]',subject+kind):
        return reply('Use a single-line subject under 200 characters and a message up to 30,000 characters.')
    if link:
        try:
            url=urlsplit(link)
            valid=url.scheme=='https' and url.hostname and url.port != 0 and url.username is None and url.password is None and not re.search(r'[\s\\\x00-\x1f]',link)
        except ValueError: valid=False
        if not valid: return reply('Use an HTTPS destination without spaces or credentials.')
    style=select(kind,home,loader)
    if style is None: return reply('Choose a personal reply, newsletter, news blast, campaign, event invitation or review. '+HELP)
    label,_,cta,accent=STYLES[style]
    personal=style=='personal'
    marketing=style in ('launch','digest','news','invite')
    button=''
    if link:
        safe=escape(link)
        button=f'<p><a href="{safe}">{safe}</a></p>' if personal else f'<table role="presentation" border="0" cellpadding="0" cellspacing="0"><tr><td bgcolor="{accent}" style="padding:14px 22px;border-radius:6px"><a href="{safe}" style="color:#ffffff;font-weight:bold;text-decoration:none">{cta}</a></td></tr></table>'
    header='' if personal else f'<p style="font-size:12px;font-weight:bold;letter-spacing:2px;text-transform:uppercase;color:{accent};margin:0 0 14px">{label}</p><h1 style="margin:0 0 22px;font-size:31px;line-height:1.17">{escape(subject)}</h1>'
    footer='<p style="border-top:1px solid #dce3df;padding-top:16px;font-size:13px;color:#58625e">[Sender address] &nbsp;·&nbsp; [Unsubscribe link]</p>' if marketing else ''
    preheader=escape(' '.join(body.split())[:120])
    headline_font = 'Georgia,serif' if style in ('digest','invite') else 'Arial,sans-serif'
    header=header.replace('font-size:31px;',f'font-family:{headline_font};font-size:31px;')
    if style=='invite':
        header='<div style="text-align:center">'+header+'</div>'
    markup=f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{escape(subject)}</title></head>
<body style="margin:0;background:#f5f6f4">
<div style="display:none;max-height:0;overflow:hidden">{preheader}</div>
<table role="presentation" width="100%" cellspacing="0" cellpadding="0"><tr><td align="center" style="padding:24px 10px">
<!--[if mso]><table role="presentation" width="620" cellpadding="0" cellspacing="0"><tr><td><![endif]-->
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:620px;background:white;border-top:5px solid {accent}">
<tr><td style="padding:32px;text-align:left;font:16px/1.55 Arial,sans-serif;color:#1e2c28">
{header}{content(body)}{button}{footer}
</td></tr></table>
<!--[if mso]></td></tr></table><![endif]-->
</td></tr></table></body></html>"""
    plain=body+('\n\n'+(cta+' ' if cta else '')+link if link else '')
    if marketing: plain+='\n\n[Sender address] · [Unsubscribe link]'
    msg=EmailMessage(policy=SMTP)
    msg['Subject']=subject
    msg['X-Unsent']='1'
    msg.set_content(plain)
    msg.add_alternative(markup,subtype='html')
    note='Replace the sender address and unsubscribe placeholders before sending.' if marketing else 'Review the draft before sending.'
    return reply(f'**Unsent {label.lower() or "email"} draft** · {note}\n\n# {subject}\n\n{plain}',
                 email_draft=b64encode(msg.as_bytes()).decode(),email_html=markup)

# Compare creation with competing intents before asking a writer for copy.
from functools import lru_cache

INTENTS={
    'compose':('draft a newsletter','write a newsletter','create a newsletter','write a newsletter for my subscribers','draft an email campaign and preview it in the browser',
               'create an HTML newsletter','compose a promotional email','prepare a monthly digest',
               'make a newsletter and show me the preview','design a mailer for customers'),
    'other':('what is a newsletter','how do I write an email newsletter','find newsletters online',
             'open the browser and read my email','build a newsletter signup form','show an existing newsletter',
             'explain how to preview HTML in a browser','write an email parser in Python','unsubscribe from a newsletter')}

@lru_cache(maxsize=1)
def prototypes():
    from vectors import encoder
    return encoder().encode([s for group in INTENTS.values() for s in group])

def inbox_request(text):
    """Distinguish the requested deliverable from a signup page or mail app."""
    if len(text)>1800 or re.search(r"(?i)\b(?:do not|don.t|never|send|publish|unsubscribe|(?:sign[ -]?up|contact|subscription) form|landing page|website|web page|web app|parser|email (?:app|client|editor|builder|validation|field|input|capture)|source code)\b",text):
        return False
    return bool(re.match(r"(?i)^(?:(?:please|can you|could you|would you|help me) )*(?:draft|design|build|create|make|compose|write|prepare)\b",text.strip())
                and re.search(r"(?i)\b(?:html[ -](?:marketing |welcome |promotional |product |launch |responsive )*(?:e-?mail|newsletter|mailer)|(?:e-?mail|newsletter|mailer)(?: template)? in html|marketing email|email campaign|welcome email|promotional email)\b",text))


def compose_intent(text):
    if inbox_request(text):return True
    text=re.sub(r'(?i)\bnews[\s-]+letter\b','newsletter',text.strip())
    if (len(text)>1800 or not re.search(r'(?i)\b(newsletter|email campaign|promotional email|email digest|mailer)\b',text)
            or re.search(r"(?i)^(?:/|@|\$|how (?:can|do|would|to)|what |why )|\b(?:don.t|never|do not|instead of|unsubscribe|sign[ -]?up form|source code)\b",text)):
        return False
    from vectors import encoder
    model=encoder()
    if not model: return False
    brief=re.split(r'(?i)\s+(?:for|about|on|with|covering)\s+',text,maxsplit=1)[0]
    scores=prototypes()@model.encode([text[:500],brief[:160]]).T
    scores=scores.max(axis=1)
    n=len(INTENTS['compose'])
    return max(scores[:n])>=.48 and max(scores[:n])>max(scores[n:])+.025

def compose(text,home,loader):
    from run import generate
    from specialist_output import decoded
    model,tok=loader(False,coding=True)
    messages=[dict(role='system',content=(
        'Write the finished email itself in plain text. First line: a specific short subject. '
        'Then a blank line. Open with a concrete reader benefit, useful detail or scene. Match the voice, audience and length requested. '
        'Use short paragraphs, optional ## headings and - bullets for scanning. Close with a single useful action. '
        'Make all information readable without interaction or images. No forms or scripts. '
        'If there is no topic, write a sample newsletter about a five-minute Friday desk reset. Give a matching subject and one specific tip. '
        'Use only facts from the brief. No invented dates, discounts, URLs, signatures or placeholders. '
        'No commentary, HTML, or discussion of browser actions. The app renders the preview.')),
        dict(role='user',content=text)]
    limit=760 if re.search(r'(?i)\b(?:detailed|long|in.depth|full.length|comprehensive)\b',text) else 380
    row=generate(model,tok,messages,'stream',limit)
    copy=decoded(tok.decode(row['ids'])).strip()
    subject,_,body=copy.partition('\n')
    subject=re.sub(r'(?i)^subject(?: line)?\s*:\s*','',subject.strip('#* ')).strip('* ')
    if (not subject or not body.strip() or len(row['ids'])>=limit
        or re.search(r"(?i)I (?:cannot|can't|am unable)|as an AI",copy)):
        return dict(answer='I couldn’t finish the draft. What topic and audience should I use?',route='Email writer')
    kind=next((kind for pattern,kind in [
        (r'\b(?:invitation|invite|rsvp)\b','invite'),(r'\b(?:campaign|marketing|promotional|launch)\b','campaign'),
        (r'\bannouncement\b','announcement'),(r'\b(?:welcome|personal|reply)\b','personal')]
        if re.search(pattern,text,re.I)),'newsletter')
    links=list(dict.fromkeys(url.rstrip('.,;)') for url in re.findall(r'https://[^\s<>"\x27]+',text)))
    link=links[0] if len(links)==1 and links[0] not in body and re.search(r'(?i)\b(?:cta|button|link to|register at)\b',text) else ''
    result=render(kind,subject,body.strip(),link,home,loader)
    if result.get('email_html'):
        result['email_preview']=bool(re.search(r'(?i)\b(preview|browser|render)\b',text)
            and not re.search(r"(?i)\b(no|without|skip|don.t|do not)\s+(?:a |the |open |show )*(preview|browser)",text))
    return result
