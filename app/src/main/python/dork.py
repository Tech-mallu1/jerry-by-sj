"""Plain-words Google search operators ("dork cyber crime on 6th december 2026").

Understands: a date ("on 6th december 2026", "after/before <date>", "today", "yesterday", "last week/month/year", "past 24 hours"),
file types (pdf, ppt, doc, xls, txt, csv, and video/audio: mp4, mkv, avi, mov, webm, mp3), "site <domain>" (gov / university shortcuts), "title <words>", "url <words>".
Builds the query and opens it in Google. No templates for exposed credentials or private data.
"""
import datetime as _dt
import re
import urllib.parse

MONTHS = {m: i + 1 for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"])}
MONTHS.update({k[:3]: v for k, v in list(MONTHS.items())})
MONTHS["sept"] = 9
_M = r"(january|february|march|april|may|june|july|august|september|sept|october|november|december|jan|feb|mar|apr|jun|jul|aug|sep|oct|nov|dec)"
_DAY = r"(\d{1,2})(?:st|nd|rd|th)?"
_DMY = re.compile(r"\b" + _DAY + r"\s+(?:of\s+)?" + _M + r"\.?(?:,?\s+(\d{4}))?\b")
_MDY = re.compile(r"\b" + _M + r"\.?\s+" + _DAY + r"(?:,?\s+(\d{4}))?\b")
_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
FILETYPES = {"pdf": "pdf", "ppt": "ppt", "pptx": "pptx", "powerpoint": "ppt", "doc": "doc", "docx": "docx", "word": "docx",
             "xls": "xls", "xlsx": "xlsx", "excel": "xlsx", "txt": "txt", "csv": "csv",
             "mp4": "mp4", "video": "mp4", "videos": "mp4", "mkv": "mkv", "avi": "avi", "mov": "mov", "webm": "webm", "mp3": "mp3", "audio": "mp3"}
STOP = {"filetype", "type", "for", "about", "on", "in", "the", "a", "an", "of", "files", "file", "documents", "document", "docs", "me", "please", "and", "to", "find", "search", "google", "with", "from"}


def _date_at(text, pos_rx, today):
    """First date found by the three regexes: (date, (start, end)) or None."""
    best = None
    for rx, kind in ((_ISO, "iso"), (_DMY, "dmy"), (_MDY, "mdy")):
        m = rx.search(text)
        if not m or (best and m.start() >= best[1][0]):
            continue
        try:
            if kind == "iso":
                d = _dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            elif kind == "dmy":
                d = _dt.date(int(m.group(3)) if m.group(3) else today.year, MONTHS[m.group(2)], int(m.group(1)))
            else:
                d = _dt.date(int(m.group(3)) if m.group(3) else today.year, MONTHS[m.group(1)], int(m.group(2)))
        except (ValueError, KeyError):
            continue
        best = (d, (m.start(), m.end()))
    return best


def build(raw, today=None):
    """-> (query, tbs) or None when the sentence is not a dork request."""
    today = today or _dt.date.today()
    t = " ".join(raw.lower().replace(",", " ").split())
    m = re.match(r"^(?:(?:hey )?jerry )?(?:google )?dork(?:s|ing)?\b[:\s]*(.*)$", t)
    if not m:
        return None
    rest = m.group(1).strip()
    if not rest:
        return None
    ops, tbs = [], ""

    # ---- dates
    mm = re.search(r"\b(after|since|before|until)\s+", rest)
    if mm:
        got = _date_at(rest[mm.end():], None, today)
        if got and got[1][0] == 0:
            d = got[0]
            ops.append(("after:%s" if mm.group(1) in ("after", "since") else "before:%s") % d.isoformat())
            rest = rest[:mm.start()] + " " + rest[mm.end() + got[1][1]:]
    else:
        got = _date_at(rest, None, today)
        if got:
            d = got[0]
            ops.append("after:%s" % d.isoformat()); ops.append("before:%s" % (d + _dt.timedelta(days=1)).isoformat())
            s, e = got[1]
            pre = re.search(r"(?:\b(?:on|dated|date|of)\s+)$", rest[:s])
            rest = rest[:pre.start() if pre else s] + " " + rest[e:]
    if re.search(r"\byesterday\b", rest):
        d = today - _dt.timedelta(days=1)
        ops += ["after:%s" % d.isoformat(), "before:%s" % today.isoformat()]; rest = re.sub(r"\b(?:on\s+)?yesterday\b", " ", rest)
    elif re.search(r"\btoday\b", rest):
        tbs = "qdr:d"; rest = re.sub(r"\b(?:on\s+)?today\b", " ", rest)
    else:
        for rx, code in ((r"\b(?:in\s+)?(?:the\s+)?(?:last|past)\s+(?:24\s+hours|day)\b", "qdr:d"), (r"\b(?:in\s+)?(?:the\s+)?(?:last|past)\s+week\b", "qdr:w"),
                         (r"\b(?:in\s+)?(?:the\s+)?(?:last|past)\s+month\b", "qdr:m"), (r"\b(?:in\s+)?(?:the\s+)?(?:last|past)\s+year\b", "qdr:y"),
                         (r"\b(?:in\s+)?(?:the\s+)?(?:last|past)\s+hour\b", "qdr:h")):
            if re.search(rx, rest):
                tbs = code; rest = re.sub(rx, " ", rest); break

    # ---- site
    sm = re.search(r"\bsite\s+([a-z0-9.\- ]+?(?:\s+dot\s+[a-z]+)*)(?=\s+(?:filetype|pdf|ppt|pptx|doc|docx|xls|xlsx|txt|csv|mp4|mkv|avi|mov|webm|mp3|video|videos|title|url)\b|$|\s{2})", rest)
    site = ""
    if re.search(r"\bgovernment\b|\bgov\b(?!\.)", rest) and not sm:
        site = "gov.in"; rest = re.sub(r"\bgovernment\b|\bgov\b", " ", rest, count=1)
    elif re.search(r"\b(?:university|universities|edu)\b", rest) and not sm:
        site = "edu"; rest = re.sub(r"\b(?:university|universities|edu)\b", " ", rest, count=1)
    if sm:
        site = sm.group(1).strip().replace(" dot ", ".").replace(" ", "")
        if "." not in site and site not in ("edu", "gov"):
            site += ".com"
        rest = rest[:sm.start()] + " " + rest[sm.end():]
    if site:
        ops.insert(0, "site:" + site)

    # ---- file type
    ft = ""
    for w in rest.split():
        if w in FILETYPES:
            ft = FILETYPES[w]; rest = re.sub(r"\b" + w + r"\b", " ", rest, count=1); break
    if ft:
        ops.insert(0, "filetype:" + ft)

    # ---- title / url
    prefix = ""
    for key, op in (("title", "intitle"), ("url", "inurl")):
        km = re.match(r"^\s*(?:in\s+)?" + key + r"\s+", rest)
        if km:
            prefix = op; rest = rest[km.end():]; break

    words = [w for w in rest.split() if w not in STOP]
    if not words and not ops:
        return None
    kw = ""
    if words:
        phrase = " ".join(words)
        kw = ('%s:"%s"' % (prefix, phrase)) if prefix else ('"%s"' % phrase if len(words) > 1 else phrase)
    q = " ".join([x for x in [kw] + ops if x])
    return q, tbs


def parse(raw, today=None):
    r = build(raw, today)
    if not r:
        return None
    q, tbs = r
    url = "https://www.google.com/search?q=" + urllib.parse.quote_plus(q) + ("&tbs=" + tbs if tbs else "")
    return {"say": "Searching Google for: %s." % q,
            "action": {"kind": "open_url", "url": url, "fail_say": "I couldn't open the search."}}
