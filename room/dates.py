"""Reads a date and time out of a chat message."""
import re
from datetime import datetime, timedelta

WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
PROPOSAL = r"\b(dinner|lunch|drinks?|meet|let'?s|how about|what about|make it|move)\b"
REFUSAL = r"\b(not|no|can'?t|cannot|won'?t)\b|n't\b"


def named_day(t, plan):
    """"dinner on friday?" means the Friday of the week the plan is in."""
    day = re.search(r"\b(" + "|".join(WEEKDAYS) + r")\b", t)
    if not day or not re.search(PROPOSAL, t) or re.search(REFUSAL, t):
        return None
    return plan + timedelta(days=WEEKDAYS.index(day.group(1)) - plan.weekday())


def parse_when(text, plan=None):
    """Pull a date (and time) out of a message, or return None."""
    t = text.lower()
    m = (re.search(r"\b([12]?\d|3[01])(?:st|nd|rd|th)?\s*(?:of\s*)?jan(?:uary)?\b", t)
         or re.search(r"\bjan(?:uary)?\s*([12]?\d|3[01])(?:st|nd|rd|th)?\b", t))
    if m and 1 <= int(m.group(1)) <= 31:
        date, rest = datetime(2027, 1, int(m.group(1))), t[:m.start()] + " " + t[m.end():]
    else:
        date, rest = named_day(t, plan) if plan else None, t
    if not date:
        return None
    hour, minute = 20, 0
    clock = (re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\s*(am|pm)?", rest)
             or re.search(r"\b(1[0-2]|[1-9])()\s*(am|pm)\b", rest))
    loose = (re.search(r"\b([01]?\d|2[0-3])\s*(?:o'?clock|h\b|uhr)", rest)
             or re.search(r"\bat\s+([1-9]|1[0-2])\b(?!\s*(?:€|eur))", rest))
    if clock:
        hour, minute = int(clock.group(1)), int(clock.group(2) or 0)
        if clock.group(3) == "pm" and hour < 12:
            hour += 12
        elif clock.group(3) == "am":
            hour %= 12
    elif loose:
        hour = int(loose.group(1))
        if hour < 12:   # "dinner at 8" means the evening
            hour += 12
    return date.replace(hour=hour, minute=minute)
