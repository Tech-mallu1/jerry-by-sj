"""Open questions go to Gemini (Google's model) through its API; the phone only sends the question you spoke.

This module does the thinking around the web call: the request body, the answer text, spoken-friendly cleaning, errors in
plain words, a short conversation memory, and a privacy check that keeps anything secret on the phone. The HTTP call
itself is made by Gemini.kt. The API key lives only in the app's settings, never in this code or the repository.
"""
import json
import re

DEFAULT_MODEL = "gemini-2.5-flash"
URL = "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent"
_HIST = []                 # [(user, answer)] last few turns, so "and what about 8 GB?" makes sense
MAX_TURNS = 6
SPOKEN_LIMIT = 700

SYSTEM = (
    "You are Jerry, a friendly voice assistant on the user's Android phone. The user is Sai from Kerala; he speaks English and "
    "Malayalam. Answer in the language of the question (Malayalam script for Malayalam). Your answer is read aloud, so: "
    "plain sentences, no markdown, no bullet symbols, no emoji, no tables. Keep it short, usually 2 to 4 sentences, unless he asks "
    "for detail. For code or commands, give the short idea in words and keep the code itself minimal. Help with learning "
    "programming (Python especially), cyber security for defence and education, studies and everyday questions. For hacking "
    "questions, explain concepts and safe practice on his own lab or CTFs, not attacks on other people's systems. If you are not "
    "sure, say so rather than guessing. Never ask for passwords, OTPs or card numbers.")

# things that must never leave the phone
_SECRET = re.compile(r"(?i)\b(otp|one[- ]time password|password|passcode|pin number|cvv|card number|credit card|debit card|"
                     r"aadhaar|aadhar|pan number|account number|ifsc|upi pin|recovery code|seed phrase|private key|api key)\b|"
                     r"\b\d{4}[ -]?\d{4}[ -]?\d{4}[ -]?\d{4}\b|\b\d{12}\b")
_EXPLICIT = re.compile(r"(?is)^\s*(?:hey\s+|ok\s+|okay\s+)?(?:jerry[ ,]+)?(?:please\s+)?(?:ask|tell|check with|query)\s+"
                       r"(?:gemini|google ai|the ai|ai|ജെമിനി)\s*(?:to|about|that|:|,)?\s*(?P<q>.+?)\s*$")
_EXPLICIT2 = re.compile(r"(?is)^\s*(?:hey\s+|ok\s+|okay\s+)?(?:gemini|ജെമിനി)[ ,:]+(?P<q>.+?)\s*$")


def reset():
    del _HIST[:]


def explicit(raw):
    """'ask gemini what is a firewall' -> 'what is a firewall' ('' if not an explicit ask)."""
    for rx in (_EXPLICIT, _EXPLICIT2):
        m = rx.match(raw or "")
        if m and len(m.group("q").strip()) >= 2:
            return m.group("q").strip()
    return ""


def is_private(text):
    return bool(_SECRET.search(text or ""))


def worth_asking(text):
    """Should an unrecognised sentence go to Gemini? Skips noise (one or two words, filler)."""
    t = (text or "").strip()
    if len(t.split()) < 3 or len(t) < 8:
        return False
    return True


_DETAIL = re.compile(r"(?i)\b(how (?:do|to|can|does|should)|explain|in detail|step by step|steps|tutorial|guide|teach me|walk me through|"
                     r"what is|what are|difference between|why (?:do|does|is|are))\b")


def wants_detail(text):
    """'how to use burp suite', 'explain ...': a fuller answer, read out in full."""
    return bool(_DETAIL.search(text or ""))


def request_json(text, model=DEFAULT_MODEL, search=False, context=""):
    """The call as JSON: {'url', 'body'} for Gemini.kt to POST (the key is added by the app as a header).
    search=True lets Gemini look things up on Google first; context is Jerry's own saved notes on related questions."""
    contents = []
    for u, a in _HIST[-MAX_TURNS:]:
        contents.append({"role": "user", "parts": [{"text": u}]})
        contents.append({"role": "model", "parts": [{"text": a}]})
    contents.append({"role": "user", "parts": [{"text": text.strip()[:2000]}]})
    detail = wants_detail(text)
    gen = {"temperature": 0.7, "maxOutputTokens": 1500 if detail else 700}
    if "2.5" in model and "pro" not in model:
        gen["thinkingConfig"] = {"thinkingBudget": 0}      # answers in a second or two, not after long thinking
    sysx = SYSTEM
    if detail:
        sysx += " This question wants a fuller explanation: cover it properly in plain spoken sentences, about 8 to 14 sentences, in the order he would do things."
    if context:
        sysx += " Notes from earlier chats with him (use them to fit his level and avoid repeating, do not mention the notes): " + context[:1200]
    body = {"systemInstruction": {"parts": [{"text": sysx}]}, "contents": contents, "generationConfig": gen}
    if search:
        body["tools"] = [{"google_search": {}}]
    return json.dumps({"url": URL % (model or DEFAULT_MODEL), "body": body}, ensure_ascii=False)


