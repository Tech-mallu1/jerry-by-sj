"""Telegram helpers: look up who an unknown number belongs to (the Truecaller chat), and download a movie (the movie bot chat).

This file understands the commands, reads what the bots replied from the screen, remembers the numbers, and picks the quality.
TgBot.kt does the opening and tapping.
"""
import json
import re
import time

_P = {"path": ""}
_D = {"book": {}}
_S = {"choice_until": 0.0, "opts": []}

UI_NOISE = re.compile(r"^(message|send|type a message|voice message|attach|attach file|emoji.*|record.*|more options|search|back|"
                      r"seen|delivered|sent|today|yesterday|menu|call|video call|forward|reply|copy|edit|online|last seen.*|bot|"
                      r"\d{1,2}:\d{2}(\s?[ap]m)?|[✓✔]+)$", re.I)


def init(path):
    _P["path"] = path
    try:
        with open(path, encoding="utf-8") as f:
            _D["book"] = json.load(f).get("book", {})
    except Exception:
        _D["book"] = {}


def _save():
    if not _P["path"]:
        return
    try:
        with open(_P["path"], "w", encoding="utf-8") as f:
            json.dump(_D, f, ensure_ascii=False)
    except Exception:
        pass


def reset_for_tests():
    _P["path"] = ""
    _D["book"] = {}
    _S["choice_until"] = 0.0
    _S["opts"] = []


def digits(s):
    return re.sub(r"\D", "", s or "")


def _norm_number(s):
    d = digits(s)
    return d[-10:] if len(d) >= 10 else d


# ------------------------------------------------------------------ commands
_LOOK = re.compile(r"\b(?:who(?:'s| is| owns| called| was)|whose|find (?:the )?name|name of|check (?:this |the )?number|truecaller|true caller|"
                   r"look ?up|identify|unknown (?:number|caller)|who called)\b", re.I)
_MOVIE = re.compile(r"\b(download|get|fetch|find)\b.*\b(movie|film|picture|cinema)\b|\b(movie|film)\b.*\b(download)\b|സിനിമ", re.I)


def _number_in(raw):
    """A phone number in the sentence, even when spoken digit by digit ('9 8 7 6 5 ...')."""
    best = ""
    for m in re.finditer(r"\+?\d[\d\s\-]{5,}\d", raw or ""):
        d = digits(m.group())
        if len(d) >= 7 and len(d) > len(best):
            best = d
    return best


def parse(raw):
    low = re.sub(r"\s+", " ", re.sub(r"^(?:(?:hey|ok|okay|eda|edi) )?jerry\b[ ,]*", "", (raw or "").strip().lower()))
    if not low:
        return None
    if _MOVIE.search(low) and not re.search(r"\bnumber\b", low):
        name = low
        name = re.sub(r"\b(?:please|can you|could you|for me|in telegram|on telegram|from telegram|download|downloading|get|fetch|find|the|a|an|movie|film|picture|cinema|named|called|name|of)\b", " ", name)
        name = re.sub(r"സിനിമ|ഡൗൺലോഡ്|ചെയ്യൂ|ചെയ്യുക|ചെയ്യണം", " ", name)
        name = re.sub(r"\s+", " ", name).strip(" .,'\"")
        return {"mode": "movie", "name": name}
    if _LOOK.search(low) or re.search(r"ആരുടെ|ഈ നമ്പർ|നമ്പർ ആരുടേ", low):
        num = _number_in(low)
        if re.search(r"who called|last caller|last call|missed call|unknown caller|who just called|who rang", low) and not num:
            return {"mode": "lookup", "number": "", "source": "calllog"}
        if re.search(r"\b(number|caller|call|truecaller|true caller)\b|നമ്പർ", low) or num:
            return {"mode": "lookup", "number": num, "source": "number" if num else "clipboard",
                    "again": bool(re.search(r"\b(again|refresh|fresh|recheck)\b", low))}
    return None


# ------------------------------------------------------------------ number book
def known(number):
    return _D["book"].get(_norm_number(number))


def remember(number, name, detail=""):
    k = _norm_number(number)
    if not k or not name:
        return
    _D["book"][k] = {"name": name, "detail": detail[:300], "at": int(time.time())}
    _save()


def known_say(number):
    r = known(number)
    if not r:
        return ""
    return "%s is saved as %s." % (_spoken_number(number), r["name"])


def _spoken_number(n):
    d = digits(n)
    return " ".join(d[-10:]) if d else "That number"


# ------------------------------------------------------------------ reading the chat
def _lab(n):
    return ((n.get("t") or "") or (n.get("d") or "")).strip()


def _nodes(nodes_json):
    try:
        return [n for n in json.loads(nodes_json) if n.get("b")]
    except Exception:
        return []


def find_number(nodes_json):
    """The number in the lowest chat bubble that looks like a number (the one you just pasted and sent)."""
    best = None
    for n in _nodes(nodes_json):
        lab = _lab(n)
        if re.fullmatch(r"\+?[\d\s\-()]{7,20}", lab) and len(digits(lab)) >= 7:
            if best is None or n["b"][1] > best[1]:
                best = (digits(lab), n["b"][1])
    return best[0] if best else ""


