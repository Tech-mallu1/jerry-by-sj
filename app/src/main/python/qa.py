"""Jerry's saved notes: every question you ask Gemini and its answer is kept, so a repeat question is answered from the notes,
related notes are given to Gemini as context (so answers fit what you already know), and "what did you tell me about X" works.
This is a memory, not training: nothing about the model changes. Stored inside Jerry's memory file."""
import re
import time

import memory

MAX = 300
FRESH_DAYS = 30
_STOP = set("a an the is are was were be to of in on for and or it this that my me i you your do does did how what why when which who "
            "can could should would please tell about with from at by as so if then than into use using jerry hey ok okay explain "
            "give show say know want need let us we have has had not no yes".split())
_TIMELY = re.compile(r"(?i)\b(today|now|current|currently|latest|news|score|price|weather|live|tonight|tomorrow|yesterday|this week|"
                     r"this month|new version|released?|rate)\b")
_SHOW = re.compile(r"(?is)^\s*(?:what\s+did\s+(?:you|we|i)\s+(?:tell|say|discuss|ask|talk)(?:\s+me)?\s+about|"
                   r"(?:show|read|open)\s+(?:me\s+)?(?:my\s+)?notes?\s+(?:on|about)|my\s+notes?\s+(?:on|about))\s+(?P<q>.+?)\s*$")
_LAST = re.compile(r"(?i)^\s*(?:what\s+(?:did\s+i\s+ask|have\s+i\s+asked)(?:\s+(?:you\s+)?(?:before|earlier|today|lately))?|"
                   r"(?:show|read|list)\s+(?:me\s+)?(?:my\s+)?(?:past\s+|old\s+|recent\s+)?(?:questions|notes|chat\s+history))\s*$")
_CLOSE = re.compile(r"(?i)^\s*(?:close|hide|dismiss|clear)\s+(?:the\s+)?(?:chat|chat window|window|answer|answers)\s*$|"
                    r"^\s*(?:chat\s+(?:done|over|finished)|(?:that'?s|that is)\s+all(?:\s+for\s+now)?|end\s+(?:the\s+)?chat)\s*$")
_NEW = re.compile(r"(?i)^\s*(?:new|start(?:\s+a)?\s+new|fresh)\s+(?:chat|topic|conversation)\s*$")


def _words(s):
    return [w for w in re.findall(r"[a-z0-9ഀ-ൿ]+", (s or "").lower()) if len(w) > 1 and w not in _STOP]


def _store():
    return memory._db.setdefault("qa", {})


def timely(question):
    return bool(_TIMELY.search(question or ""))


def remember(question, show, say, now=None):
    ws = _words(question)
    if not ws:
        return False
    key = " ".join(ws)[:120]
    st = _store()
    old = st.get(key, {})
    st[key] = {"q": question.strip()[:300], "a": show[:4000], "s": say[:1800], "t": int(now or time.time()), "n": old.get("n", 0) + 1}
    if len(st) > MAX:
        for k in sorted(st, key=lambda k: st[k].get("t", 0))[:len(st) - MAX]:
            del st[k]
    memory.save()
    return True


def _sim(a, b):
    a, b = set(a), set(b)
    return len(a & b) / len(a | b) if a and b else 0.0


def find(question, now=None):
    """A saved answer to (nearly) the same question that is still fresh, or None."""
    ws = _words(question)
    if len(ws) < 1 or timely(question):
        return None
    now = int(now or time.time())
    best, score = None, 0.0
    for e in _store().values():
        if now - e.get("t", 0) > FRESH_DAYS * 86400:
            continue
        sc = _sim(ws, _words(e.get("q")))
        if sc > score:
            best, score = e, sc
    return best if score >= 0.8 else None


def related(question, k=2):
    ws = _words(question)
    scored = []
    for e in _store().values():
        ew = _words(e.get("q"))
        shared = len(set(ws) & set(ew))
        if shared >= 1 and (shared >= 2 or _sim(ws, ew) >= 0.3):
            scored.append((shared + _sim(ws, ew), e))
    scored.sort(key=lambda x: (-x[0], -x[1].get("t", 0)))
    return [e for _s, e in scored[:k]]


def context(question):
    out = []
    for e in related(question):
        out.append("He asked: %s. You answered: %s" % (e["q"], e.get("s", "")[:350]))
    return " | ".join(out)


def recall_say(topic):
    rel = related(topic, 3)
    if not rel:
        return "I have no notes on that yet."
    if len(rel) == 1:
        return "You asked: %s. %s" % (rel[0]["q"], rel[0].get("s", ""))
    return "I have %d notes. You asked: %s. %s Also: %s." % (len(rel), rel[0]["q"], rel[0].get("s", "")[:500], "; ".join(e["q"] for e in rel[1:]))


def last_say(n=5):
    items = sorted(_store().values(), key=lambda e: -e.get("t", 0))[:n]
    if not items:
        return "You haven't asked me anything I saved yet."
    return "Your latest questions were: " + "; ".join(e["q"] for e in items) + "."


def list_json(limit=40):
    import json
    items = sorted(_store().values(), key=lambda e: -e.get("t", 0))[:limit]
    return json.dumps([{"q": e.get("q", ""), "a": e.get("a", ""), "t": e.get("t", 0)} for e in items], ensure_ascii=False)


_HISTORY = re.compile(r"(?i)^\s*(?:open|show|see|view|list)\s+(?:my\s+|the\s+)?(?:chat\s+)?(?:history|chats|saved\s+chats|old\s+chats|past\s+chats)\s*$|"
                      r"^\s*(?:continue|resume)\s+(?:an?\s+)?(?:old|previous|earlier|saved|last)\s+(?:chat|conversation)\s*$")


def parse(raw):
    """-> {'say', 'action'} / {'say'} for the chat window commands, or None."""
    s = re.sub(r"(?i)^(?:(?:hey|ok|okay|eda|edi) )?jerry[ ,]+", "", (raw or "").strip())
    if _HISTORY.match(s):
        return {"say": " ", "action": {"kind": "chat_history", "fail_say": "I couldn't open the history."}}
    if _NEW.match(s):
        return {"say": " ", "action": {"kind": "chat_close", "clear": True, "fail_say": "Okay."}, "reset": True}
    if _CLOSE.match(s):
        return {"say": " ", "action": {"kind": "chat_close", "clear": False, "fail_say": "Okay."}}
    if _LAST.match(s):
        return {"say": last_say()}
    m = _SHOW.match(s)
    if m:
        return {"say": recall_say(m.group("q"))}
    return None
