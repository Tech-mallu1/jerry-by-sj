"""Reads Google's AI Mode answer from the Google app's screen (nodes from the accessibility service) and turns it into text to type and speak.

GoogleAi.kt opens AI Mode, types the question, and every second or so hands the screen's nodes here. The answer is the paragraph text
between the tab row at the top and the "Ask anything" bar at the bottom; each time the page is scrolled, only lines not seen before are added."""
import json
import re

import gemini
import qa

TOP = 0.165        # fraction of the screen height: above this are the tab row and header
BOTTOM = 0.835     # below this are the Ask anything bar and the navigation tabs
_NOISE = {"sign in", "sign in to google", "ai mode", "all", "shopping", "images", "videos", "short videos", "news", "maps", "more", "ask anything", "search", "home",
          "notifications", "activity", "thinking", "searching", "show all", "show more", "copy", "share", "good response", "bad response",
          "sources", "listen", "feedback", "related", "dive deeper", "send", "submit", "microphone", "voice search", "add", "new chat", "history"}
_NOISE_RX = re.compile(r"(?i)^(ai responses? may include mistakes.*|learn more|\d+ sites?|\+\d+|"
                       r"(?:reddit|youtube|quora|wikipedia|amazon|flipkart|croma|medium|github|x|facebook|instagram)\b.{0,30}(?:\+\d+)?)$")
_URLBAR = re.compile(r"(?i)^(?:https?://)?(?:www\.)?google\.[a-z.]+/search.*$")
_CHIP = re.compile(r"^.{2,40}\s·\s.{0,40}$")


def _norm(s):
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def _is_bubble(low, q):
    """The question's own bubble on the page (a long follow-up prompt may be shown cut short)."""
    if not q or not low:
        return False
    if low == q or (low.startswith(q) and len(low) <= len(q) + 3):
        return True
    if len(q) >= 40 and len(low) >= 30 and low.startswith(q[:40]):
        return True
    if low.startswith("earlier i asked") or "now answer my follow-up question" in low:      # the follow-up prompt, shown split or cut short
        return True
    return len(low) >= 15 and len(q) > len(low) and low in q                               # one wrapped piece of a long prompt


_SHORT = re.compile(r"(?i)^\s*(?:(?:(?:hey|ok|okay|eda|edi) )?jerry[, ]*)?(?:(?:and|so|then|now)\s+)?(?:"
                    r"who(?:'s| is| was| are| were| won| wrote| invented| discovered| created| founded| directed| played| sang| owns| made)?\b|"
                    r"whom\b|whose\b|when\b|where\b|which\b|how\s+(?:many|much|old|tall|long|far|big|fast|high|deep|heavy)\b|"
                    r"what(?:'s| is| was| are)?\s+(?:the\s+)?(?:name|capital|currency|population|date|year|price|score|total|size|height|speed|distance|time)\b|"
                    r"name\s+(?:of|the)\b|capital\s+of\b|(?:current\s+)?(?:president|prime minister|ceo|chief minister)\s+of\b)")
_LONG = re.compile(r"(?i)\b(explain|describe|why|steps?|tutorial|guide|difference|compare|vs\.?|tell me about|how (?:to|do|does|can|should|would)|"
                   r"what (?:is|are|does|do) (?:a |an |the )?\w+ (?:mean|work|do)|in detail|elaborate|summary|summar[iy]se|history of|pros and cons)\b")


def _core(question):
    q = question or ""
    i = q.lower().rfind("follow-up question:")
    return q[i + len("follow-up question:"):].strip() if i >= 0 else q.strip()


def style(question):
    """'short' for who / when / where / which / how many / name-of questions (a word or a few words is the answer);
    'full' for explain, how, what, why questions (a description is wanted)."""
    q = _core(question)
    if not q or _LONG.search(q):
        return "full"
    return "short" if _SHORT.match(q) else "full"


SHORT_RULE = "Reply with only the answer, one to five words, no sentence and no explanation."


def build_prompt(question, turns_json="[]"):
    """What to type into AI Mode. After earlier turns in the same chat window (or a reopened saved chat) the last answers are sent as
    context, because every question opens a fresh AI Mode page in the background."""
    try:
        turns = [t for t in json.loads(turns_json) if isinstance(t, list) and len(t) == 2][-2:]
    except Exception:
        turns = []
    rule = (" " + SHORT_RULE) if style(question) == "short" else ""
    if not turns:
        return question + rule
    ctx = " ".join('Earlier I asked: "%s" and the answer was: "%s".' % (q.strip()[:200], re.sub(r"\s+", " ", a).strip()[:350]) for q, a in turns)
    return "%s Now answer my follow-up question: %s%s" % (ctx, question, rule)


