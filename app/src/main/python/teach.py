"""Teach mode: Jerry watches what you tap, you name it, and he remembers it.

Three jobs:
  1. "let's learn": record your taps and scrolls as steps, name buttons ("that's the shutter button"),
     save the steps as a workflow ("save this as take photo"), replay it later.
  2. "click the 3 dots" when Jerry can't find it: he asks you to tap it once and learns how it looks.
  3. Matching a learned button on a later screen, even in another app, from several samples.

Matching is by what Android tells us about a button (its id, description, text, class, size and place),
not by looking at pixels. Typed text and keyboard taps are never recorded.

Kotlin sends tap events as JSON samples: {pkg, r (view id), t (text), d (description), cl (class), b [l,t,r,b], sw, sh}.
"""
import json
import math
import re
import time

_P = {"path": ""}
_D = {"items": {}, "flows": {}, "aliases": {}, "cards": {}, "charts": {}, "opts": {"override": True}}
_S = {"remark": "", "mark": None, "mark_until": 0.0, "on": False, "steps": [], "buffer": [], "awaiting": "", "until": 0.0, "last_t": 0.0}

SEEDS = {
    "3 dot": ["more options", "more", "overflow", "more actions", "more menu", "overflow menu", "options", "more apps"],
    "menu": ["menu", "main menu", "navigation menu", "open navigation drawer", "navigate up"],
    "search": ["search", "search icon"],
    "back": ["back", "navigate up"],
}
SEED_IDS = {"3 dot": ["overflow", "more", "menu_more"]}
NUM = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8",
       "nine": "9", "ten": "10", "triple": "3", "vertical": "", "horizontal": ""}
KEYBOARDS = ("inputmethod", "keyboard", "swiftkey", "gboard", "latin", "sogou", "securityinput")
OWN_PKG = "com.techmallu.jerry"
TTL = 45.0


# ------------------------------------------------------------------ storage
def init(path):
    _P["path"] = path
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        _D["items"] = data.get("items", {})
        _D["flows"] = data.get("flows", {})
        _D["aliases"] = data.get("aliases", {})
        _D["cards"] = data.get("cards", {})
        _D["charts"] = data.get("charts", {})
        _D["opts"] = dict({"override": True}, **data.get("opts", {}))
    except Exception:
        _D["items"], _D["flows"], _D["aliases"], _D["cards"], _D["charts"], _D["opts"] = {}, {}, {}, {}, {}, {"override": True}


def _save():
    if not _P["path"]:
        return
    try:
        with open(_P["path"], "w", encoding="utf-8") as f:
            json.dump(_D, f, ensure_ascii=False)
    except Exception:
        pass


def reset():
    _D["items"], _D["flows"], _D["aliases"], _D["cards"], _D["charts"], _D["opts"] = {}, {}, {}, {}, {}, {"override": True}
    _S.update({"mark": None, "mark_until": 0.0, "on": False, "steps": [], "buffer": [], "awaiting": "", "until": 0.0, "last_t": 0.0})


def wants():
    """Should Kotlin send tap events right now?"""
    return bool(_S["on"] or (_S["awaiting"] and time.time() < _S["until"]))


def wants_json():
    return "1" if wants() else "0"


# ------------------------------------------------------------------ names
def norm_label(s):
    s = re.sub(r"[^a-z0-9 +]", " ", (s or "").lower())
    s = re.sub(r"^(?:the|a|an|my|that|this)\s+", "", s.strip())
    s = re.sub(r"\s+(?:button|icon|option|key|symbol|sign)$", "", s.strip())
    words = []
    for w in s.split():
        w = NUM.get(w, w)
        if not w:
            continue
        if len(w) > 3 and w.endswith("s"):
            w = w[:-1]
        words.append(w)
    return " ".join(words).strip()


def _is_keyboard(pkg):
    low = (pkg or "").lower()
    return any(k in low for k in KEYBOARDS)


