"""Photos of a person, through the Google Photos app.

Google Photos groups faces itself and shows the names you gave them under Search > "People & pets".
Jerry doesn't look at faces: he opens Google Photos, goes to Search, and taps the name (typing "people"
into the search box first if the name isn't showing). The name has to be labelled in Google Photos.
"""
import re

PHOTOS_PKG = "com.google.android.apps.photos"
_NOT_NAMES = {"me", "myself", "my", "mine", "yesterday", "today", "tomorrow", "last", "this", "the", "recent", "latest", "all",
              "screenshots", "screenshot", "videos", "video", "photos", "pictures", "selfies", "selfie", "camera", "downloads",
              "whatsapp", "week", "month", "year", "weekend", "morning", "night", "january", "february", "march", "april", "may",
              "june", "july", "august", "september", "october", "november", "december", "monday", "tuesday", "wednesday",
              "thursday", "friday", "saturday", "sunday", "food", "places", "nature", "sunset", "documents", "receipts"}
_PATS = [
    re.compile(r"\b(?:photos?|pictures?|pics?|images?)\s+of\s+(?:my\s+(?:friend|brother|sister|mom|dad|mother|father|wife|husband|son|daughter)\s+)?([a-z][a-z .'-]{1,30}?)(?:\s+(?:in|on|from|using|with)\s+(?:the\s+)?google photos?)?\s*$"),
    re.compile(r"\b(?:show|find|open|get|play)\s+(?:me\s+)?([a-z][a-z .'-]{1,30}?)['’]?s\s+(?:photos?|pictures?|pics?|images?)\b"),
    re.compile(r"\b([a-z][a-z .'-]{1,30}?)['’]?s?\s+(?:photos?|pictures?)\s+(?:in|on|from)\s+(?:the\s+)?google photos?\b"),
]


def _step(op, **kw):
    d = {"op": op}
    d.update(kw)
    return d


def person_name(t):
    low = re.sub(r"[.!?,]+", " ", (t or "").lower()).strip()
    low = re.sub(r"^(?:(?:hey|ok|okay|eda|edi) )?jerry\b[ ,]*", "", low).strip()
    low = re.sub(r"\s+", " ", low)
    for rx in _PATS:
        m = rx.search(low)
        if not m:
            continue
        name = re.sub(r"\b(?:please|google photos?|photos?|the)\b", " ", m.group(1)).strip()
        words = [w for w in name.split() if w]
        if not words or len(words) > 3 or any(w in _NOT_NAMES for w in words):
            continue
        return " ".join(w[:1].upper() + w[1:] for w in words)
    return ""


def plan(name):
    steps = [_step("open", pkg=PHOTOS_PKG), _step("wait", ms=2500),
             _step("click", labels=["Search"], timeout=7000),
             _step("wait", ms=1500),
             # the face is often already on the Search page under "People & pets"
             _step("click", labels=[name], timeout=2500, optional=True, done_on_success=True),
             _step("click", labels=["Search your photos", "Search photos", "Search"], timeout=3500, optional=True),
             _step("await_edit", timeout=6000), _step("type", text="people"), _step("enter"), _step("wait", ms=2500),
             _step("click", labels=[name], timeout=8000, retry_scroll=True)]
    return {"kind": "plan", "key": "", "pkg": "", "app": "Google Photos", "steps": steps,
            "say_en": "Opening Google Photos to find %s." % name, "say_ml": "ഗൂഗിൾ ഫോട്ടോസിൽ %s തിരയുന്നു." % name,
            "ok_en": "Here are the photos of %s." % name, "ok_ml": "%s ന്റെ ഫോട്ടോകൾ ഇതാ." % name,
            "fail_en": "I couldn't find %s under People and pets. Make sure that face has the name %s in Google Photos." % (name, name),
            "fail_ml": "%s കണ്ടെത്താനായില്ല." % name}


def parse(raw, t):
    name = person_name(raw)
    return plan(name) if name else None
