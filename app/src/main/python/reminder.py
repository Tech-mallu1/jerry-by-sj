"""Reminders: "remind me to drink water at 3 pm", "remind me to stretch after 5 minutes".

parse() turns the sentence into {text, at_ms, rel_s, h, m, abs}; the phone schedules it (Reminders.kt) and, for a clock time,
can also set a clock-app alarm labelled with the topic. Nothing here touches the phone.
"""
import re
import time
import datetime

_NUMW = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
         "nine": 9, "ten": 10, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "forty five": 45, "sixty": 60,
         "ഒന്ന്": 1, "രണ്ട്": 2, "മൂന്ന്": 3, "നാല്": 4, "അഞ്ച്": 5, "പത്ത്": 10, "പതിനഞ്ച്": 15, "ഇരുപത്": 20, "മുപ്പത്": 30}
_UNIT = {"s": 1, "sec": 1, "second": 1, "seconds": 1, "സെക്കൻഡ്": 1, "സെക്കന്റ്": 1,
         "m": 60, "min": 60, "mins": 60, "minute": 60, "minutes": 60, "മിനിറ്റ്": 60, "മിനിട്ട്": 60, "മിനിറ്റിൽ": 60,
         "h": 3600, "hr": 3600, "hrs": 3600, "hour": 3600, "hours": 3600, "മണിക്കൂർ": 3600, "മണിക്കൂറിൽ": 3600,
         "day": 86400, "days": 86400, "ദിവസം": 86400}

_WORD = r"(?:\d+(?:\.\d+)?|forty five|[a-z]+|[ഀ-ൿ]+)"
_REL = re.compile(r"\b(?:after|in|within)\s+(?:(half an?)\s+hour|(" + _WORD + r")\s*(" + "|".join(sorted(_UNIT, key=len, reverse=True)) + r")\b)", re.I)
_REL_ML = re.compile(r"(\d+|" + "|".join(k for k in _NUMW if re.match(r"[ഀ-ൿ]", k)) + r")\s*(മിനിറ്റ്|മിനിട്ട്|മണിക്കൂർ|സെക്കൻഡ്|സെക്കന്റ്)\S*\s*(?:കഴിഞ്ഞ്|കഴിഞ്ഞു|ശേഷം|കഴിയുമ്പോൾ)")
_CLOCK = re.compile(r"\b(?:at|by|for|around)?\s*(\d{1,2})\s*(?:[:.]\s*(\d{2}))?\s*(a\.?\s?m\.?|p\.?\s?m\.?)?(?!\w)", re.I)
_AT = re.compile(r"\b(?:at|by|around)\s+(\d{1,2})(?:\s*[:.]\s*(\d{2}))?\s*(a\.?\s?m\.?|p\.?\s?m\.?|o'?clock)?(?!\w)", re.I)
_BARE = re.compile(r"\b(\d{1,2})\s*[:.]\s*(\d{2})\s*(a\.?\s?m\.?|p\.?\s?m\.?)?(?!\w)|\b(\d{1,2})\s*(a\.?\s?m\.?|p\.?\s?m\.?)(?!\w)", re.I)
_LEAD = re.compile(r"^\s*(?:please\s+)?(?:can you\s+|could you\s+)?(?:set\s+(?:a\s+|an\s+)?reminder\s*(?:for|to|about|of)?|add\s+(?:a\s+)?reminder\s*(?:for|to|about)?|reminder\s*(?:for|to|about)?|remind\s+(?:me\s+)?(?:to\s+|about\s+|of\s+)?)", re.I)

LIST_RE = re.compile(r"\b(?:show|list|read|what(?:'s| are| is)?|tell)\b.*\breminders?\b|\bmy reminders\b|^reminders$|റിമൈൻഡറുകൾ", re.I)
CANCEL_RE = re.compile(r"\b(?:cancel|delete|remove|clear|stop)\b.*\breminders?\b|\breminders?\b.*\b(?:cancel|delete|remove)\b", re.I)


def is_reminder(raw):
    low = (raw or "").lower()
    return bool(re.search(r"\bremind(?:er|ers)?\b|ഓർമ്മിപ്പി|ഓർമിപ്പി|റിമൈൻഡർ", low))


def _hm(h, m, mer):
    h = int(h)
    m = int(m or 0)
    mer = (mer or "").lower().replace(".", "").replace(" ", "")
    if mer.startswith("p") and h < 12:
        h += 12
    elif mer.startswith("a") and h == 12:
        h = 0
    if h > 23 or m > 59:
        return None
    return h, m


def _next_at(h, m, has_mer, now):
    """The next time the clock shows h:m (if no am/pm was said and h is 1..12: the nearer of the two)."""
    base = now.replace(second=0, microsecond=0)
    cands = []
    hs = [h] if (has_mer or h > 12 or h == 0) else [h % 12, h % 12 + 12]
    for hh in hs:
        t = base.replace(hour=hh, minute=m)
        if t <= now:
            t += datetime.timedelta(days=1)
        cands.append(t)
    if not has_mer and len(cands) == 2:               # "at 3" means the afternoon, not 3 in the night
        day = [c for c in cands if c.hour >= 6]
        cands = day or cands
    return min(cands)