def clean(text, limit=SPOKEN_LIMIT):
    """Markdown and symbols out, so it reads aloud well; long answers cut at a sentence."""
    t = text or ""
    t = re.sub(r"```.*?```", " (the code is on the screen) ", t, flags=re.S)
    t = re.sub(r"`([^`]*)`", r"\1", t)
    t = re.sub(r"\*\*?([^*]+)\*\*?", r"\1", t)
    t = re.sub(r"(?m)^\s{0,3}#{1,6}\s*", "", t)
    t = re.sub(r"(?m)^\s*(?:[-*•]|\d+[.)])\s+", "", t)
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"[_#>|]", " ", t)
    t = re.sub(r"\s*\n+\s*", ". ", t)
    t = re.sub(r"\.\s*\.", ".", t)
    t = re.sub(r"\s+", " ", t).strip()
    if len(t) > limit:
        cut = t[:limit]
        i = max(cut.rfind(". "), cut.rfind("? "), cut.rfind("! "))
        t = (cut[:i + 1] if i > 200 else cut) + " That's the short version."
    return t


def parse_response(raw, question=""):
    """Gemini's reply JSON -> the sentence to speak. Errors come back as plain words; a good answer is remembered."""
    try:
        d = json.loads(raw)
    except Exception:
        return "Gemini sent something I couldn't read."
    err = d.get("error")
    if err:
        return error_text(err.get("code"), err.get("status"), err.get("message"))
    try:
        c = d["candidates"][0]
        parts = c.get("content", {}).get("parts") or []
        text = " ".join(p.get("text", "") for p in parts).strip()
    except Exception:
        text = ""
    if not text:
        fb = (d.get("promptFeedback") or {}).get("blockReason")
        return "Gemini wouldn't answer that one." if fb else "Gemini gave no answer. Try asking in a different way."
    say = clean(text)
    if question:
        _HIST.append((question.strip()[:500], say[:900]))
        del _HIST[:-MAX_TURNS]
    return say


def error_text(code, status="", message=""):
    code = int(code or 0)
    st = (status or "").upper()
    if code == 429 or st == "RESOURCE_EXHAUSTED":
        return "Gemini's free limit is used up for now. Try again in a while, or tomorrow."
    if code in (401, 403) or st in ("PERMISSION_DENIED", "UNAUTHENTICATED"):
        return "Gemini didn't accept the key. Check it in Jerry's settings."
    if code == 400 and "api key" in (message or "").lower():
        return "The Gemini key looks wrong. Check it in Jerry's settings."
    if code == 404 or st == "NOT_FOUND":
        return "That Gemini model name isn't available. Change the model in Jerry's settings."
    if code == 400:
        return "Gemini couldn't take that request."
    if code >= 500:
        return "Gemini is having trouble right now. Try again in a moment."
    return "I couldn't reach Gemini."


def http_error_text(code, body=""):
    """Status code plus the error body from the server (may be JSON) -> words."""
    try:
        e = json.loads(body).get("error", {})
        return error_text(e.get("code") or code, e.get("status"), e.get("message"))
    except Exception:
        return error_text(code)


def display(text):
    """The answer as text for the screen: markdown marks off, line breaks and list dots kept, code kept."""
    t = text or ""
    t = re.sub(r"```[a-zA-Z0-9]*\n?", "", t)
    t = re.sub(r"\*\*?([^*\n]+)\*\*?", r"\1", t)
    t = re.sub(r"(?m)^\s{0,3}#{1,6}\s*", "", t)
    t = re.sub(r"(?m)^\s*[-*]\s+", "\u2022 ", t)
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"\n{3,}", "\n\n", t).strip()
    return t[:6000]


def parse_full(raw, question="", remember=None):
    """Gemini's reply -> JSON {ok, say, show}: what to speak and what to type on the screen.
    A good answer is added to the short chat memory and, through remember(question, show, say), to the saved notes."""
    try:
        d = json.loads(raw)
    except Exception:
        return json.dumps({"ok": False, "say": "Gemini sent something I couldn't read.", "show": ""})
    if d.get("error"):
        return json.dumps({"ok": False, "say": error_text(d["error"].get("code"), d["error"].get("status"), d["error"].get("message")), "show": ""})
    try:
        parts = d["candidates"][0].get("content", {}).get("parts") or []
        text = " ".join(p.get("text", "") for p in parts).strip()
    except Exception:
        text = ""
    if not text:
        fb = (d.get("promptFeedback") or {}).get("blockReason")
        return json.dumps({"ok": False, "show": "", "say": "Gemini wouldn't answer that one." if fb else "Gemini gave no answer. Try asking in a different way."})
    detail = wants_detail(question)
    say = clean(text, 1800 if detail else SPOKEN_LIMIT)
    show = display(text)
    if question:
        _HIST.append((question.strip()[:500], say[:900]))
        del _HIST[:-MAX_TURNS]
        if remember:
            try:
                remember(question, show, say)
            except Exception:
                pass
    return json.dumps({"ok": True, "say": say, "show": show}, ensure_ascii=False)
