"""Local civil time from the OS, independent of conversation history."""
from datetime import datetime, timezone
import re


def match(text):
    found = re.fullmatch(
        r"(?i)(?:what time is it|what(?:'s| is) (?:the |my )?(?:current |local )?(?:time|date)"
        r"|what(?:'s| is) today's date|what day is (?:it|today)|current time|time now|today's date)"
        r"(?: (?:now|today|right now|here|locally|in utc|utc))?", text)
    if found:
        return 'UTC' if text.upper().endswith('UTC') else 'local'


def read(zone):
    now = datetime.now(timezone.utc)
    if zone != 'UTC':
        now = now.astimezone()
    return dict(answer=now.strftime('%A, %B %d, %Y at %H:%M %Z'), route='System clock')


def register(factory):
    return factory('System clock',match,read,'Read the system date, time and zone','',
                   local=True,summarize=True)
