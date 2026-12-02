"""Tells Jerry's own voice apart from yours when the recogniser hears both.

Jerry knows exactly what it just said, so words that match that text are echo. Anything else is you talking over Jerry.
strip_echo() returns what is left of what was heard once Jerry's own words are taken out ('' if it was all echo).
"""
import re
import time

_RECENT = []                 # [(time, [words])] what Jerry said lately
KEEP_SECONDS = 25


def _words(s):
    return re.findall(r"[a-z0-9ഀ-ൿ']+", (s or "").lower())


def said(text, now=None):
    """Jerry is speaking (or has just spoken) this text."""
    now = time.time() if now is None else now
    _RECENT.append((now, _words(text)))
    del _RECENT[:-12]


def reset():
    del _RECENT[:]


def strip_echo(heard, now=None, window=KEEP_SECONDS):
    now = time.time() if now is None else now
    hw = _words(heard)
    if not hw:
        return ""
    spoken = []
    for ts, ws in _RECENT:
        if now - ts <= window:
            spoken.extend(ws)
    if not spoken:
        return (heard or "").strip()
    keep = [True] * len(hw)
    sset = set(spoken)
    # a run of 3+ heard words that appears in the same order in Jerry's text is echo (one or two shared words are not: "black blue" can be an answer)
    i = 0
    while i < len(hw):
        best = 0
        for j in range(len(spoken)):
            k = 0
            while i + k < len(hw) and j + k < len(spoken) and hw[i + k] == spoken[j + k]:
                k += 1
            best = max(best, k)
        if best >= 3:
            for k in range(best):
                keep[i + k] = False
            i += best
        else:
            i += 1
    if all(keep):
        return (heard or "").strip()
    left = [w for w, kp in zip(hw, keep) if kp]
    # leftover single words that Jerry also said are most likely mis-hearings of its own voice
    if len(left) <= 2 and all(w in sset for w in left):
        return ""
    return " ".join(left)


def is_echo(heard, now=None):
    return strip_echo(heard, now) == ""