def reply_after(nodes_json, marker):
    """Everything the bot wrote below your last message that contains `marker` (digits or movie name).
    Your own message is the right-aligned one (the bot's bubble quotes your text too, so the last match is not it)."""
    nodes = _nodes(nodes_json)
    mk = (marker or "").lower()
    mkd = digits(marker)
    hits = []
    for n in nodes:
        lab = _lab(n).lower()
        if (mkd and len(mkd) >= 6 and mkd[-6:] in digits(lab)) or (not mkd and mk and mk in lab):
            hits.append(n)
    if not hits:
        return ""
    right = max(n["b"][2] for n in nodes)
    mine_c = [n for n in hits if (n["b"][0] + n["b"][2]) / 2 > right * 0.55 and not n.get("e")]
    mine = max(mine_c, key=lambda n: n["b"][1]) if mine_c else min(hits, key=lambda n: n["b"][1])
    lines = []
    for n in sorted(nodes, key=lambda x: (x["b"][1], x["b"][0])):
        if n["b"][1] <= mine["b"][1] + 2 or n is mine:
            continue
        lab = _lab(n)
        if not lab or UI_NOISE.match(lab) or n.get("e") or re.fullmatch(r"(?:\+?[\d\s\-()]{7,20})", lab) and (n["b"][0] + n["b"][2]) / 2 > right * 0.55:
            continue
        lines.append(lab)
    return "\n".join(lines)


_INVALID = re.compile(r"invalid number|enter a valid|not a valid", re.I)
_NOTFOUND = re.compile(r"no (?:result|info|data|record)|couldn.t find|could not find|unable to find|no name", re.I)
_WAITING = re.compile(r"searching|please wait|loading|processing|fetching|looking", re.I)


def reply_state(reply):
    """'wait' (the bot is still working), 'none' (nothing found), 'ok'."""
    if not reply.strip():
        return "wait"
    if _INVALID.search(reply):
        return "invalid"
    if _NOTFOUND.search(reply):
        return "none"
    real = [ln for ln in reply.split("\n") if ln.strip() and not _WAITING.search(ln)]
    return "ok" if real else "wait"


def parse_name(reply):
    """The first 'Name: ...' that is a real name ('Name: Not Found' is skipped)."""
    for m in re.finditer(r"(?:^|\n)\s*(?:[^\w\n]{0,3})?(?:name|caller(?: name)?|owner|full name|holder)\s*[:\-–=]\s*(.+)", reply, re.I):
        v = m.group(1).strip(" *_`")[:80]
        if v and not re.fullmatch(r"(?:not found|unknown|n/?a|none|no name|-+)", v, re.I):
            return v
    if re.search(r"(?:^|\n)\s*name\s*[:\-–=]", reply, re.I):
        return ""                                   # the bot has a Name line and it says not found
    return ""


def finish_lookup(number, reply):
    st = reply_state(reply)
    n = number or ""
    if st == "invalid":
        return "The Truecaller chat says that is not a valid number."
    if st == "none":
        return "The Truecaller chat has nothing for %s." % _spoken_number(n)
    name = parse_name(reply)
    if not name:
        carrier = re.search(r"carrier\s*[:\-]\s*(.+)", reply, re.I)
        return "Truecaller has no name for %s%s." % (_spoken_number(n), (", but it is an %s number" % carrier.group(1).strip(" *_`")) if carrier else "")
    rest = []
    for ln in reply.split("\n"):
        if re.search(r"carrier|location|operator|spam|email|country|city|state", ln, re.I):
            rest.append(ln.strip(" *_`"))
    remember(n, name, "; ".join(rest))
    extra = (" " + rest[0] + ".") if rest else ""
    return "%s belongs to %s.%s I saved it." % (_spoken_number(n), name, extra)


# ------------------------------------------------------------------ movie quality options
_Q = re.compile(r"(?<![\d.,])(2160p?|4k|1440p?|1080p?|720p?|480p?|360p?(?!\d)|\bfhd\b|\buhd\b|\bhd\b)", re.I)
_SZ = re.compile(r"(\d+(?:\.\d+)?)\s*(gb|mb)\b", re.I)


def _mb(s):
    m = _SZ.search(s or "")
    if not m:
        return 0.0
    v = float(m.group(1))
    return v * 1024 if m.group(2).lower() == "gb" else v


def _qnum(s):
    m = _Q.search(s or "")
    if not m:
        return 0
    t = m.group(1).lower()
    return {"4k": 2160, "uhd": 2160, "fhd": 1080, "hd": 720}.get(t) or int(re.sub(r"\D", "", t) or 0)


_OPT_START = re.compile(r"^\s*[\[(]?\s*\d+(?:[.,]\d+)?\s*(?:gb|mb)\s*[\])]", re.I)


