# -*- coding: utf-8 -*-
"""Analyze mode: look a question up on the web and boil the results down to a few spoken sentences.

Sources, in order: Google results page, DuckDuckGo, Wikipedia. Everything is plain urllib (stdlib only).
There is no AI model here: the "thinking" is picking the sentences that best answer the question
(keyword overlap with the question, no duplicates, no page junk) and reading the best few out.
"""
import html as _html
import json
import re
import urllib.parse
import urllib.request

UA = ("Mozilla/5.0 (Linux; Android 14; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0 Mobile Safari/537.36")

STOP = set("""a an the is are was were be been of for to in on at by with and or but not do does did can could should
would will what why how who when where which whom whose about tell me give find out information info details detail
please jerry go search google look up analyze analyse research explain features feature price review reviews
this that these those it its as from into than then so such i you my your""".split())

JUNK = ("sign in", "privacy", "cookies", "terms", "all images", "next >", "search results", "accessibility links",
        "skip to main", "feedback", "related searches", "people also ask", "sponsored", "advertis", "javascript",
        "enable", "settings", "©", "click here", "read more", "log in", "subscribe", "follow us")


def fetch(url, timeout=8):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-IN,en;q=0.9"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(600_000).decode("utf-8", "replace")


def keywords(q):
    words = re.findall(r"[\w']+", q.lower())
    ks = [w for w in words if w not in STOP and len(w) > 1]
    return ks or words


def text_chunks(page):
    page = re.sub(r"(?is)<(script|style|noscript|svg|head)\b.*?</\1>", " ", page)
    page = re.sub(r"(?s)<[^>]+>", "\n", page)
    page = _html.unescape(page)
    out = []
    for line in page.split("\n"):
        line = re.sub(r"\s+", " ", line).strip()
        if line:
            out.append(line)
    return out


def sentences(chunk):
    parts = re.split(r"(?<=[.!?।])\s+(?=[A-Z0-9ഀ-ൿ])", chunk)
    return [p.strip() for p in parts if p.strip()]


def usable(s):
    low = s.lower()
    n = len(s.split())
    if n < 6 or len(s) > 320:
        return False
    if any(j in low for j in JUNK):
        return False
    if s.count("|") > 1 or s.count("›") > 0 or "http" in low or "www." in low:
        return False
    return True


def score(s, ks):
    low = s.lower()
    hit = sum(1 for k in ks if k in low)
    if not ks:
        return 0.0
    cov = hit / float(len(ks))
    bonus = 0.15 if re.search(r"\d", s) else 0.0
    return cov + bonus


def candidates_from_html(page, ks):
    out = []
    for chunk in text_chunks(page):
        if len(chunk) < 40:
            continue
        for s in sentences(chunk):
            if usable(s):
                out.append(s)
    return out


def google(q):
    page = fetch("https://www.google.com/search?hl=en&gl=in&num=8&q=" + urllib.parse.quote(q))
    return candidates_from_html(page, keywords(q))


def ddg(q):
    page = fetch("https://html.duckduckgo.com/html/?q=" + urllib.parse.quote(q))
    out = []
    for m in re.finditer(r'(?s)class="result__snippet"[^>]*>(.*?)</a>', page):
        t = _html.unescape(re.sub(r"(?s)<[^>]+>", "", m.group(1)))
        t = re.sub(r"\s+", " ", t).strip()
        for s in sentences(t):
            if usable(s):
                out.append(s)
    return out


def wikipedia(q, lang="en"):
    host = "ml" if lang == "ml" else "en"
    url = ("https://%s.wikipedia.org/w/api.php?action=opensearch&limit=1&format=json&search=%s"
           % (host, urllib.parse.quote(q)))
    data = json.loads(fetch(url))
    if not data[1]:
        return []
    title = data[1][0]
    d = json.loads(fetch("https://%s.wikipedia.org/api/rest_v1/page/summary/%s"
                         % (host, urllib.parse.quote(title.replace(" ", "_")))))
    ex = d.get("extract") or ""
    return [s for s in sentences(ex) if len(s.split()) >= 5]


def pick(cands, ks, limit_chars=430, max_sent=3):
    """Best sentences for the question: relevant, not repeated, short enough to listen to."""
    seen, ranked = [], []
    for i, s in enumerate(cands):
        key = re.sub(r"\W+", " ", s.lower()).strip()
        if any(key in k or k in key for k in seen):
            continue
        seen.append(key)
        ranked.append((score(s, ks), -i, s))
    ranked.sort(reverse=True)
    chosen, total = [], 0
    for sc, _, s in ranked:
        if sc < max(0.34, 0.0):
            continue
        if total + len(s) > limit_chars and chosen:
            continue
        chosen.append(s)
        total += len(s)
        if len(chosen) >= max_sent:
            break
    return chosen


def run(query, lang="en"):
    """Returns JSON {ok, say, lang}. Never raises."""
    ks = keywords(query)
    cands = []
    for src in (lambda: google(query), lambda: ddg(query), lambda: wikipedia(query, lang)):
        try:
            cands += src()
        except Exception:
            continue
        got = pick(cands, ks)
        if len(got) >= 2 or (got and sum(len(x) for x in got) > 150):
            break
    got = pick(cands, ks)
    if not got:
        say = ("I searched but couldn't find a clear answer for %s." % query if lang != "ml"
               else "%s എന്നതിന് വ്യക്തമായ ഉത്തരം കിട്ടിയില്ല." % query)
        return json.dumps({"ok": False, "say": say, "lang": lang}, ensure_ascii=False)
    text = " ".join(got)
    out_lang = "ml" if re.search(r"[ഀ-ൿ]", text) else "en"
    return json.dumps({"ok": True, "say": text, "lang": out_lang}, ensure_ascii=False)