# ------------------------------------------------------------------ samples and matching
def _clean(ev):
    b = ev.get("b") or []
    if len(b) != 4:
        return None
    s = {"pkg": ev.get("pkg", ""), "r": (ev.get("r") or "")[:60], "t": (ev.get("t") or "")[:40],
         "d": (ev.get("d") or "")[:80], "cl": (ev.get("cl") or "")[:30], "b": [int(x) for x in b],
         "sw": int(ev.get("sw") or 1080), "sh": int(ev.get("sh") or 2400)}
    if ev.get("x") is not None and ev.get("y") is not None:
        s["x"], s["y"] = int(ev["x"]), int(ev["y"])        # the exact point that was touched
    if len(ev.get("t") or "") > 30:      # long text is content (an email subject), not the button's name
        s["t"] = ""
    return s


def _center(b, sw, sh):
    return ((b[0] + b[2]) / 2.0 / max(sw, 1), (b[1] + b[3]) / 2.0 / max(sh, 1))


def _size_sim(a, b):
    w1, h1 = max(a[2] - a[0], 1), max(a[3] - a[1], 1)
    w2, h2 = max(b[2] - b[0], 1), max(b[3] - b[1], 1)
    return (min(w1, w2) / float(max(w1, w2))) * (min(h1, h2) / float(max(h1, h2)))


def _score(sample, node, pkg, sw, sh):
    """(score, has_identity_match). Identity = same id, description or text."""
    s, ident = 0.0, False
    if sample.get("r") and node.get("r") == sample["r"]:
        s += 4
        ident = True
    sd, nd = (sample.get("d") or "").lower(), (node.get("d") or "").lower()
    if sd and nd:
        if sd == nd:
            s += 4
            ident = True
        elif sd in nd or nd in sd:
            s += 2
            ident = True
    st, nt = (sample.get("t") or "").lower(), (node.get("t") or "").lower()
    if st and nt and st == nt:
        s += 3
        ident = True
    if sample.get("cl") and node.get("cl") == sample["cl"]:
        s += 1
    nb = node.get("b")
    if nb and len(nb) == 4:
        cx, cy = _center(sample["b"], sample.get("sw", sw), sample.get("sh", sh))
        nx, ny = _center(nb, sw, sh)
        dist = math.hypot(cx - nx, cy - ny)
        s += 3 if dist < 0.04 else 2 if dist < 0.1 else 1 if dist < 0.2 else 0
        if _size_sim(sample["b"], nb) > 0.7:
            s += 1
    if sample.get("pkg") == pkg:
        s += 1
    return s, ident


def _screen_size(nodes):
    sw = max([n["b"][2] for n in nodes if n.get("b")] or [1080])
    sh = max([n["b"][3] for n in nodes if n.get("b")] or [2400])
    return sw, sh