def _merge_lines(nodes):
    """Telegram X shows options as text links that wrap over two lines ("[1.05 GB] Name" / "1080p ... mkv"). Join them."""
    srt = sorted(nodes, key=lambda n: (n["b"][1], n["b"][0]))
    out, i = [], 0
    while i < len(srt):
        n = srt[i]
        if _OPT_START.match(_lab(n)) and not n.get("e"):
            lab, b, j = _lab(n), list(n["b"]), i + 1
            while j < len(srt) and srt[j]["b"][1] - b[3] < 90 and not _OPT_START.match(_lab(srt[j])) \
                    and not re.match(r"^(?:■\s*)?pages|^\d+/\d+$|^next", _lab(srt[j]), re.I) and not srt[j].get("e"):
                lab += " " + _lab(srt[j]); b[3] = max(b[3], srt[j]["b"][3]); j += 1
            m = dict(n); m["t"] = lab; m["d"] = ""; m["b"] = [n["b"][0], n["b"][1], max(n["b"][2], b[2]), n["b"][3]]
            m["c"] = True                                    # a tappable link
            out.append(m); i = j
        else:
            out.append(n); i += 1
    return out


def parse_options(nodes_json):
    nodes = _merge_lines(_nodes(nodes_json))
    opts = []
    for n in nodes:
        lab = _lab(n)
        q = _qnum(lab)
        if not q or n.get("e") or len(lab) > 200:
            continue
        size = _mb(lab)
        if not size:
            for m in nodes:
                if m is not n and abs(m["b"][1] - n["b"][1]) < 75 and _SZ.search(_lab(m)):
                    size = _mb(_lab(m))
                    break
        if any(abs(o["b"][1] - n["b"][1]) < 6 and abs(o["b"][0] - n["b"][0]) < 6 for o in opts):
            continue
        opts.append({"label": lab[:60], "q": q, "mb": size, "b": n["b"], "clickable": bool(n.get("c"))})
    opts.sort(key=lambda o: (o["b"][1], o["b"][0]))
    # keep the buttons (clickable) when there are both buttons and a text list
    btn = [o for o in opts if o["clickable"]]
    return btn or opts


def _size_say(mb):
    if not mb:
        return ""
    return ("%.1f gigabytes" % (mb / 1024)) if mb >= 1024 else ("%d megabytes" % round(mb))


def ask_text(opts):
    bits = []
    for o in opts[:8]:
        s = "%sp" % o["q"] if o["q"] < 2160 else "4K"
        z = _size_say(o["mb"])
        bits.append(s + (", " + z if z else ""))
    return "I found %d options: %s. Which size do you want? I'll take 1080p if you don't answer in a minute." % (len(opts), "; ".join(bits))


def need_choice(opts_json, seconds=60):
    try:
        _S["opts"] = json.loads(opts_json)
    except Exception:
        _S["opts"] = []
    _S["choice_until"] = time.time() + seconds
    return ask_text(_S["opts"])


def choice_waiting():
    return time.time() < _S["choice_until"] and bool(_S["opts"])


def clear_choice():
    _S["choice_until"] = 0.0


def default_index(opts_json):
    try:
        opts = json.loads(opts_json)
    except Exception:
        return 0
    for i, o in enumerate(opts):
        if o.get("q") == 1080:
            return i
    under = [(o.get("q", 0), i) for i, o in enumerate(opts) if 0 < o.get("q", 0) < 1080]
    return max(under)[1] if under else 0


def parse_choice(text):
    """'1080' / 'the 720 one' / 'smallest' / '1.5 gb' / 'second' -> index into the options, or -1."""
    opts = _S["opts"]
    low = (text or "").lower()
    if not opts:
        return -1
    if re.search(r"\b(?:cancel|never ?mind|stop|forget it|don'?t)\b", low):
        return -2
    m = re.search(r"\b(2160|1440|1080|720|480|360)\b", low) or (re.search(r"\b(4k)\b", low))
    if m:
        want = 2160 if m.group(1) == "4k" else int(m.group(1))
        for i, o in enumerate(opts):
            if o["q"] == want:
                return i
    if re.search(r"\b(?:full ?hd|fhd)\b", low):
        for i, o in enumerate(opts):
            if o["q"] == 1080:
                return i
    sized = [(o["mb"], i) for i, o in enumerate(opts) if o["mb"]]
    if re.search(r"\b(?:smallest|lowest|least|small|low)\b", low):
        return min(sized)[1] if sized else len(opts) - 1
    if re.search(r"\b(?:biggest|largest|highest|best|big|large)\b", low):
        return max(sized)[1] if sized else 0
    ms = _SZ.search(low)
    if ms and sized:
        want = _mb(ms.group(0))
        return min(sized, key=lambda s: abs(s[0] - want))[1]
    for word, idx in (("first", 0), ("one", 0), ("second", 1), ("two", 1), ("third", 2), ("three", 2), ("last", len(opts) - 1)):
        if re.search(r"\b%s\b" % word, low) and idx < len(opts):
            return idx
    return -1
