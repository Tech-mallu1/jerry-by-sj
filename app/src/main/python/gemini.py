"""Text helpers for open questions, which Jerry asks to Google's AI Mode in the Google app (see aimode.py and GoogleAi.kt).
No API and no key: the question is typed into the Google app and the answer is read from the screen."""
import re

SPOKEN_LIMIT = 2500        # the whole answer is read out; very long ones are cut at a sentence

# things that must never leave the phone
_SECRET = re.compile(r"(?i)\b(otp|one[- ]time password|password|passcode|pin number|cvv|card number|credit card|debit card|"
                     r"aadhaar|aadhar|pan number|account number|ifsc|upi pin|recovery code|seed phrase|private key|api key)\b|"
                     r"\b\d{4}[ -]?\d{4}[ -]?\d{4}[ -]?\d{4}\b|\b\d{12}\b")
_WHO = r"(?:google\s+ai\s+mode|google\s+ai|ai\s+mode|gemini|the\s+ai|ai|ജെമിനി)"
_EXPLICIT = re.compile(r"(?is)^\s*(?:hey\s+|ok\s+|okay\s+)?(?:jerry[ ,]+)?(?:please\s+)?(?:ask|tell|check with|query)\s+"
                       + _WHO + r"\s*(?:to|about|that|:|,)?\s*(?P<q>.+?)\s*$")
_EXPLICIT2 = re.compile(r"(?is)^\s*(?:hey\s+|ok\s+|okay\s+)?(?:gemini|ai\s+mode|ജെമിനി)[ ,:]+(?P<q>.+?)\s*$")


def reset():
    return None


def explicit(raw):
    """'ask google ai mode what is a firewall' -> 'what is a firewall' ('' if not an explicit ask)."""
    for rx in (_EXPLICIT, _EXPLICIT2):
        m = rx.match(raw or "")
        if m and len(m.group("q").strip()) >= 2:
            return m.group("q").strip()
    return ""


def is_private(text):
    return bool(_SECRET.search(text or ""))


def worth_asking(text):
    """Should an unrecognised sentence go to AI Mode? Skips noise (one or two words, filler)."""
    t = (text or "").strip()
    return not (len(t.split()) < 3 or len(t) < 8)


def clean(text, limit=SPOKEN_LIMIT):
    """Markdown and symbols out, so it reads aloud well; very long answers cut at a sentence."""
    t = text or ""
    t = re.sub(r"```.*?```", " (the code is on the screen) ", t, flags=re.S)
    t = re.sub(r"`([^`]*)`", r"\1", t)
    t = re.sub(r"\*\*?([^*]+)\*\*?", r"\1", t)
    t = re.sub(r"(?m)^\s{0,3}#{1,6}\s*", "", t)
    t = re.sub(r"(?m)^\s*(?:[-*•]|\d+[.)])\s+", "", t)
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"[_#>|•]", " ", t)
    t = re.sub(r"\s*\n+\s*", ". ", t)
    t = re.sub(r"([.!?])\s*\.", r"\1", t)
    t = re.sub(r"\.\s*\.", ".", t)
    t = re.sub(r"\s+", " ", t).strip()
    if len(t) > limit:
        cut = t[:limit]
        i = max(cut.rfind(". "), cut.rfind("? "), cut.rfind("! "))
        t = (cut[:i + 1] if i > limit // 3 else cut) + " That's the short version."
    return t


def display(text):
    """The answer as text for the screen: markdown marks off, line breaks and list dots kept, code kept."""
    t = text or ""
    t = re.sub(r"```[a-zA-Z0-9]*\n?", "", t)
    t = re.sub(r"\*\*?([^*\n]+)\*\*?", r"\1", t)
    t = re.sub(r"(?m)^\s{0,3}#{1,6}\s*", "", t)
    t = re.sub(r"(?m)^\s*[-*]\s+", "• ", t)
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"\n{3,}", "\n\n", t).strip()
    return t[:8000]
