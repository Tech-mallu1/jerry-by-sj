"""Internet speed, location, and gallery commands. Pure Python: it works out what you asked for (kind of media, date range,
how many, who to send to) and hands a plain action to the phone, which does the real work."""
import datetime
import re

MONTHS = {m: i + 1 for i, m in enumerate(
    "january february march april may june july august september october november december".split())}
MONTHS.update({m[:3]: i for m, i in list(MONTHS.items())})


def _day(d):
    s = datetime.datetime.combine(d, datetime.time.min)
    return int(s.timestamp() * 1000), int((s + datetime.timedelta(days=1)).timestamp() * 1000) - 1


def date_range(t, today=None):
    """(from_ms, to_ms, label) or None for no date limit."""
    today = today or datetime.date.today()
    if re.search(r"\btoday('?s)?\b", t):
        a, b = _day(today)
        return a, b, "today"
    if re.search(r"\byesterday('?s)?\b", t):
        a, b = _day(today - datetime.timedelta(days=1))
        return a, b, "yesterday"
    m = re.search(r"\blast (\d{1,3}) days\b", t)
    if m:
        a, _ = _day(today - datetime.timedelta(days=int(m.group(1))))
        return a, _day(today)[1], "the last %s days" % m.group(1)
    if re.search(r"\b(last|past) week\b", t):
        a, _ = _day(today - datetime.timedelta(days=7))
        return a, _day(today)[1], "the last 7 days"
    if re.search(r"\bthis week\b", t):
        a, _ = _day(today - datetime.timedelta(days=today.weekday()))
        return a, _day(today)[1], "this week"
    if re.search(r"\blast month\b", t):
        first = today.replace(day=1)
        end = first - datetime.timedelta(days=1)
        return _day(end.replace(day=1))[0], _day(end)[1], "last month"
    if re.search(r"\bthis month\b", t):
        return _day(today.replace(day=1))[0], _day(today)[1], "this month"
    m = re.search(r"\b(?:in|from|during|of)\s+(" + "|".join(sorted(MONTHS, key=len, reverse=True)) + r")\b(?:\s+(20\d\d))?", t)
    if m:
        mon = MONTHS[m.group(1)]
        yr = int(m.group(2)) if m.group(2) else (today.year if mon <= today.month else today.year - 1)
        first = datetime.date(yr, mon, 1)
        nxt = datetime.date(yr + (mon == 12), mon % 12 + 1, 1)
        return _day(first)[0], _day(nxt - datetime.timedelta(days=1))[1], first.strftime("%B %Y")
    return None


def parse(raw, t):
    """Returns {'say', 'action', 'contact'?} or None. 'contact' means the brain must resolve a name to a phone number."""
    if re.search(r"\b(internet|net|wifi|wi-fi|network|data) speed\b|\bspeed ?test\b|\bhow fast is my (internet|net|wifi|data)\b", t):
        return {"say": "Testing your internet speed. It takes about 20 seconds and uses around 35 MB of data.",
                "action": {"kind": "speedtest"}}
    send = re.search(r"\b(send|share|whatsapp|forward)\b", t)
    name = None
    m = re.search(r"\bto\s+(.+?)(?:\s+(?:on|in|via|through)\s+whatsapp)?$", t)
    if m:
        name = re.sub(r"\b(on|in|via|through) whatsapp\b", "", m.group(1)).strip()
    if re.search(r"\b(my|current|live) location\b|\bwhere am i located\b|\bwhich (place|city|area|town) am i in\b", t):
        if send and name:
            return {"say": "", "contact": name, "make": "share_loc"}
        if send:
            return {"say": "Who should I send your location to?", "ask": True}
        return {"say": "Checking your location.", "action": {"kind": "location"}}
    # ---- gallery
    media_word = re.search(r"\b(photos?|pictures?|pics?|images?|videos?|screenshots?|recordings?|selfies?)\b", t)
    if not media_word:
        return None
    if not re.search(r"\b(show|open|play|find|send|share|see|view|display|forward|get|give)\b", t):
        return None
    if re.search(r"\b(take|click|capture|record|shoot)\b", t) and not re.search(r"\b(show|send|share|find)\b", t):
        return None
    if re.search(r"\b(of me|of myself|my face|photos? of (?!yesterday|today|last|this|the|my)\w+|selfies?)\b", t) and not re.search(r"\bscreenshot", t):
        return {"say": "I can't recognise faces, so I can't find photos of a person. I can find photos by day, month, album or type, "
                       "for example photos from yesterday, videos from last week, screenshots, or camera photos."}
    video = bool(re.search(r"\b(videos?|recordings?)\b", t)) and not re.search(r"\b(photos?|pictures?|pics?|images?)\b", t)
    image = bool(re.search(r"\b(photos?|pictures?|pics?|images?|screenshots?)\b", t))
    media = "video" if video else ("image" if image and not re.search(r"\bvideos?\b", t) else "both")
    bucket = "Screenshots" if "screenshot" in t else ("Camera" if re.search(r"\bcamera (photos?|pictures?|videos?)\b|\bfrom (my )?camera\b", t) else
                                                       ("WhatsApp" if "whatsapp" in t and not send else ""))
    if send and re.search(r"\bwhatsapp (photos?|images?|videos?)\b", t):
        bucket = "WhatsApp"
    rng = date_range(t)
    latest = bool(re.search(r"\b(latest|last|recent|newest|previous)\b", t)) and not rng and not re.search(r"\blast (week|month|\d)", t)
    nm = re.search(r"\b(?:last|latest|recent|newest)\s+(\d{1,2})\b", t)
    limit = int(nm.group(1)) if nm else (1 if latest else (10 if send else 60))
    if re.search(r"\bthe (latest|last|recent|newest) (photo|picture|pic|image|video|screenshot)\b", t) or re.search(r"\b(a|my) (latest|last) (photo|picture|pic|image|video)\b", t):
        limit = 1
    if not send and not (rng or bucket or latest or nm or re.search(r"\b(my|gallery|phone|album|stored|saved)\b", t)):
        return None            # a bare "show me videos" means browse the app on screen
    op = "send" if send else ("play" if re.search(r"\bplay\b", t) else "show")
    act = {"kind": "gallery", "op": op, "media": media, "bucket": bucket, "limit": limit,
           "from": rng[0] if rng else 0, "to": rng[1] if rng else 0, "label": rng[2] if rng else ("latest" if latest else "recent")}
    if op == "send":
        if not name:
            return {"say": "Who should I send them to?", "ask": True}
        act["kind"] = "send_media"
        return {"say": "", "contact": name, "make": act}
    what = {"video": "videos", "image": "photos", "both": "photos and videos"}[media]
    if bucket == "Screenshots":
        what = "screenshots"
    return {"say": "Looking for %s from %s." % (what, act["label"]) if rng else "Opening your %s %s." % (act["label"], what), "action": act}
