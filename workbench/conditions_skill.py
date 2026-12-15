"""Current conditions capability. Only the city is needed for this provider."""
import re
import web_search
from tool_discovery import clean_query

ID='conditions'


def location_reply(text):
    """The local Impulse topic policy can suggest a place, never grant permission."""
    place=clean_query(text)
    if not re.fullmatch(r"[\w .,'’()-]{2,90}",place) or len(place.split())>7:
        return
    if re.match(r"(?i)^(?:cancel|skip|no|stop|never|yes|ok|thanks|hello|please|build|run|show|change|create|write|what|how|don't|do not)\b",place):
        return
    from intent import likely_topic
    if likely_topic(place) or re.fullmatch(r"[A-Za-z -]+,? [A-Za-z]{2}",place):
        return place


def match(question):
    if re.search(r"(?i)\b(?:api|app|explain|teach|describe|make|create|build|learn|write|implement|fix|search|about|why)\b",question):return
    question=re.sub(r'(?i) (?:for me|please)$','',question)
    subject=(r"(?:(?:what(?:'s| is)|how(?:'s| is)|check|look up|tell me|show me|get) )?"
             r"(?:the )?(?:current |live )?(?:weather|temperature|temp|conditions outside)(?: like)?"
             r"|how (?:cold|hot|warm|windy) is it|is it (?:raining|snowing|sunny|windy)")
    when=r'(?: right now| today| now)?'
    place=r"([\w .,'’()-]{1,100}?)"
    if re.fullmatch('(?:'+subject+')'+when,question,re.I):
        return ''
    match = (re.fullmatch('(?:'+subject+')'+when+r' (?:in|for|at) '+place+when,question,re.I)
             or re.fullmatch(r'(?:weather|temperature|temp) '+place+when,question,re.I)
             or re.fullmatch(place+r' (?:weather|temperature)'+when,question,re.I))
    if match:
        value=match[1].strip()
        if re.search(r'(?i)\b(?:tomorrow|yesterday|next|last|forecast|week|tonight|patterns|data|report|history|and|like|today|now)\b',value):return
        if re.match(r'(?i)^(?:in|for|at|of|on|or)\b',value):return
        if len(value.split())<=7 and not re.search(r'\w\.\w{2,}',value):return value


def register(factory):
    return factory('Open-Meteo',match,lambda place:web_search.weather(place),
                   'Resolve location → check current conditions → verify source',
                   'Which city should I check? Include the state or country.',location_reply,True,summarize=True)
