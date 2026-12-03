"""Voice lock: Jerry answers only the owner's voice. The sound analysis (speaker vectors) is done in Kotlin with Vosk's small speaker model;
this file holds the spoken commands and the replies to the voice-sample markers Kotlin sends after each learning sentence."""
import re

_LEARN = re.compile(r"(?i)^\s*(?:jerry[, ]+)?(?:learn|train|record|remember|enrol+|teach(?:\s+yourself)?|study)(?:\s+to\s+know)?\s+my\s+voice(?:\s+again)?\s*$")
_ON = re.compile(r"(?i)^\s*(?:jerry[, ]+)?(?:(?:turn|switch)\s+on\s+(?:the\s+)?voice\s+lock|voice\s+lock\s+on|lock\s+(?:to|onto)\s+my\s+voice|"
                 r"(?:only\s+)?(?:listen|respond|answer|obey|reply)\s+(?:only\s+)?(?:to\s+)?(?:me|my\s+voice)(?:\s+only)?|only\s+my\s+voice)\s*$")
_OFF = re.compile(r"(?i)^\s*(?:jerry[, ]+)?(?:(?:turn|switch)\s+off\s+(?:the\s+)?voice\s+lock|voice\s+lock\s+off|stop\s+(?:the\s+)?voice\s+lock|"
                  r"listen\s+to\s+(?:everyone|everybody|anyone|all)|respond\s+to\s+(?:everyone|everybody|anyone))\s*$")
_FORGET = re.compile(r"(?i)^\s*(?:jerry[, ]+)?(?:forget|delete|remove|erase)\s+my\s+voice\s*$")
_SAMPLE = re.compile(r"(?i)^\s*voice sample (taken|too short) ?(\d+)? ?(?:of (\d+))?\s*$")


def parse(raw):
    """None or {say, kind: learn|lock_on|lock_off|forget}  (for samples: {say} only)."""
    t = (raw or "").strip()
    if not t:
        return None
    m = _SAMPLE.match(t)
    if m:
        if m.group(1).lower() == "too short":
            return {"say": "That was too short. Say a longer sentence, a few seconds."}
        n, of = int(m.group(2) or 0), int(m.group(3) or 3)
        if n >= of:
            return {"say": "Done. I know your voice now. I'll only answer you."}
        return {"say": "Got it. Say another sentence, %d more." % (of - n)}
    if _LEARN.match(t):
        return {"kind": "learn", "say": "Okay. I'll learn your voice. Say three different sentences, one after the other, in your normal voice."}
    if _ON.match(t):
        return {"kind": "lock_on", "say": "Voice lock on. I'll only answer your voice. If I don't know it yet, say three sentences now."}
    if _OFF.match(t):
        return {"kind": "lock_off", "say": "Voice lock off. I'll answer anyone."}
    if _FORGET.match(t):
        return {"kind": "forget", "say": "I've forgotten your voice and switched the voice lock off."}
    return None