def extract(nodes_json, question="", screen_h=0):
    """-> JSON list of the answer's lines in reading order, from one screen's nodes."""
    try:
        nodes = json.loads(nodes_json)
    except Exception:
        return "[]"
    h = int(screen_h) or max([n["b"][3] for n in nodes if n.get("b")] or [2400])
    q = _norm(question)
    qy = -1                                            # the newest bubble holding the question: only what comes after it is the answer
    if q:
        for n in nodes:
            b = n.get("b"); low = _norm((n.get("t") or n.get("d") or ""))
            if b and not n.get("e") and low and _is_bubble(low, q):
                qy = max(qy, b[1])
    rows = []
    for n in nodes:
        b = n.get("b")
        t = (n.get("t") or "").strip() or ((n.get("d") or "").strip() if not n.get("c") else "")
        if not b or not t or n.get("e"):
            continue
        cy = (b[1] + b[3]) / 2.0
        if qy >= 0 and b[1] <= qy:
            continue
        if cy < TOP * h or cy > BOTTOM * h:
            continue
        low = _norm(t)
        if low in _NOISE or _NOISE_RX.match(t) or _CHIP.match(t) or _URLBAR.match(t) or _is_bubble(low, q) or low == q:
            continue
        if len(low) < 2:
            continue
        rows.append((b[1], b[0], t))
    rows.sort()
    out = []
    for _y, _x, t in rows:
        if not out or _norm(out[-1]) != _norm(t):
            out.append(t)
    return json.dumps(out, ensure_ascii=False)


def merge(acc, lines):
    """Adds the lines not seen yet (compared ignoring spacing and case) to acc, keeping order. A line that is the longer, finished form of one
    already kept (the answer was still being written) replaces it. Returns how many lines were new or longer."""
    keys = [_norm(x) for x in acc]
    new = 0
    for ln in lines:
        k = _norm(ln)
        if not k or k in keys:
            continue
        grown = next((i for i, o in enumerate(keys) if len(o) >= 20 and k.startswith(o)), -1)
        if grown >= 0:
            acc[grown], keys[grown] = ln, k
        elif any(len(k) >= 20 and o.startswith(k) for o in keys):
            continue                                  # an older, shorter view of a line we already hold
        else:
            acc.append(ln); keys.append(k)
        new += 1
    return new


def merge_json(acc_json, lines_json):
    try:
        acc, lines = json.loads(acc_json), json.loads(lines_json)
    except Exception:
        return json.dumps({"acc": [], "new": 0})
    n = merge(acc, lines)
    return json.dumps({"acc": acc, "new": n}, ensure_ascii=False)


# ---- reading the page from Jerry's own hidden browser (the whole page text at once, no scrolling needed)
_BLOCK = re.compile(r"(?i)unusual traffic|not a robot|captcha|automated queries")
_CONSENT = re.compile(r"(?i)before you continue|reject all")
_FOOT = re.compile(r"(?i)^ai responses? may include mistakes")
_CITE = re.compile(r"^\[?\d{1,3}\]?$")
_WEBNOISE = {"skip to main content", "accessibility help", "accessibility feedback", "settings", "privacy", "terms", "send feedback", "help",
             "google", "web", "forums", "books", "flights", "finance", "tools", "ask a follow-up", "ask follow-up", "add to conversation",
             "thumbs up", "thumbs down", "feedback", "main menu", "google apps", "google account", "cancel", "clear"}


def page_lines(page_json, question=""):
    """One reading of the hidden browser's page -> JSON {state: ok|loading|blocked|consent, lines, done, bubble}.
    page_json is {"t": the page text, "u": the address}. done = the 'AI responses may include mistakes' note is showing (the answer is finished)."""
    try:
        d = json.loads(page_json)
        text = d.get("t") or ""
    except Exception:
        return json.dumps({"state": "loading", "lines": [], "done": False, "bubble": False})
    if _BLOCK.search(text[:1500]):
        return json.dumps({"state": "blocked", "lines": [], "done": False, "bubble": False})
    if _CONSENT.search(text[:1500]) and "ai mode" not in text[:400].lower():
        return json.dumps({"state": "consent", "lines": [], "done": False, "bubble": False})
    raw = [re.sub(r"\s+", " ", x).strip() for x in text.splitlines()]
    raw = [x for x in raw if x]
    q = _norm(question)
    done = any(_FOOT.match(x) for x in raw)
    cut = -1
    for i, x in enumerate(raw):
        if _is_bubble(_norm(x), q):
            cut = i
    body = raw[cut + 1:] if cut >= 0 else raw
    out = []
    for x in body:
        low = _norm(x)
        if (low in _NOISE or low in _WEBNOISE or _NOISE_RX.match(x) or _CHIP.match(x) or _URLBAR.match(x) or _CITE.match(x)
                or _FOOT.match(x) or len(low) < 2 or _is_bubble(low, q)):
            continue
        if not out or _norm(out[-1]) != low:
            out.append(x)
    return json.dumps({"state": "ok", "lines": out, "done": done, "bubble": cut >= 0}, ensure_ascii=False)


def finish(question, lines_json):
    """-> JSON {ok, say, show}; a real answer is saved in Jerry's notes."""
    try:
        lines = json.loads(lines_json)
    except Exception:
        lines = []
    lines = [x for x in lines if isinstance(x, str) and x.strip()]
    short = style(question) == "short"
    if not lines or sum(len(x) for x in lines) < (2 if short else 25):
        return json.dumps({"ok": False, "show": "", "say": "I couldn't read an answer from Google AI Mode."})
    if short:                                          # one line, even if AI Mode wrote more: the first line is the answer
        first = re.sub(r"\s+", " ", lines[0]).strip().rstrip(".")
        lines = [first[:160]]
    text = "\n\n".join(lines)
    show = gemini.display(text)
    say = gemini.clean(text)
    try:
        qa.remember(question, show, say)
    except Exception:
        pass
    return json.dumps({"ok": True, "say": say, "show": show}, ensure_ascii=False)
