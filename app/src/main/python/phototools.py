"""Numbered photos ("open photo 3", "share photo 2 to telegram") and Google Maps navigation ("navigate to Lulu Mall")."""
import re

_N = {"one": 1, "won": 1, "two": 2, "to": 2, "too": 2, "three": 3, "four": 4, "for": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
      "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
      "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "first": 1, "second": 2, "third": 3}
_ITEM = r"(?:photo|picture|pic|image|video|photos|item|number)"
_NUM = r"(\d{1,3}|" + "|".join(k for k in _N if k not in ("to", "for", "too", "won")) + r"|to|for)"
_APPS = ("whatsapp", "telegram", "gmail", "instagram", "messenger", "facebook", "snapchat", "signal", "drive", "email", "mail", "twitter", "x", "bluetooth")


def _n(s):
    s = s.lower()
    return int(s) if s.isdigit() else _N.get(s)


def parse_yt(raw):
    """"play video 3", "number 3", "watch number five", "play the third video" -> pick a numbered YouTube video."""
    t = " ".join(raw.lower().replace(",", " ").split())
    m = re.search(r"\b(?:play|watch|open|select|click|tap|choose|press)?\s*(?:the\s+)?(?:video\s+)?number\s*" + _NUM + r"\b", t) or \
        re.search(r"\b(?:play|watch)\s+(?:the\s+)?video\s*" + _NUM + r"\b", t) or \
        re.search(r"\b(?:play|watch)\s+(?:the\s+)?(first|second|third|\d{1,2}(?:st|nd|rd|th))\s+video\b", t)
    if not m:
        return None
    w = m.group(1)
    n = int(re.sub(r"\D", "", w)) if re.search(r"\d", w) else _n(w)
    if not n or n > 30:
        return None
    if re.search(r"\b(?:photo|picture|pic|image|volume|channel|share|send)\b", t):
        return None
    return {"kind": "yt_pick", "n": n}


def parse_yt_label(raw):
    """"play short 2", "open post 3", "watch video 4" -> pick the Nth item of that kind."""
    t = " ".join(raw.lower().replace(",", " ").split())
    m = re.search(r"\b(?:play|watch|open|select|click|tap|choose)\s+(?:the\s+)?(short|shorts|post|ad)\s*(?:number\s*)?" + _NUM + r"\b", t)
    if m and _n(m.group(2)):
        return {"kind": "yt_pick", "n": _n(m.group(2)), "label": "short" if m.group(1).startswith("short") else m.group(1)}
    return None


def parse_teach(raw):
    t = " ".join(raw.lower().split())
    if re.search(r"\b(teach|train)\s+(jerry\s+)?(the\s+|this\s+)?(screen|this|video|videos|shorts?|posts?)\b|\b(draw\s+and\s+label|label\s+(the\s+|this\s+)?screen|teach\s+by\s+drawing)\b", t):
        return {"kind": "teach_draw"}
    return None


def parse_adskip(raw):
    t = " ".join(raw.lower().split())
    if re.search(r"\b(stop|don'?t|disable|turn off|switch off)\b.*\bskip(ping)?\s+ads?\b|\bskip\s+ads?\s+(off|disable)", t):
        return {"kind": "set_flag", "key": "skip_ads", "value": False}
    if re.search(r"\b(start|enable|turn on|switch on|auto)\b.*\bskip(ping)?\s+ads?\b|\bskip\s+ads?\s+on\b|\bauto\s*skip\b", t):
        return {"kind": "set_flag", "key": "skip_ads", "value": True}
    return None


def parse_press_search(raw):
    t = " ".join(raw.lower().split())
    if re.search(r"^(?:please\s+)?(?:do|run|make|start|hit|press|click|tap|submit|perform)\s+(?:a\s+|the\s+)?search(?:\s+(?:button|now))?$|^search\s+(?:button|now)$|^press\s+enter\s+to\s+search$", t):
        return {"kind": "press_search"}
    return None


def parse_guide(raw):
    t = " ".join(raw.lower().replace("?", " ").split())
    if re.search(r"^(?:open|show|start)\s+(?:the\s+|my\s+)?(?:jerry\s+)?(?:user\s+)?(?:guide|manual|help)$|^(?:jerry\s+)?(?:guide|user guide|help guide)$|^how\s+(?:do\s+i|to)\s+use\s+jerry$", t):
        return {"kind": "guide_open", "q": ""}
    m = re.search(r"^(?:jerry\s+)?guide\s+(?:for|on|about)\s+(.+)$|^how\s+(?:do\s+i|to)\s+use\s+(.+?)\s+in\s+jerry$", t)
    if m:
        q = (m.group(1) or m.group(2) or "").strip()
        if q and q != "jerry":
            return {"kind": "guide_open", "q": q}
    return None


def parse_timeline(raw):
    t = " ".join(raw.lower().split())
    if re.search(r"\b(my\s+)?(life\s+)?timeline\b|\bhow\s+i\s+looked\b|\bme\s+(each|every)\s+year\b|\bphotos?\s+(of\s+me\s+)?(year\s+by\s+year|by\s+year)\b", t):
        return {"kind": "timeline_open"}
    return None


def parse_photo(raw):
    t = " ".join(raw.lower().replace(",", " ").split())
    m = re.search(r"\b(?:share|send|forward)\s+" + _ITEM + r"\s*" + _NUM + r"\b(?:\s+(?:to|on|in|via|through|with|using)\s+([a-z ]+))?", t)
    if m and _n(m.group(1)):
        app = (m.group(2) or "").strip()
        app = next((a for a in _APPS if a in app), app.split(" ")[0] if app else "")
        return {"kind": "photo_share", "n": _n(m.group(1)), "app": app}
    m = re.search(r"\b(?:open|show|view|play|see)\s+(?:the\s+)?" + _ITEM + r"\s*" + _NUM + r"\b", t) or \
        re.search(r"\b" + _ITEM + r"\s*" + _NUM + r"\s*(?:open|show)\b", t)
    if m and _n(m.group(1)):
        return {"kind": "photo_open", "n": _n(m.group(1))}
    return None


_NAV = re.compile(r"^(?:jerry\s+)?(?:please\s+)?(?:(?:navigate|navigation|drive|take me|route|directions?|guide me|walk|ride|bike)\s*(?:me\s*)?(?:to|till|towards)?|(?:how (?:do i|to) (?:get|go) to))\s+(?:to\s+)?(.+)$", re.I)
_STOP = re.compile(r"\b(?:stop|end|cancel|exit|quit)\s+(?:the\s+)?(?:navigation|navigating|directions|route|maps?)\b", re.I)
_VOICE = re.compile(r"\b(mute|unmute)\s+(?:the\s+)?(?:navigation|maps?|directions)\b", re.I)


def parse_nav(raw):
    t = " ".join(raw.strip().rstrip(".?!").split())
    if _STOP.search(t):
        return {"kind": "nav_stop"}
    m = _VOICE.search(t)
    if m:
        return {"kind": "nav_voice", "mute": m.group(1).lower() == "mute"}
    m = _NAV.match(t)
    if not m:
        return None
    dest = m.group(1).strip()
    mode = "d"
    if re.search(r"\b(?:walk|walking|on foot)\b", t, re.I) or re.match(r"^walk\b", t, re.I):
        mode = "w"
    elif re.search(r"\b(?:cycle|cycling|bicycle|bike)\b", t, re.I) and not re.search(r"\bmotor", t, re.I):
        mode = "b"
    elif re.search(r"\b(?:two[- ]?wheeler|scooter|motorbike|motorcycle|ride)\b", t, re.I):
        mode = "l"
    avoid = ""
    if re.search(r"avoid(?:ing)?\s+toll", t, re.I): avoid += "t"
    if re.search(r"avoid(?:ing)?\s+(?:highway|expressway)", t, re.I): avoid += "h"
    if re.search(r"avoid(?:ing)?\s+ferr", t, re.I): avoid += "f"
    dest = re.sub(r"\b(?:by|on|via|with|avoiding|avoid|walking|on foot|driving|by car|by bike)\b.*$", "", dest, flags=re.I).strip(" ,")
    dest = re.sub(r"^(?:the\s+)?(?:nearest|nearby|closest)\s+", "nearest ", dest, flags=re.I)
    if not dest or dest.lower() in ("home page", "the next level", "sleep", "bed", "work"):   # "go to sleep", "go home page": not navigation
        if dest.lower() not in ("work",):
            return None
    if re.match(r"^(?:go|take me)\s+(?:to\s+)?(?:the\s+)?(?:home ?screen|back|settings|youtube|whatsapp|instagram|telegram|gmail|camera|chrome|maps|google|facebook|app|apps|recent|recents)\b", t, re.I):
        return None
    return {"kind": "navigate", "dest": dest, "mode": mode, "avoid": avoid}


_CLOSE_SKIP = {"chat", "window", "tab", "tabs", "popup", "pop up", "keyboard", "menu", "dialog", "panel", "notification", "notifications",
               "all", "everything", "air hand", "air hand mode", "mark mode", "mode", "guide", "search", "ad", "ads", "it", "this", "that",
               "flowchart", "flow chart", "timeline", "settings page", "page", "screen", "camera mode", "live screen", "eyes"}


def parse_close_app(raw):
    """'close youtube', 'close.youtube', 'close the whatsapp app', 'close this app' -> close_app (target '' = the app on screen)."""
    t = " ".join(re.sub(r"[.,!?]", " ", raw.lower()).split())
    m = re.match(r"^(?:jerry\s+)?(?:close|kill|quit|exit)\s+(.+)$", t)
    if not m:
        return None
    x = re.sub(r"\b(?:the|my|please|app|application|now)\b", " ", m.group(1))
    x = " ".join(x.split())
    if re.fullmatch(r"(?:this|current|running|open|foreground)?", x) and re.search(r"\b(?:this|current|running|open|foreground)\b|\bapp\b", m.group(1)):
        return {"kind": "close_app", "package": "", "label": ""}
    if not x or x in _CLOSE_SKIP or len(x) < 2:
        return None
    return {"kind": "close_app", "package": "", "label": x}


def parse_backup(raw):
    t = " ".join(re.sub(r"[.,!?]", " ", raw.lower()).split())
    if re.search(r"^(?:jerry\s+)?(?:back ?up|save a copy of|export)\s+(?:all\s+)?(?:my\s+|the\s+)?(?:jerry\s+)?(?:cards?|learning|learned|skills?)(?:\s+now)?$|^(?:jerry\s+)?(?:back ?up)\s+now$", t):
        return {"kind": "cards_backup", "ok_say": "Cards saved in Documents, Jerry cards.", "fail_say": "I couldn't save the cards."}
    return None


def parse_wake_term(raw):
    t = " ".join(re.sub(r"[.,!?]", " ", raw.lower()).split())
    m = re.match(r"^(?:jerry\s+)?(add|remove|delete)\s+(?:a\s+|the\s+)?wake\s*(?:word|term|name)s?\s+(.+)$", t)
    if not m:
        return None
    return {"kind": "wake_term", "op": "remove" if m.group(1) != "add" else "add", "term": m.group(2).strip()}


def parse_open_self(raw):
    t = " ".join(re.sub(r"[.,!?]", " ", raw.lower()).split())
    if re.match(r"^(?:jerry\s+)?(?:open|launch|start|show)\s+(?:the\s+|my\s+)?jerry(?:\s+(?:app|assistant|settings|screen|home))?$", t):
        return {"kind": "open_self"}
    return None


def parse_scroll_click(raw):
    """'scroll down and click all details', 'scroll to reviews and tap it', 'find buy now and click it' -> scroll_click (text, dir)."""
    t = " ".join(re.sub(r"[.,!?]", " ", raw.lower()).split())
    t = re.sub(r"^(?:jerry|hey jerry)\s+", "", t)
    m = re.match(r"^scroll\s+(down|up)?\s*(?:and|then)\s+(?:click|tap|press|select|open)\s+(?:on\s+)?(?:the\s+)?(.+)$", t) \
        or re.match(r"^scroll\s+(down|up)?\s*(?:to|until|till)\s+(?:you\s+see\s+)?(?:the\s+)?(.+?)\s+(?:and\s+)?(?:then\s+)?(?:click|tap|press|select|open)(?:\s+(?:on\s+)?it)?$", t) \
        or re.match(r"^()(?:find|look for)\s+(?:the\s+)?(.+?)\s+and\s+(?:click|tap|press|select|open)(?:\s+(?:on\s+)?it)?$", t)
    if not m:
        return None
    text = re.sub(r"\s+(?:button|option|link|tab)$", "", m.group(2).strip())
    if not text:
        return None
    return {"kind": "scroll_click", "text": text, "dir": m.group(1) or "down"}


def parse_access_on(raw):
    """'screen access on', 'turn on screen access', 'turn accessibility on', 'switch jerry access on' -> access_on."""
    t = " ".join(re.sub(r"[.,!?]", " ", raw.lower()).split())
    t = re.sub(r"^(?:jerry|hey jerry|please|can you|could you)\s+", "", t)
    if re.fullmatch(r"(?:turn|switch|put|set)(?: on| back on)? (?:my |the |your |jerry'?s? )?(?:screen access|accessibility|screen control)(?: back)?(?: on)?(?: now)?(?: please)?", t) or \
       re.fullmatch(r"(?:screen access|accessibility|screen control)(?: back)? on(?: now)?(?: please)?", t) or \
       re.fullmatch(r"(?:i am|i'?m) done (?:with|paying)(?: the)?(?: payment| gpay| google pay)?(?: turn (?:it )?on)?", t):
        return {"kind": "access_on"}
    return None


def parse_zoom_text(raw):
    """'zoom towards user id', 'zoom in on the password box', 'zoom into captcha' -> zoom_text (find that text, double-tap it)."""
    t = " ".join(re.sub(r"[.,!?]", " ", raw.lower()).split())
    t = re.sub(r"^(?:jerry|hey jerry|please)\s+", "", t)
    m = re.match(r"^zoom\s+(?:in\s+)?(?:to|towards?|on|into|at)\s+(?:the\s+)?(.+?)(?:\s+(?:box|field|button|text))?$", t)
    if not m or not m.group(1).strip():
        return None
    return {"kind": "zoom_text", "text": m.group(1).strip()}


def parse_enter(raw):
    """'hit enter', 'press the enter key', 'enter', 'hit return', 'press search' -> ime_enter (like a keyboard's Enter key)."""
    t = " ".join(re.sub(r"[.,!?]", " ", raw.lower()).split())
    t = re.sub(r"^(?:jerry|hey jerry)\s+", "", t)
    t = re.sub(r"^please\s+", "", t)
    if re.fullmatch(r"(?:enter|return)(?:\s+key)?(?:\s+now)?", t) or \
       re.fullmatch(r"(?:hit|press|tap|click|push|do)\s+(?:the\s+)?(?:enter|return|search|go)(?:\s+(?:key|button))?(?:\s+(?:now|it))?", t):
        return {"kind": "ime_enter"}
    return None


def _t(raw):
    return " ".join(re.sub(r"[.,!?]", " ", raw.lower()).split())


def parse_find_read(raw):
    """'find refund policy on this screen', 'where is battery on this page', 'find warranty and read it' -> find_read."""
    t = re.sub(r"^(?:jerry|hey jerry)\s+", "", _t(raw))
    m = re.match(r"^(?:find|where is|where's|look for|search for|locate|search)\s+(?:the\s+|word\s+|keyword\s+)?(.+?)\s+(?:on|in|at)\s+(?:this|the|my|current)\s+(?:screen|page|app|website|site)(?:\s+and\s+read(?:\s+it)?(?:\s+out)?)?$", t) \
        or re.match(r"^(?:find|locate)\s+(?:the\s+)?(.+?)\s+and\s+read(?:\s+it)?(?:\s+out)?$", t) \
        or re.match(r"^(?:find|where is|where's)\s+(?:the\s+)?keyword\s+(.+)$", t) \
        or re.match(r"^read(?:\s+out)?\s+(?:the\s+)?(.+?)\s+(?:from|on|in)\s+(?:this|the)\s+(?:screen|page)$", t)
    if not m or len(m.group(1).strip()) < 2:
        return None
    return {"kind": "find_read", "text": m.group(1).strip()}


def parse_record(raw):
    """'create a flowchart from opening flipkart' / 'record a flowchart named x' -> flow_record start; 'save the flowchart' -> stop."""
    t = re.sub(r"^(?:jerry|hey jerry)\s+", "", _t(raw))
    if re.fullmatch(r"(?:please\s+)?(?:save|finish|stop|end|done with)\s+(?:the\s+|this\s+|my\s+)?(?:flow ?chart|recording the flow ?chart|flow ?chart recording)(?:\s+recording)?", t) or \
       re.fullmatch(r"(?:stop|end|finish)\s+recording\s+(?:the\s+)?flow ?chart", t):
        return {"kind": "flow_record", "op": "stop"}
    m = re.match(r"^(?:create|make|record|start|build)\s+(?:a\s+|the\s+|new\s+)?flow ?chart\s+(?:from|by|of|for|on|in|with)\s+(?:opening\s+|using\s+|open\s+)?(.+)$", t) \
        or re.match(r"^(?:record|learn)\s+(?:what\s+i\s+do\s+in|my\s+steps\s+in)\s+(.+)$", t)
    if not m:
        return None
    app = re.sub(r"\b(?:app|application|the)\b", " ", m.group(1))
    app = " ".join(app.split())
    return {"kind": "flow_record", "op": "start", "name": app, "label": app, "package": ""} if app else None


def parse_job_log(raw):
    t = re.sub(r"^(?:jerry|hey jerry)\s+", "", _t(raw))
    if re.search(r"\b(?:have you|did you|did jerry)\s+applied?\s+(?:for\s+)?(?:to\s+)?(?:any|anything|something|a job|jobs)\b", t) or \
       re.search(r"\b(?:jobs?|applications?)\s+(?:you\s+)?(?:have\s+)?applied(?:\s+(?:to|for))?\s*(?:till now|so far|until now|yet|today)?$", t) or \
       re.search(r"\b(?:what|which)\s+jobs?\s+(?:have|did)\s+you\s+appl", t) or \
       re.search(r"\bhow many\s+jobs?\s+(?:have|did)\s+you\s+appl", t) or t in ("applied jobs", "show applied jobs", "job log", "list applied jobs"):
        return {"kind": "job_log"}
    return None


def parse_call_notes(raw):
    t = re.sub(r"^(?:jerry|hey jerry)\s+", "", _t(raw))
    if re.fullmatch(r"(?:take|start|make|write)\s+(?:the\s+)?(?:call\s+)?notes?(?:\s+(?:from|of|during|on)\s+(?:the\s+|this\s+)?(?:call|phone call))?|write\s+(?:down\s+)?(?:the\s+things\s+)?(?:you\s+)?hear(?:d)?\s+(?:from|in|on)\s+(?:the\s+)?call|note\\s+down\\s+(?:the\\s+)?call|start\s+call\s+notes?", t):
        return {"kind": "call_notes", "op": "start"}
    if re.fullmatch(r"(?:stop|end|finish)\s+(?:taking\s+)?(?:call\s+)?notes?", t):
        return {"kind": "call_notes", "op": "stop"}
    return None


_SPK = re.compile(r"\b(?:(?:on|with|in|using|and|plus)\s+(?:the\s+)?(?:loud\s*)?speaker(?:\s*phone)?(?:\s+(?:on|mode))?|(?:loud\s*)?speaker(?:\s*phone)?\s+(?:on|mode))\b")
_REC = re.compile(r"\b(?:(?:with|and|plus|also|on)\s+(?:call\s+)?record(?:ing)?(?:\s+on)?|record(?:ing)?\s+(?:it|the\s+call|on))\b")


def call_opts(raw):
    """'call amma on speaker and record' -> (speaker, record, cleaned text)"""
    low = raw.lower()
    sp = bool(_SPK.search(low))
    rc = bool(_REC.search(low))
    clean = _REC.sub(" ", _SPK.sub(" ", low))
    return sp, rc, " ".join(clean.split())
