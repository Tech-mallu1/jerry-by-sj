"""KPSC Thulasi: log in, read the notifications, check eligibility. This file only understands what is on the screen
(page kind, login boxes, categories, posts, a result) and keeps the answers; PscRunner.kt does the tapping."""
import json
import re
import time

_P = {"path": ""}
_D = {"last": {}, "told": []}
_S = {"wait_code": 0.0}

NO_RE = re.compile(r"^\s*(\d{1,4}\s*/\s*20\d\d)\s*$")


def init(path):
    _P["path"] = path
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        _D["last"] = d.get("last", {})
        _D["told"] = d.get("told", [])
    except Exception:
        _D["last"], _D["told"] = {}, []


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
    _D["last"], _D["told"] = {}, []
    _S["wait_code"] = 0.0


def _lab(n):
    return ((n.get("t") or "") or (n.get("d") or "")).strip()


def _has(nodes, rx):
    return any(re.search(rx, _lab(n), re.I) for n in nodes)


# ------------------------------------------------------------------ voice commands
_RUN = re.compile(r"\b(?:psc|p s c|kpsc|k p s c|thulasi|thulasee|tulasi)\b", re.I)
_APPLY = re.compile(r"\bapply\b.*?(\d{1,4})\s*(?:/|slash|of)?\s*(?:20\d\d)?", re.I)


def parse(raw):
    """-> {'mode': 'check'|'login'|'apply'|'last'|'forget', 'arg': ...} or None."""
    low = re.sub(r"[.,!?]", " ", (raw or "").lower())
    low = re.sub(r"\s+", " ", re.sub(r"^(?:(?:hey|ok|okay|eda|edi) )?jerry\b", "", low.strip())).strip()
    if not _RUN.search(low):
        return None
    if re.search(r"\b(?:forget|delete|remove|clear)\b.*\b(?:login|password|account|details)\b", low):
        return {"mode": "forget", "arg": ""}
    m = _APPLY.search(low)
    if m and "apply" in low:
        return {"mode": "apply", "arg": m.group(1)}
    if re.search(r"\b(?:last|previous|saved|old)\b.*\b(?:result|results|summary|check)\b|\bwhat did you find\b|\bany new\b", low):
        return {"mode": "last", "arg": ""}
    if re.search(r"\blog ?in\b|\bsign in\b", low) and not re.search(r"notif|check|post|vacanc|eligib", low):
        return {"mode": "login", "arg": ""}
    if re.search(r"notif|check|post|vacanc|eligib|job|open|see|look|new|update|status|^(?:psc|kpsc|thulasi)$", low):
        return {"mode": "check", "arg": ""}
    return None


# ------------------------------------------------------------------ spoken captcha
_LET = {"ay": "a", "bee": "b", "be": "b", "see": "c", "sea": "c", "dee": "d", "ee": "e", "eff": "f", "gee": "g",
        "aitch": "h", "eye": "i", "jay": "j", "kay": "k", "el": "l", "em": "m", "en": "n", "oh": "o", "pee": "p",
        "queue": "q", "cue": "q", "are": "r", "ess": "s", "tee": "t", "tea": "t", "you": "u", "vee": "v",
        "ex": "x", "why": "y", "zed": "z", "zee": "z"}
_DIG = {"zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7",
        "eight": "8", "nine": "9", "to": "2", "too": "2", "for": "4", "ate": "8", "won": "1"}
_UP = {"capital", "upper", "uppercase", "big", "caps", "cap"}
_LOW = {"small", "lower", "lowercase", "little"}
_SKIP = {"the", "code", "is", "it", "its", "and", "then", "access", "letter", "number", "digit", "an"}


def parse_code(text):
    """'capital Y three capital M three nine five' -> 'Y3M395'. Letters are upper-case unless you say 'small'."""
    toks = re.findall(r"[a-z0-9']+", (text or "").lower())
    out = []
    mode = None
    for t in toks:
        if t in _UP:
            mode = "u"
            continue
        if t in _LOW:
            mode = "l"
            continue
        if t in _SKIP:
            continue
        piece = None
        if t in _DIG:
            piece = _DIG[t]
        elif t in _LET:
            piece = _LET[t]
        elif t.isdigit():
            piece = t
        elif t.isalpha() and len(t) <= 8 and t not in _SKIP:
            piece = t if len(t) == 1 or not (t in ("capital",)) else None
        if piece is None:
            continue
        for ch in piece:
            if ch.isalpha():
                out.append(ch.lower() if mode == "l" else ch.upper())
            else:
                out.append(ch)
        mode = None
    code = "".join(out)
    return code if 4 <= len(code) <= 8 else ""


def need_code(on=True):
    _S["wait_code"] = time.time() + 150 if on else 0.0
    return "ok"


def waiting_code():
    return time.time() < _S["wait_code"]