def match_sample(sample, nodes, pkg):
    """Best node for one recorded sample, or None. Returns {'b': [...], 'score': x}."""
    if not sample:
        return None
    if sample.get("mark") and sample.get("x") is not None:
        # a marked spot is a point: no screen reading needed (and the app may be unknown, e.g. Jerry itself is in front)
        x, y = sample["x"], sample["y"]
        same = not pkg or not sample.get("pkg") or sample["pkg"] == pkg
        # a spot marked in another app still works when nothing better exists (lower score)
        return {"b": [x - 60, y - 60, x + 60, y + 60], "score": 9 if same else 5}
    if not nodes:
        return None
    sw, sh = _screen_size(nodes)
    best, best_s = None, 0.0
    has_identity = bool(sample.get("r") or sample.get("d") or sample.get("t"))
    for n in nodes:
        if not n.get("b"):
            continue
        if not has_identity:
            break
        sc, ident = _score(sample, n, pkg, sw, sh)
        if not ident:
            continue
        if sc > best_s:
            best, best_s = n, sc
    if best is not None and best_s >= 5:
        return {"b": best["b"], "score": best_s}
    if not has_identity and sample.get("pkg") == pkg:
        # a button with no id/text/description at all: trust its place on the screen
        cx, cy = _center(sample["b"], sample.get("sw", sw), sample.get("sh", sh))
        w, h = sample["b"][2] - sample["b"][0], sample["b"][3] - sample["b"][1]
        px, py = int(cx * sample.get("sw", sw)), int(cy * sample.get("sh", sh))
        if sample.get("x") is not None:
            px, py = sample["x"], sample["y"]
        return {"b": [px - w // 2, py - h // 2, px + w // 2, py + h // 2], "score": 1}
    return None


def find(label, nodes, pkg, seeds=False):
    """Where is the thing called [label]? {'b': [l,t,r,b]} from what was taught (or built-in hints), else None."""
    key = norm_label(label)
    best, best_s = None, 0.0
    for smp in _D["items"].get(key, []):
        m = match_sample(smp, nodes, pkg)
        if m and m["score"] > best_s:
            best, best_s = m, m["score"]
    if best:
        return {"b": best["b"]}
    if seeds and key in SEEDS:
        sw, sh = _screen_size(nodes)
        cands = []
        for n in nodes:
            if not n.get("b"):
                continue
            d = (n.get("d") or n.get("t") or "").lower().strip()
            r = (n.get("r") or "").lower()
            if d in SEEDS[key] or any(x in r for x in SEED_IDS.get(key, [])):
                cx, cy = _center(n["b"], sw, sh)
                cands.append((cy - cx * 0.1, n))          # prefer the top-right one
        if cands:
            cands.sort(key=lambda c: c[0])
            return {"b": cands[0][1]["b"]}
    return None


def known(label):
    return bool(_D["items"].get(norm_label(label)))


def add_sample(label, sample):
    key = norm_label(label)
    if not key or not sample:
        return
    lst = _D["items"].setdefault(key, [])
    for x in lst:                                    # same thing seen again: keep one copy
        if x.get("pkg") == sample["pkg"] and x.get("r") == sample["r"] and x.get("d") == sample["d"] \
                and x.get("t") == sample["t"] and x.get("cl") == sample["cl"] and _size_sim(x["b"], sample["b"]) > 0.9:
            x["b"], x["sw"], x["sh"] = sample["b"], sample["sw"], sample["sh"]
            _save()
            return
    lst.append(sample)
    del lst[:-12]
    _save()


def ask(label):
    """Jerry can't find it: remember that the next tap is the answer."""
    _S["awaiting"] = norm_label(label)
    _S["until"] = time.time() + TTL
    if known(label):
        return "I can't see the %s on this screen. If it's here, tap it and I'll learn this look too." % label
    return "I don't know where the %s is. Tap it once and I'll remember it." % label


# ------------------------------------------------------------------ events from the phone
def event(ev_json):
    """A tap seen on screen. Returns JSON {'say': ...} or {}."""
    try:
        ev = json.loads(ev_json)
    except Exception:
        return "{}"
    pkg = ev.get("pkg", "")
    if pkg == OWN_PKG or _is_keyboard(pkg):
        return "{}"
    smp = _clean(ev)
    if not smp:
        return "{}"
    now = time.time()
    if _S["awaiting"] and now < _S["until"]:
        label = _S["awaiting"]
        _S["awaiting"] = ""
        add_sample(label, smp)
        return json.dumps({"say": "Got it. That's the %s. I'll know it next time." % label})
    if _S["awaiting"] and now >= _S["until"]:
        _S["awaiting"] = ""
    if _S["on"]:
        last = _S["steps"][-1] if _S["steps"] else None
        if last and last["k"] == "click" and last["s"]["b"] == smp["b"] and now - _S["last_t"] < 0.5:
            return "{}"
        _S["steps"].append({"k": "click", "s": smp, "l": ""})
        _S["last_t"] = now
    return "{}"


def scroll_event(pkg, direction):
    if not _S["on"] or pkg == OWN_PKG or _is_keyboard(pkg) or direction not in ("up", "down", "left", "right"):
        return "{}"
    now = time.time()
    last = _S["steps"][-1] if _S["steps"] else None
    if last and last["k"] == "scroll" and last["dir"] == direction and now - _S["last_t"] < 1.5:
        _S["last_t"] = now
        return "{}"
    _S["steps"].append({"k": "scroll", "dir": direction})
    _S["last_t"] = now
    return "{}"


# ------------------------------------------------------------------ flows
def flow_json(name):
    f = _D["flows"].get(norm_label(name))
    return json.dumps(f) if f else ""


def _flow_from(steps, name):
    pkg = ""
    for s in steps:
        if s["k"] == "click":
            pkg = s["s"]["pkg"]
            break
    return {"name": name, "pkg": pkg, "steps": steps}


def save_flow(name):
    steps = _S["steps"] or _S["buffer"]
    key = norm_label(name)
    if not steps or not key:
        return False
    _D["flows"][key] = _flow_from(steps, key)
    _save()
    return True


def list_text():
    flows, items = sorted(_D["flows"].keys()), sorted(_D["items"].keys())
    if not flows and not items:
        return "I haven't learned anything yet. Say 'let's learn' to teach me."
    parts = []
    if items:
        parts.append("I know %d thing%s: %s." % (len(items), "" if len(items) == 1 else "s", ", ".join(items[:12])))
    if flows:
        parts.append("Workflows: %s." % ", ".join(flows[:12]))
    return " ".join(parts)


def forget(name):
    key = norm_label(name)
    hit = False
    if key in _D["items"]:
        del _D["items"][key]
        hit = True
    if key in _D["flows"]:
        del _D["flows"][key]
        hit = True
    if hit:
        _save()
    return hit


# ------------------------------------------------------------------ voice commands
_START = re.compile(r"\b(let'?s learn|lets learn|start learning|start teaching|teach mode|training mode|"
                    r"watch me do|let me teach you|learn a workflow|learn this workflow)\b")
_STOP = re.compile(r"\b(?:done|finished|stop|end|exit|complete)\s+(?:learning|teaching)\b|"
                   r"\bthat'?s all\b|\bi'?m (?:done|finished)\b|\blearning (?:done|over)\b")
_LABEL = re.compile(r"^(?:that'?s|that is|that was|this is|this was|it'?s|it is|that button is|that one is|"
                    r"call (?:it|this|that)|name (?:it|this|that)|that is called)\s+(?:the |a |an )?(.+)$")
_SAVE = re.compile(r"^save\s+(?:this|that|it|the workflow|workflow)?\s*(?:as|called|named)\s+(.+)$")
_RUN = [re.compile(r"\b(?:run|play|do|replay|repeat|start|perform)\s+(?:the\s+|my\s+)?(?:workflow|routine|macro)\s+(.+)$"),
        re.compile(r"\b(?:run|replay|repeat|perform)\s+(?:the\s+|my\s+)?(.+?)\s+(?:workflow|routine|macro)\b")]
_LIST = re.compile(r"\b(?:list|show|what are) (?:my |the )?(?:workflows|taught|learned buttons)\b|\bmy workflows\b|"
                   r"\bwhat (?:did|have) i (?:taught|teach) you\b|\bwhat workflows\b")
_FORGET = re.compile(r"\bforget\s+(?:the\s+)?(?:workflow\s+|what you learned (?:about|of)\s+)?(.+)$")


# ------------------------------------------------------------------ mark mode: label a spot on the screen by its coordinates
_MARKMODE = re.compile(r"\b(?:mark\s*mo(?:de|d|od|ud)|marks? mode|pin mode|coordinates? mode|coordinate click mode|mark (?:a |the |this )?(?:spot|point|place|position)|"
                       r"set a mark|add a mark|pin (?:a |this )?(?:spot|point))\b")
_SHOWMARKS = re.compile(r"\b(?:show|display|list)\s+(?:me\s+)?(?:my\s+|the\s+)?(?:marks|marked spots|pins|marked places)\b")
_ALIAS = re.compile(r"^(?:when i say|if i say|whenever i say)\s+(.+?)\s*,?\s+(?:you\s+)?(?:click|tap|press)\s+(?:on\s+)?(?:the\s+)?(.+)$")


def marks():
    out = []
    for label, lst in _D["items"].items():
        for smp in lst:
            if smp.get("mark"):
                out.append({"label": label, "pkg": smp["pkg"], "x": smp["x"], "y": smp["y"], "sw": smp.get("sw", 0), "sh": smp.get("sh", 0)})
    return out


def mark_tap(pkg, x, y, sw, sh):
    """The overlay caught a tap at (x, y). Remember it until it gets a name."""
    _S["mark"] = {"pkg": pkg, "x": int(x), "y": int(y), "sw": int(sw), "sh": int(sh)}
    _S["mark_until"] = time.time() + 90
    again = _S.get("remark")
    if again:                                         # re-marking something that already has a name: no need to ask
        _S["remark"] = ""
        old = [x for x in _D["items"].get(again, []) if x.get("mark")]
        if old and not (pkg and pkg != old[0]["pkg"]) :
            _S["mark"]["pkg"] = old[0]["pkg"]
        key = _save_mark(again)
        return "Updated the %s." % key if key else "I couldn't update that."
    return "Got the spot. Name?"


def _save_mark(label):
    m = _S["mark"]
    key = norm_label(label)
    _S["mark"] = None
    if not key:
        return None
    smp = {"pkg": m["pkg"], "r": "", "t": "", "d": "", "cl": "", "b": [m["x"] - 60, m["y"] - 60, m["x"] + 60, m["y"] + 60],
           "sw": m["sw"], "sh": m["sh"], "x": m["x"], "y": m["y"], "mark": True}
    lst = [x for x in _D["items"].get(key, []) if not (x.get("mark") and x.get("pkg") == m["pkg"])]   # re-marking replaces it
    lst.append(smp)
    _D["items"][key] = lst[-12:]
    _save()
    return key


def marks_json(label=""):
    key = norm_label(label)
    return json.dumps([m for m in marks() if not key or m["label"] == key])


def mark_pending():
    return bool(_S["mark"] and time.time() < _S["mark_until"])


def override_on():
    return bool(_D["opts"].get("override", True))


def set_override(on):
    _D["opts"]["override"] = bool(on)
    _save()


def override_json(val=""):
    if val in ("1", "0"):
        set_override(val == "1")
    return "1" if override_on() else "0"


_VERB = re.compile(r"^(?:please\s+)?(?:(?:click|tap|press|touch|hit)\s+(?:on\s+)?)?(?:the\s+)?(.+)$")


def override_target(raw):
    """With 'mark commands first' on: an utterance that is (or clicks) a taught name wins over every other command."""
    if not override_on() or not _D["items"]:
        return ""
    low = re.sub(r"[.!?,]+", " ", re.sub(r"(?i)^((?:hey|ok|okay|eda|edi) )?jerry\b[ ,]*", "", (raw or "").strip()).lower())
    low = re.sub(r"\s+", " ", low).strip()
    m = _VERB.match(low)
    if not m:
        return ""
    key = norm_label(m.group(1))
    return key if key in _D["items"] else ""


def resolve_alias(raw):
    """A phrase taught with 'when I say X click Y' -> the label to click, or ''."""
    low = re.sub(r"[.!?,]+", " ", re.sub(r"(?i)^((?:hey|ok|okay|eda|edi) )?jerry\b[ ,]*", "", (raw or "").strip()).lower())
    return _D["aliases"].get(re.sub(r"\s+", " ", low).strip(), "")


def parse(raw, t):
    """Voice commands for teach mode -> {'say': ..., 'action': {...}?} or None."""
    s = re.sub(r"(?i)^((?:hey|ok|okay|eda|edi) )?(jerry)\b[ ,]*", "", (raw or "").strip()).strip()
    low = re.sub(r"[.!?]+$", "", s.lower()).strip()
    if not low:
        return None

    # --- a spot was just tapped in mark mode: the next words are its name
    if _S["mark"] and time.time() < _S["mark_until"]:
        if re.match(r"^(?:cancel|never mind|forget it|stop)\b", low):
            _S["mark"] = None
            return {"say": "Okay, cancelled.", "action": {"kind": "mark", "op": "stop"}}
        low = re.sub(r"^(?:(?:what should i call (?:it|this spot|this)|should i call (?:it|this)|got the spot|name)\b\??\s*)+", "", low).strip()
        if not low:
            return {"say": "I'm listening."}
        m = _LABEL.match(low)
        label = m.group(1) if m else (low if len(low.split()) <= 4 else "")
        if label:
            key = _save_mark(label)
            if key:
                return {"say": "Saved. Say click %s and I'll tap that exact spot." % key}
    elif _S["mark"]:
        _S["mark"] = None

    mo = re.search(r"\bmark(?:ed)?(?:\s+(?:spot|spots))?\s+(?:commands?|priority)\s*(?:first)?\s*(?:override|overrides)?\s*(on|off)\b|"
                   r"\b(?:turn|switch)\s+(on|off)\s+mark(?:ed)?\s+(?:commands?\s+first|priority)\b", low)
    if mo:
        on = (mo.group(1) or mo.group(2)) == "on"
        set_override(on)
        return {"say": "Marked spots now come before other commands." if on else "Marked spots are now checked after other commands."}
    if _MARKMODE.search(low):
        return {"say": " ",
                "action": {"kind": "mark", "op": "start", "fail_say": "I need screen access for mark mode."}}
    if re.match(r"^(?:cancel|exit|stop|leave)\s+mark(?:ing)?(?:\s+mode)?$", low):
        _S["mark"] = None
        return {"say": " ", "action": {"kind": "mark", "op": "stop"}}
    if _SHOWMARKS.search(low):
        mk = marks()
        if not mk:
            return {"say": "You haven't marked any spots yet. Say mark mode to add one."}
        names = sorted(set(x["label"] for x in mk))
        return {"say": "Showing your marks: %s." % ", ".join(names[:8]),
                "action": {"kind": "mark", "op": "show", "marks": mk, "fail_say": "I couldn't show the marks."}}
    mr = re.match(r"^rename\s+(?:the\s+)?(.+?)\s+(?:to|as)\s+(.+)$", low)
    if mr and norm_label(mr.group(1)) in _D["items"]:
        if rename_item("item", mr.group(1), mr.group(2)) == "1":
            return {"say": "Renamed to %s." % norm_label(mr.group(2))}
    ma = _ALIAS.match(low)
    if ma:
        phrase, target = re.sub(r"[^a-z0-9 ]", " ", ma.group(1)).split(), norm_label(ma.group(2))
        phrase = " ".join(phrase)
        if phrase and target:
            _D["aliases"][phrase] = target
            _save()
            return {"say": "Okay. When you say %s, I'll tap the %s." % (phrase, target)}

    if _START.search(low) and not _S["on"]:
        _S["on"], _S["steps"], _S["last_t"] = True, [], 0.0
        return {"say": "Let's go. Use your phone as normal. After a tap, say 'that's the shutter button' to name it. "
                       "Say 'done learning' when you've finished."}

    if _S["on"]:
        if _STOP.search(low):
            _S["on"] = False
            _S["buffer"] = list(_S["steps"])
            n = len(_S["steps"])
            if not n:
                return {"say": "I didn't see any taps. Say 'let's learn' to try again."}
            names = [x["l"] for x in _S["steps"] if x["k"] == "click" and x.get("l")]
            extra = (" I named %s." % ", ".join(names)) if names else ""
            return {"say": "Learned %d step%s.%s Say 'save this as' and a name to keep it as a workflow." % (
                n, "" if n == 1 else "s", extra)}
        m = _LABEL.match(low)
        if m:
            label = norm_label(m.group(1))
            clicks = [x for x in _S["steps"] if x["k"] == "click"]
            if not label:
                return {"say": "What should I call it?"}
            if not clicks:
                return {"say": "I haven't seen a tap yet. Tap it first, then tell me what it is."}
            clicks[-1]["l"] = label
            add_sample(label, clicks[-1]["s"])
            return {"say": "Got it. That's the %s." % label}

    m = _SAVE.match(low)
    if m and (_S["steps"] or _S["buffer"]):
        name = norm_label(m.group(1))
        was_on = _S["on"]
        _S["on"] = False
        if save_flow(name):
            _S["buffer"] = list(_S["steps"] or _S["buffer"])
            return {"say": "Saved the workflow %s. Say 'run workflow %s' to replay it." % (name, name)}
        return {"say": "I couldn't save that."} if was_on else None

    if _S["on"]:
        return None

    for rx in _RUN:
        m = rx.search(low)
        if m:
            name = norm_label(m.group(1))
            f = _D["flows"].get(name)
            if not f:
                have = ", ".join(sorted(_D["flows"].keys())[:8])
                return {"say": "I don't have a workflow called %s.%s" % (name, (" I know: %s." % have) if have else "")}
            return {"say": "Running %s." % name,
                    "action": {"kind": "teach", "op": "run", "flow": f, "fail_say": "I got stuck while running %s." % name}}

    if _LIST.search(low):
        return {"say": list_text()}

    m = _FORGET.match(low)
    if m and (norm_label(m.group(1)) in _D["items"] or norm_label(m.group(1)) in _D["flows"]):
        forget(m.group(1))
        return {"say": "Okay, I've forgotten %s." % norm_label(m.group(1))}
    return None


# ------------------------------------------------------------------ alarms (what the Clock app shows)
_TIME = re.compile(r"^\s*(\d{1,2}):(\d{2})\s*([AaPp][Mm])?\s*$")


def clock_times(nodes_json):
    """Alarm times found on the Clock app's alarm list, in on-screen order, without duplicates."""
    try:
        nodes = json.loads(nodes_json)
    except Exception:
        return []
    out = []
    for n in nodes:
        m = _TIME.match(n.get("t") or "")
        if not m:
            continue
        h, mi, ap = int(m.group(1)), int(m.group(2)), (m.group(3) or "").lower()
        if h > 23 or mi > 59:
            continue
        txt = "%d:%02d %s" % (h, mi, ap.upper()) if ap else "%02d:%02d" % (h, mi)
        if txt not in out:
            out.append(txt)
    return out


def alarm_summary(mine_json, nodes_json, nxt, lang="en"):
    """One spoken answer from Jerry's own alarms, the Clock app list, and the phone's next-alarm."""
    try:
        mine = json.loads(mine_json or "[]")
    except Exception:
        mine = []
    clock = clock_times(nodes_json or "[]")
    parts = []
    if mine:
        parts.append("Jerry has %d alarm%s: %s." % (len(mine), "" if len(mine) == 1 else "s", ", ".join(mine)))
    if clock:
        parts.append("The Clock app lists %d alarm%s: %s. I can't see which are switched on." % (
            len(clock), "" if len(clock) == 1 else "s", ", ".join(clock)))
    if nxt:
        parts.append("Your next alarm rings %s." % nxt)
    if not parts:
        return "I couldn't find any alarms set."
    total = len(mine) + len(clock)
    return ("You have %d alarm%s in all. " % (total, "" if total == 1 else "s") if total > 1 else "") + " ".join(parts)


# ------------------------------------------------------------------ the "what Jerry learned" screen
def list_json():
    rows = []
    for label, lst in sorted(_D["items"].items()):
        marks = [x for x in lst if x.get("mark")]
        pkgs = sorted(set(x.get("pkg", "") for x in lst if x.get("pkg")))
        parts = []
        if marks:
            parts.append("%d marked spot%s" % (len(marks), "" if len(marks) == 1 else "s"))
        if len(lst) - len(marks):
            parts.append("%d taught button%s" % (len(lst) - len(marks), "" if len(lst) - len(marks) == 1 else "s"))
        rows.append({"kind": "item", "label": label, "detail": ", ".join(parts), "pkg": pkgs[0] if pkgs else "",
                     "remark": bool(marks)})
    for name, f in sorted(_D["flows"].items()):
        ch = (_D.get("charts") or {}).get(name)
        rows.append({"kind": "flow", "label": name, "pkg": f.get("pkg", ""), "remark": False, "chart": bool(ch),
                     "detail": ("flowchart, %d blocks" % len(ch.get("blocks", []))) if ch else "workflow, %d steps" % len(f.get("steps", []))})
    for phrase, target in sorted(_D["aliases"].items()):
        rows.append({"kind": "phrase", "label": phrase, "detail": "when you say it, taps %s" % target, "pkg": "", "remark": False})
    return json.dumps(rows)


def delete_item(kind, label):
    book = {"item": "items", "flow": "flows", "phrase": "aliases"}.get(kind)
    key = label if kind == "phrase" else norm_label(label)
    if not book or key not in _D[book]:
        return "0"
    del _D[book][key]
    if kind == "flow":
        (_D.get("charts") or {}).pop(key, None)
    if kind == "item":                                  # phrases that tapped it no longer have a target
        for ph in [p for p, tg in _D["aliases"].items() if tg == key]:
            del _D["aliases"][ph]
    _save()
    return "1"


def rename_item(kind, label, new):
    book = {"item": "items", "flow": "flows", "phrase": "aliases"}.get(kind)
    if not book:
        return "0"
    old = label if kind == "phrase" else norm_label(label)
    nk = (re.sub(r"[^a-z0-9 ]", " ", new.lower()) and " ".join(re.sub(r"[^a-z0-9 ]", " ", new.lower()).split())) if kind == "phrase" else norm_label(new)
    if not nk or old not in _D[book] or nk == old:
        return "0"
    val = _D[book].pop(old)
    if kind == "item":
        _D[book][nk] = (_D[book].get(nk, []) + val)[-12:]
        for ph, tg in list(_D["aliases"].items()):
            if tg == old:
                _D["aliases"][ph] = nk
    elif kind == "flow":
        val["name"] = nk
        _D[book][nk] = val
        ch = (_D.get("charts") or {}).pop(old, None)
        if ch:
            ch["name"] = nk
            _D["charts"][nk] = ch
    else:
        _D[book][nk] = val
    _save()
    return "1"


def start_remark(label):
    """Re-mark a named spot: the next mark-mode tap replaces it. Returns the app (package) it belongs to."""
    key = norm_label(label)
    marks_ = [x for x in _D["items"].get(key, []) if x.get("mark")]
    if not marks_:
        return ""
    _S["remark"] = key
    return marks_[0]["pkg"] or "-"


# ------------------------------------------------------------------ bridge helpers for Kotlin (strings in, strings out)
def match_json(sample_json, nodes_json, pkg, force="0"):
    """Bounds [l,t,r,b] as JSON for a recorded step on the current screen, or ''.
    With force, a step that can't be matched falls back to the exact point that was touched when it was recorded."""
    try:
        smp = json.loads(sample_json)
        m = match_sample(smp, json.loads(nodes_json), pkg)
        if m:
            return json.dumps(m["b"])
        if force == "1" and smp.get("x") is not None:
            x, y = smp["x"], smp["y"]
            return json.dumps([x - 30, y - 30, x + 30, y + 30])
        return ""
    except Exception:
        return ""
