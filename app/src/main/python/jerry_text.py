# -*- coding: utf-8 -*-
"""Text helpers for Jerry: normalisation, Malayalam transliteration, fuzzy matching.

Pure standard library only, so the APK needs no pip packages.
"""
import difflib
import re

_ML_RANGE = re.compile(r"[ഀ-ൿ]")
_JOINERS = re.compile(r"[‌‍]")
_JUNK = re.compile(r"[^\w@.\-ഀ-ൿ\s]", re.UNICODE)


def is_ml(s):
    return bool(_ML_RANGE.search(s or ""))


def norm(s):
    """Lower-case, strip joiners/punctuation, collapse spaces. Keeps @ . - and Malayalam."""
    s = (s or "").lower()
    s = _JOINERS.sub("", s)
    s = _JUNK.sub(" ", s)
    s = s.replace("_", " ")
    s = re.sub(r"(?<!\w)[.\-]+(?!\w)", " ", s)  # lone dots/dashes
    s = re.sub(r"\s+", " ", s).strip()
    return s


def has_word(text, word):
    """Whole-word match for Latin keywords; substring match for Malayalam (agglutinative)."""
    word = _JOINERS.sub("", word.lower())
    if is_ml(word):
        return word in text
    word = norm(word)
    if not word:
        return False
    return re.search(r"(?<!\w)" + re.escape(word) + r"(?!\w)", text) is not None


def has_any(text, words):
    return any(has_word(text, w) for w in words)


def strip_words(text, words):
    """Remove keywords from text (Latin as whole words, Malayalam as substrings)."""
    out = text
    for w in sorted(words, key=len, reverse=True):
        w = _JOINERS.sub("", w.lower())
        if is_ml(w):
            out = out.replace(w, " ")
        else:
            w = norm(w)
            if w:
                out = re.sub(r"(?<!\w)" + re.escape(w) + r"(?!\w)", " ", out)
    return re.sub(r"\s+", " ", out).strip()


# --------------------------------------------------------------------------
# Malayalam -> Latin (rough, ISO-15919-like, good enough for name matching)
# --------------------------------------------------------------------------
_VOWELS = {"അ": "a", "ആ": "aa", "ഇ": "i", "ഈ": "ee", "ഉ": "u", "ഊ": "oo", "ഋ": "ru",
           "എ": "e", "ഏ": "e", "ഐ": "ai", "ഒ": "o", "ഓ": "o", "ഔ": "au"}
_SIGNS = {"ാ": "aa", "ി": "i", "ീ": "ee", "ു": "u", "ൂ": "oo", "ൃ": "ru", "െ": "e",
          "േ": "e", "ൈ": "ai", "ൊ": "o", "ോ": "o", "ൌ": "au", "ൗ": "au"}
_CONS = {"ക": "k", "ഖ": "kh", "ഗ": "g", "ഘ": "gh", "ങ": "ng", "ച": "ch", "ഛ": "chh",
         "ജ": "j", "ഝ": "jh", "ഞ": "nj", "ട": "t", "ഠ": "th", "ഡ": "d", "ഢ": "dh",
         "ണ": "n", "ത": "th", "ഥ": "th", "ദ": "d", "ധ": "dh", "ന": "n", "പ": "p",
         "ഫ": "f", "ബ": "b", "ഭ": "bh", "മ": "m", "യ": "y", "ര": "r", "ല": "l",
         "വ": "v", "ശ": "sh", "ഷ": "sh", "സ": "s", "ഹ": "h", "ള": "l", "ഴ": "zh", "റ": "r"}
_CHILLU = {"ൺ": "n", "ൻ": "n", "ർ": "r", "ൽ": "l", "ൾ": "l", "ൿ": "k"}
_VIRAMA = "്"


def translit(s):
    s = _JOINERS.sub("", s or "")
    out = []
    i, n = 0, len(s)
    while i < n:
        ch = s[i]
        if ch in _CONS:
            out.append(_CONS[ch])
            nxt = s[i + 1] if i + 1 < n else ""
            if nxt in _SIGNS:
                out.append(_SIGNS[nxt])
                i += 1
            elif nxt == _VIRAMA:
                i += 1
            else:
                out.append("a")
        elif ch in _VOWELS:
            out.append(_VOWELS[ch])
        elif ch in _CHILLU:
            out.append(_CHILLU[ch])
        elif ch == "ം":
            out.append("m")
        elif ch == "ഃ":
            out.append("h")
        elif ch in _SIGNS or ch == _VIRAMA:
            pass
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def phon(s):
    """Phonetic-ish key so 'Jon', 'John', 'ജോൺ' and 'Ann', 'Anu' compare sensibly."""
    s = norm(s)
    if is_ml(s):
        s = translit(s)
    s = s.lower()
    for a, b in (("ph", "f"), ("sh", "s"), ("ch", "c"), ("th", "t"), ("dh", "d"), ("kh", "k"),
                 ("gh", "g"), ("bh", "b"), ("zh", "l"), ("ee", "i"), ("oo", "u"), ("aa", "a"),
                 ("w", "v"), ("z", "s"), ("q", "k"), ("x", "ks")):
        s = s.replace(a, b)
    s = re.sub(r"(.)\1+", r"\1", s)       # collapse doubles
    s = re.sub(r"[^a-z0-9 ]", "", s)
    return s.strip()


def _ratio(a, b):
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def score(query, cand):
    """0..1 similarity between a spoken query and a candidate name/label."""
    q, c = norm(query), norm(cand)
    if not q or not c:
        return 0.0
    if q == c:
        return 1.0
    pq, pc = phon(q), phon(c)
    best = max(_ratio(q, c), _ratio(pq, pc))
    if pq and pc and pq == pc:
        best = max(best, 0.97)
    if pq and (pc.startswith(pq) or pq in pc.split()):
        best = max(best, 0.88)
    qt, ct = pq.split(), pc.split()
    if qt and ct:  # best token pairing
        tok = sum(max(_ratio(x, y) for y in ct) for x in qt) / len(qt)
        best = max(best, tok * 0.93)
    return best


def rank(query, candidates, key=lambda x: x):
    """Return [(score, item)] best first."""
    res = [(score(query, key(c)), c) for c in candidates]
    res.sort(key=lambda t: t[0], reverse=True)
    return res