# ------------------------------------------------------------------ what is on screen
def _edits(nodes):
    ed = [n for n in nodes if n.get("b") and (n.get("e") or "edittext" in (n.get("cl") or "").lower())]
    ed.sort(key=lambda n: (n["b"][1], n["b"][0]))
    return ed


def parse_login(nodes):
    if not (_has(nodes, r"registered user login") or _has(nodes, r"access code")):
        return None
    ed = _edits(nodes)
    if len(ed) < 3:
        return {"ok": False}
    user, pw, code = ed[0], ed[1], ed[2]
    lab = next((n for n in nodes if re.match(r"^access code", _lab(n), re.I) and n.get("b")), None)
    img = None
    for n in nodes:
        if not n.get("b") or "image" not in (n.get("cl") or "").lower():
            continue
        l, t, r, b = n["b"]
        if 150 <= r - l <= 800 and 30 <= b - t <= 260 and t >= (lab["b"][3] - 20 if lab else 0) and b <= code["b"][1] + 20:
            img = n["b"]
            break
    if img is None:
        top = (lab["b"][3] + 6) if lab else code["b"][1] - 120
        img = [code["b"][0], top, code["b"][2] + 30, code["b"][1] - 6]
    sp = next((n["b"] for n in nodes if n.get("b") and re.search(r"speaker|audio|listen|sound", _lab(n) + (n.get("r") or ""), re.I)), None)
    rf = next((n["b"] for n in nodes if n.get("b") and re.search(r"refresh|reload|new code|change", _lab(n) + (n.get("r") or ""), re.I)), None)
    ih = max(10, img[3] - img[1])
    speaker = [(sp[0] + sp[2]) // 2, (sp[1] + sp[3]) // 2] if sp else [img[2] + int(0.4 * ih), img[1] + int(0.25 * ih)]
    refresh = [(rf[0] + rf[2]) // 2, (rf[1] + rf[3]) // 2] if rf else [img[2] + int(0.4 * ih), img[3] - int(0.11 * ih)]
    err = next((_lab(n) for n in nodes if re.search(r"\b(invalid|incorrect|wrong|mismatch|does not match|not match|failed|locked|blocked)\b", _lab(n), re.I)
                and len(_lab(n)) < 160), "")
    return {"ok": True, "err": err, "user": user["b"], "pass": pw["b"], "code": code["b"], "img": img, "speaker": speaker, "refresh": refresh}


def parse_categories(nodes):
    cats = []
    for n in nodes:
        lab = _lab(n)
        if n.get("b") and re.match(r"^(statewide|district[- ]?wise)\s*-", lab, re.I):
            row = next((x for x in nodes if x.get("b") and abs(x["b"][1] - n["b"][1]) < 25 and re.match(r"^\d+\s+posts?$", _lab(x), re.I)), None)
            cats.append({"label": lab, "n": int(re.match(r"\d+", _lab(row)).group()) if row else -1, "b": n["b"]})
    cats.sort(key=lambda c: c["b"][1])
    return cats


def _posts_raw(nodes):
    nums = [n for n in nodes if n.get("b") and NO_RE.match(_lab(n))]
    nums.sort(key=lambda n: n["b"][1])
    return nums


def parse_posts(nodes):
    nums = _posts_raw(nodes)
    btns = [n for n in nodes if n.get("b") and re.search(r"check\s*eligib", _lab(n), re.I)]
    hdr = next((n for n in nodes if n.get("b") and re.search(r"notifications$", _lab(n), re.I) and re.match(r"^(statewide|district)", _lab(n), re.I)), None)
    right = hdr["b"][2] if hdr else max([n["b"][2] for n in nodes if n.get("b")] + [0]) - 20
    out = []
    for i, num in enumerate(nums):
        top = num["b"][1]
        nxt = nums[i + 1]["b"][1] if i + 1 < len(nums) else top + 400
        title = dept = last = ""
        for n in nodes:
            if not n.get("b") or n is num:
                continue
            ty = n["b"][1]
            if top - 15 <= ty < nxt - 5:
                lab = _lab(n)
                m = re.match(r"^last date\s*:?\s*(.+)$", lab, re.I)
                if m:
                    last = m.group(1).strip()
                elif not title and n["b"][0] > num["b"][2] - 5 and lab and not re.search(r"check|document|^\d", lab, re.I):
                    title = lab
                elif title and not dept and lab != title and n["b"][0] > num["b"][2] - 5 and not re.search(r"check|document|last date", lab, re.I):
                    dept = lab
        btn = None
        for b in btns:
            if top - 40 <= b["b"][1] <= nxt - 5:
                btn = b["b"]
                break
        est = False
        if btn is None:
            btn = [right - 115, top - 12, right - 5, top + 30]
            est = True
        out.append({"no": re.sub(r"\s+", "", _lab(num)), "title": title, "dept": dept, "last": last, "b": btn, "est": est})
    return out


def parse_result(nodes):
    """After tapping Check Eligibility: {'no','title','status','apply_b','why_b'}; status eligible / ineligible / unknown."""
    nums = _posts_raw(nodes)
    if not nums:
        return None
    first = parse_posts(nodes)[0]
    status = "unknown"
    apply_b = why_b = None
    for n in nodes:
        lab = _lab(n)
        if re.search(r"why i am ineligible", lab, re.I) and n.get("b"):
            why_b = n["b"]
        elif re.search(r"\bineligible\b", lab, re.I) and "why" not in lab.lower():
            status = "ineligible"
        elif re.match(r"^\s*eligible\s*[x✓✔]?\s*$", lab, re.I) and status != "ineligible":
            status = "eligible"
        elif re.match(r"^\s*(apply(?: now| online)?|click here to apply)\s*$", lab, re.I) and n.get("b"):
            apply_b = n["b"]
    if status == "unknown" and apply_b:
        status = "eligible"
    return {"no": first["no"], "title": first["title"], "dept": first["dept"], "last": first["last"],
            "status": status, "apply_b": apply_b, "why_b": why_b}


def page_kind(nodes):
    if _has(nodes, r"registered user login") or _has(nodes, r"^access code"):
        return "login"
    if _has(nodes, r"summary of active notifications"):
        return "summary"
    nums = _posts_raw(nodes)
    if nums and _has(nodes, r"^(statewide|district[- ]?wise)\s*-.*notifications$"):
        has_check = _has(nodes, r"check\s*eligib")
        if len(nums) == 1 and not has_check:
            return "result"
        if len(nums) == 1 and (_has(nodes, r"\bineligible\b") or _has(nodes, r"^\s*eligible\b")):
            return "result"
        return "list"
    if _has(nodes, r"^welcome\s*-") or _has(nodes, r"aadhaar"):
        return "home"
    if _has(nodes, r"logout") and _has(nodes, r"my profile"):
        return "home"
    return "unknown"


def scan(nodes_json):
    try:
        nodes = json.loads(nodes_json)
    except Exception:
        nodes = []
    kind = page_kind(nodes)
    out = {"kind": kind}
    if kind == "login":
        out["login"] = parse_login(nodes)
    elif kind == "summary":
        out["cats"] = parse_categories(nodes)
    elif kind == "list":
        out["posts"] = parse_posts(nodes)
    elif kind == "result":
        out["result"] = parse_result(nodes)
    return json.dumps(out)


# ------------------------------------------------------------------ answers
def finish(results_json, lang="en"):
    """Keep the run, and say it: how many checked, which ones you can apply for (and which are new since last time)."""
    try:
        res = json.loads(results_json)
    except Exception:
        res = []
    elig = [r for r in res if r.get("status") == "eligible"]
    inel = [r for r in res if r.get("status") == "ineligible"]
    unk = [r for r in res if r.get("status") not in ("eligible", "ineligible")]
    told = set(_D["told"])
    new = [r for r in elig if r.get("no") not in told]
    _D["last"] = {"at": int(time.time()), "results": res}
    _D["told"] = sorted(told | {r.get("no") for r in elig})
    _save()
    return _compose(len(res), elig, new, len(inel), len(unk))


def _short(r):
    t = (r.get("title") or "post").title()
    d = r.get("dept") or ""
    return "%s %s%s%s" % (r.get("no", ""), t, (", " + d) if d else "", (", last date " + r["last"]) if r.get("last") else "")


def _compose(total, elig, new, inel, unk):
    if total == 0:
        return "I couldn't read any notifications."
    s = "Checked %d posts. " % total
    if not elig:
        s += "You are not eligible for any right now."
    else:
        s += "You are eligible for %d" % len(elig)
        if new and len(new) != len(elig):
            s += ", %d of them new" % len(new)
        s += ". "
        show = new or elig
        s += "; ".join(_short(r) for r in show[:5])
        if len(show) > 5:
            s += "; and %d more" % (len(show) - 5)
        s += ". Say apply psc and the number to open one."
    if unk:
        s += " %d I could not read." % unk
    return s


def last_summary():
    L = _D.get("last") or {}
    res = L.get("results") or []
    if not res:
        return "I haven't checked the Thulasi notifications yet. Say check PSC notifications."
    elig = [r for r in res if r.get("status") == "eligible"]
    inel = [r for r in res if r.get("status") == "ineligible"]
    unk = len(res) - len(elig) - len(inel)
    ago = int((time.time() - L.get("at", time.time())) / 3600)
    return ("Last check, %s: " % ("just now" if ago < 1 else "%d hours ago" % ago)) + _compose(len(res), elig, [], len(inel), unk)


def find_result(no):
    for r in (_D.get("last") or {}).get("results", []):
        if r.get("no", "").split("/")[0] == str(no).strip():
            return r
    return None