def parse(raw, now=None):
    """-> {'text','at_ms','abs','h','m','rel_s','say_when'} or None when there is no time in it."""
    s = (raw or "").strip()
    s = re.sub(r"^(?:(?:hey|ok|okay|eda|edi)\s+)?jerry[ ,]*", "", s, flags=re.I)
    now = now or datetime.datetime.now()
    s = s.replace("“", '"').replace("”", '"')
    rest = s
    rel_s = 0
    h = m = None
    has_mer = False
    when = ""

    mr = _REL.search(rest)
    if mr:
        if mr.group(1):
            rel_s = 1800
        else:
            n, unit = mr.group(2).lower(), mr.group(3).lower()
            try:
                num = float(n) if re.match(r"^\d", n) else _NUMW.get(n)
            except ValueError:
                num = None
            if num is not None and unit in _UNIT:
                rel_s = int(num * _UNIT[unit])
        if rel_s:
            rest = rest[:mr.start()] + " " + rest[mr.end():]
    if not rel_s:
        ml = _REL_ML.search(rest)
        if ml:
            n = ml.group(1)
            num = float(n) if n.isdigit() else _NUMW.get(n)
            unit = {"മിനിറ്റ്": 60, "മിനിട്ട്": 60, "മണിക്കൂർ": 3600, "സെക്കൻഡ്": 1, "സെക്കന്റ്": 1}[ml.group(2)]
            if num:
                rel_s = int(num * unit)
                rest = rest[:ml.start()] + " " + rest[ml.end():]
    tomorrow = bool(re.search(r"\btomorrow\b|നാളെ", rest, re.I))
    if tomorrow:
        rest = re.sub(r"\btomorrow\b|നാളെ", " ", rest, flags=re.I)

    if not rel_s:
        if re.search(r"\bnoon\b", rest, re.I):
            h, m, has_mer = 12, 0, True
            rest = re.sub(r"\b(?:at\s+)?noon\b", " ", rest, flags=re.I)
        elif re.search(r"\bmidnight\b", rest, re.I):
            h, m, has_mer = 0, 0, True
            rest = re.sub(r"\b(?:at\s+)?midnight\b", " ", rest, flags=re.I)
        else:
            mt = _AT.search(rest) or _BARE.search(rest)
            if mt:
                g = mt.groups()
                if mt.re is _AT:
                    hh, mm, mer = g[0], g[1], g[2]
                else:
                    hh, mm, mer = (g[0], g[1], g[2]) if g[0] else (g[3], None, g[4])
                has_mer = bool(mer) and "clock" not in (mer or "").lower()
                hm = _hm(hh, mm, mer if has_mer else "")
                if hm:
                    h, m = hm
                    rest = rest[:mt.start()] + " " + rest[mt.end():]
    if not rel_s and h is None:
        return None

    rest = re.sub(r"ഓർമ്മിപ്പിക്കൂ|ഓർമ്മിപ്പിക്കണം|ഓർമ്മിപ്പിക്ക|ഓർമിപ്പിക്കൂ|ഓർമ്മിപ്പിച്ചോളൂ", " ", rest)
    text = _LEAD.sub("", rest.strip())
    text = re.sub(r"\b(?:for me|me)\b\s*$", "", text, flags=re.I)
    text = re.sub(r"^(?:to|about|that i (?:need|have) to|that)\s+", "", text.strip(), flags=re.I)
    text = re.sub(r"\s+(?:at|by|after|in|around)\s*$", "", text, flags=re.I)
    text = text.strip(" \"'.,!?-")
    text = re.sub(r"\s+", " ", text)
    if not text:
        text = "your reminder"

    if rel_s:
        at = now + datetime.timedelta(seconds=rel_s)
        return {"text": text, "at_ms": int(at.timestamp() * 1000), "abs": False, "h": at.hour, "m": at.minute,
                "rel_s": rel_s, "say_when": _spoken_rel(rel_s)}
    at = _next_at(h, m, has_mer, now)
    if tomorrow:
        at = at.replace(hour=h if (has_mer or h > 12) else h, minute=m)
        at = (now + datetime.timedelta(days=1)).replace(hour=at.hour, minute=m, second=0, microsecond=0)
    return {"text": text, "at_ms": int(at.timestamp() * 1000), "abs": True, "h": at.hour, "m": at.minute,
            "rel_s": 0, "say_when": _spoken_at(at, now)}


def _spoken_rel(sec):
    if sec % 3600 == 0:
        n = sec // 3600
        return "in %d hour%s" % (n, "" if n == 1 else "s")
    if sec >= 3600:
        return "in %d hour%s %d minutes" % (sec // 3600, "" if sec // 3600 == 1 else "s", (sec % 3600) // 60)
    if sec % 60 == 0:
        n = sec // 60
        return "in %d minute%s" % (n, "" if n == 1 else "s")
    return "in %d seconds" % sec


def _spoken_at(at, now):
    h12 = at.hour % 12 or 12
    s = "%d:%02d %s" % (h12, at.minute, "PM" if at.hour >= 12 else "AM")
    if at.date() != now.date():
        s += " tomorrow" if (at.date() - now.date()).days == 1 else " on %s" % at.strftime("%A")
    return "at " + s


def confirm(info, lang="en"):
    if lang == "ml":
        return "ശരി, %s %s ഓർമ്മിപ്പിക്കാം." % (info["text"], info["say_when"].replace("in ", "").replace("at ", ""))
    return "Okay, I'll remind you to %s %s." % (info["text"], info["say_when"]) if not info["text"].startswith("your ") \
        else "Okay, reminder set %s." % info["say_when"]


def cancel_query(raw):
    """'cancel the water reminder' -> 'water'; 'cancel all reminders' -> '*'."""
    low = (raw or "").lower()
    if re.search(r"\b(?:all|every)\b", low):
        return "*"
    low = re.sub(r"\b(?:cancel|delete|remove|clear|stop|the|my|a|reminder|reminders|please|about|for|to)\b", " ", low)
    low = re.sub(r"\s+", " ", re.sub(r"^(?:(?:hey|ok|okay|eda|edi)\s+)?jerry\b", "", low.strip())).strip()
    return low or "*"
