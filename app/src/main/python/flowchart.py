"""Flowcharts: join marked spots, taught workflows and app steps into one workflow you can run by name.

A chart is a list of blocks, edited on the Flowchart screen. Saving it compiles it into an ordinary taught workflow
(teach flow), so "run workflow <name>" / "run flowchart <name>" replays it.

Blocks (dict, key "t"):
  item   {name}              a marked spot or taught button
  flow   {name}              another taught workflow, inserted in place
  open   {pkg, label}        open an app
  close  {pkg, label}        close an app (home, then end its background process)
  wait   {ms}
  type   {text}              type into the focused box
  search                     press the search / go button (or the keyboard's search key)
  back | home
  scroll {dir}
  google {query}             open a Google search for the words (in Chrome)
  click_text {text}          find that term or web address on the screen (search result or page), scrolling down if needed, and tap it

Analyze blocks (a chart that uses {keyword} becomes an analyze chart: "analyze iphone 17 in flipkart" fills {keyword}):
  pick {text}                tap the on-screen result that best matches the words (default {keyword}); notes the other matches
  read {scrolls}             read the text on screen, scrolling down that many times (description, specifications, ratings)
  gallery {n}                swipe through the product pictures n times (reads their labels)
  url {url}                  open a web address in Chrome
  zoom {text}                find that text on the screen and double-tap it (Chrome zooms towards it)
  each {text,max}            for each match of text on screen (top to bottom): tap it, then run the blocks up to end_each
  end_each                   end of the repeated part: go on to the next match
  if_text {text,do,wait}     if the screen shows text: do = back_next (tap Back, next item) | skip (next item) | stop; else carry on
  otp_screen                 read the newest (lowest on screen) one-time password message and keep its digits for Type captcha
  paste_captcha              tap the keyboard's clipboard chip with the captcha letters, or type them in
  captcha_photo              screenshot -> Google Photos -> newest photo -> 3 dots -> Google Lens -> read the letters -> back
  captcha {name}             read the letters of the marked captcha picture with Google Lens (Circle to Search); a Type block
                             holding {captcha} then types them
  report                     say what was found (price, rating, colours, storage, key specs); added at the end when missing
"""
import json
import re
import urllib.parse

import teach


def _charts():
    return teach._D.setdefault("charts", {})


def clean_term(text):
    """A web address is matched without https://, www. and the path: example.com/home/ -> example.com"""
    t = str(text or "").strip()
    if re.match(r"(?i)^(?:https?://)?(?:www\.)?[a-z0-9\-]+(?:\.[a-z0-9\-]+)+(?:[/?#].*)?$", t):
        t = re.sub(r"(?i)^https?://", "", t)
        t = re.sub(r"(?i)^www\.", "", t)
        t = re.split(r"[/?#]", t)[0]
    return t


def blocks_text(b):
    t = b.get("t")
    if t == "item":
        return "Tap " + b.get("name", "")
    if t == "flow":
        return "Run " + b.get("name", "")
    if t == "open":
        return "Open " + (b.get("label") or b.get("pkg", ""))
    if t == "close":
        return "Close " + (b.get("label") or b.get("pkg", ""))
    if t == "wait":
        return "Wait %.1f s" % (int(b.get("ms", 1000)) / 1000.0)
    if t == "type":
        return "Type “%s”" % b.get("text", "")
    if t == "scroll":
        return "Scroll " + b.get("dir", "down")
    if t == "google":
        return "Google “%s”" % b.get("query", "")
    if t == "click_text":
        return "Find and tap “%s”" % b.get("text", "")
    if t == "pick":
        return "Open the best match for “%s”" % (b.get("text") or "{keyword}")
    if t == "read":
        return "Read the screen, scrolling %d times" % int(b.get("scrolls", 0))
    if t == "gallery":
        return "Swipe through %d pictures" % int(b.get("n", 3))
    if t == "report":
        return "Say what was found"
    if t == "url":
        return "Open " + b.get("url", "")
    if t == "zoom":
        return "Zoom towards “%s”" % b.get("text", "")
    if t == "each":
        return "For each “%s”: tap it, then do the blocks below" % b.get("text", "")
    if t == "end_each":
        return "End of each (go to the next one)"
    if t == "if_text":
        return "If the screen shows “%s” → %s" % (b.get("text", ""), {"back_next": "tap Back, next one", "skip": "next one", "stop": "stop"}.get(b.get("do", "back_next"), "tap Back, next one"))
    if t == "otp_screen":
        return "Read the newest OTP on the screen (lowest message)"
    if t == "paste_captcha":
        return "Put the captcha / OTP in the box"
    if t == "captcha_photo":
        return "Read captcha (screenshot, Photos, Google Lens)"
    if t == "captcha":
        return "Read captcha " + b.get("name", "") + " with Google Lens"
    return {"search": "Press search", "back": "Press back", "home": "Press home"}.get(t, str(t))


def _item_step(name):
    lst = teach._D["items"].get(teach.norm_label(name)) or []
    if not lst:
        return None
    return {"k": "click", "l": name, "s": lst[-1]}


def compile_blocks(blocks, depth=0):
    """Blocks -> teach flow steps. Unknown items/flows are reported by name in the second value."""
    steps, missing = [], []
    for b in blocks or []:
        t = b.get("t")
        if t == "item":
            st = _item_step(b.get("name", ""))
            if st:
                steps.append(st)
            else:
                missing.append(b.get("name", ""))
        elif t == "flow":
            f = teach._D["flows"].get(teach.norm_label(b.get("name", "")))
            c = _charts().get(teach.norm_label(b.get("name", "")))
            if c and depth < 3:
                sub, miss = compile_blocks(c.get("blocks", []), depth + 1)
                steps.extend(sub); missing.extend(miss)
            elif f:
                if f.get("pkg"):
                    steps.append({"k": "open", "pkg": f["pkg"]})
                steps.extend(f.get("steps", []))
            else:
                missing.append(b.get("name", ""))
        elif t in ("open", "close"):
            steps.append({"k": t, "pkg": b.get("pkg", ""), "l": b.get("label", "")})
        elif t == "wait":
            steps.append({"k": "wait", "ms": max(200, min(int(b.get("ms", 1000)), 60000))})
        elif t == "type":
            steps.append({"k": "type", "text": str(b.get("text", ""))})
        elif t == "scroll":
            steps.append({"k": "scroll", "dir": b.get("dir", "down")})
        elif t == "google":
            q = str(b.get("query", "")).strip()
            if q:
                steps.append({"k": "url", "url": "https://www.google.com/search?q=" + urllib.parse.quote_plus(q), "l": q})
        elif t == "click_text":
            txt = clean_term(b.get("text", ""))
            if txt:
                steps.append({"k": "click_text", "text": txt, "l": txt})
        elif t == "pick":
            steps.append({"k": "pick", "text": str(b.get("text") or "{keyword}"), "l": "the best match"})
        elif t == "read":
            steps.append({"k": "read", "scrolls": max(0, min(int(b.get("scrolls", 0)), 12))})
        elif t == "gallery":
            steps.append({"k": "gallery", "n": max(1, min(int(b.get("n", 3)), 10))})
        elif t == "url":
            u = web_address(b.get("url", ""))
            if u:
                steps.append({"k": "url", "url": u, "l": u})
        elif t == "zoom":
            txt = str(b.get("text", "")).strip()
            if txt:
                steps.append({"k": "zoom", "text": txt, "l": txt})
        elif t == "each":
            txt = str(b.get("text", "")).strip()
            if txt:
                steps.append({"k": "loop", "text": txt, "max": int(b.get("max", 40) or 40), "l": txt})
        elif t == "end_each":
            steps.append({"k": "endloop"})
        elif t == "if_text":
            txt = str(b.get("text", "")).strip()
            if txt:
                do = b.get("do", "back_next")
                steps.append({"k": "if_text", "text": txt, "do": do if do in ("back_next", "skip", "stop") else "back_next",
                              "wait": int(b.get("wait", 6) or 6), "l": txt})
        elif t == "otp_screen":
            steps.append({"k": "otp_screen", "l": "otp"})
        elif t == "paste_captcha":
            steps.append({"k": "paste_captcha", "l": "captcha"})
        elif t == "captcha_photo":
            steps.append({"k": "captcha_photo", "l": "captcha"})
        elif t == "captcha":
            lst = teach._D["items"].get(teach.norm_label(b.get("name", ""))) or []
            if lst:
                steps.append({"k": "captcha", "l": b.get("name", ""), "s": lst[-1]})
            else:
                missing.append(b.get("name", ""))
        elif t == "report":
            steps.append({"k": "report"})
        elif t in ("search", "back", "home"):
            steps.append({"k": t})
    return steps, missing


_SPACED = re.compile(r"(?<![A-Za-z0-9])((?:[A-Za-z0-9] ){3,9}[A-Za-z0-9])(?![A-Za-z0-9])")
_AFTER = re.compile(r"(?i:\b(?:code|characters?|text|reads?|shows?|says?|is)\b)[\s:\"“'(]*([A-Za-z0-9]{4,8})(?![A-Za-z0-9])")


def captcha_from(lines_json):
    """The captcha letters in the text Google Lens / Circle to Search shows ("... shown in the box (D G X Q V Q in your
    screenshot)"). Spaced single characters first, then a 4-8 character word after code / characters / text. Case is kept.
    Empty when nothing looks like a captcha."""
    try:
        lines = [str(x) for x in json.loads(lines_json)]
    except Exception:
        return ""
    for ln in lines:
        m = _SPACED.search(ln)
        if m:
            return m.group(1).replace(" ", "")
    # Google Lens: "The access code in the selected box is:" and then the letters alone in their own box
    prev = ""
    for ln in lines:
        cur = ln.strip()
        if not cur:
            continue
        if (re.fullmatch(r"[A-Za-z0-9]{4,8}", cur) and re.search(r"(?i)\b(?:code|captcha|characters?|text|letters)\b|is:?$", prev)
                and not re.fullmatch(r"[A-Za-z][a-z]+", cur) and not cur.islower()):
            return cur
        prev = cur
    for ln in lines:
        for m in _AFTER.finditer(ln):
            c = m.group(1)
            if re.fullmatch(r"[A-Za-z][a-z]+", c) or c.islower():       # an ordinary word, not captcha letters
                continue
            return c
    return ""


def names():
    """Saved flowcharts in the order they were first saved: that order gives each one its number."""
    return list(_charts().keys())


def resolve(token):
    """'2', 'number 2', 'two' -> the 2nd flowchart's name; a name -> that name; None when there is no such flowchart."""
    tok = re.sub(r"(?i)^(?:number|no\.?|#)\s*", "", str(token or "").strip())
    key = teach.norm_label(tok)
    if key.isdigit():
        i = int(key) - 1
        n = names()
        return n[i] if 0 <= i < len(n) else None
    return key if key in _charts() else None


_OTPW = re.compile(r"(?i)\b(?:otp|one[- ]?time|verification|passcode|password|code)\b")


def otp_from(nodes_json):
    """The digits of the lowest message on screen that carries a one-time password (the newest one sits at the bottom of a
    conversation). nodes_json: the screen nodes with their boxes [left, top, right, bottom]. Empty when none."""
    try:
        nodes = json.loads(nodes_json)
    except Exception:
        return ""
    best = None
    for o in nodes:
        txt = " ".join(str(o.get(k, "")) for k in ("t", "d"))
        b = o.get("b") or [0, 0, 0, 0]
        if not _OTPW.search(txt) or len(b) != 4:
            continue
        nums = [m for m in re.findall(r"(?<![\d:.])\d{4,8}(?![\d:])(?!\s?(?:am|pm)\b)", txt, flags=re.I)]
        if not nums:
            continue
        code = next((n for n in nums if len(n) == 6), nums[0])
        key = (b[3], b[1])
        if best is None or key > best[0]:
            best = (key, code)
    return best[1] if best else ""


def lists():
    """Everything the editor can offer, as JSON."""
    return json.dumps({
        "order": names(),
        "items": sorted(teach._D["items"].keys()),
        "flows": sorted(k for k in teach._D["flows"].keys() if k not in _charts()),
        "charts": {k: v.get("blocks", []) for k, v in _charts().items()},
    })


def save(name, blocks_json):
    """Returns the sentence Jerry says."""
    key = teach.norm_label(name)
    if not key:
        return "Give the flowchart a name first."
    try:
        blocks = json.loads(blocks_json)
    except Exception:
        return "I couldn't read that flowchart."
    if not isinstance(blocks, list) or not blocks:
        return "Add at least one block first."
    steps, missing = compile_blocks(blocks)
    if missing:
        return "I don't know %s. Teach or mark it first." % ", ".join(sorted(set(missing))[:3])
    _charts()[key] = {"name": key, "blocks": blocks}
    teach._D["flows"][key] = {"name": key, "pkg": "", "steps": steps}
    teach._save()
    return "Saved the flowchart %s with %d blocks. It is number %d. Say run flowchart %d." % (key, len(blocks), names().index(key) + 1, names().index(key) + 1)


def delete(name):
    key = teach.norm_label(name)
    had = key in _charts()
    _charts().pop(key, None)
    teach._D["flows"].pop(key, None)
    teach._save()
    return had


_EDIT = re.compile(r"(?i)^\s*(?:(?:jerry|hey jerry)[, ]+)?(?:(?:open|edit|make|create|build|new|show|start)\s+)?(?:a\s+|the\s+|my\s+|new\s+)?flow[\s-]?charts?(?:\s+maker|\s+editor)?\s*$")
_RUN = re.compile(r"(?i)^\s*(?:run|start|do|play)\s+(?:the\s+|my\s+)?flow[\s-]?chart\s+(?P<n>.+?)\s*$")
_RUN2 = re.compile(r"(?i)^\s*(?:(?:jerry|hey jerry)[, ]+)?flow[\s-]?chart\s+(?:number\s+|no\.?\s*|#)?(?P<n>\d+|one|two|three|four|five|six|seven|eight|nine|ten)\s*$")
_DEL = re.compile(r"(?i)^\s*(?:(?:jerry|hey jerry)[, ]+)?(?:delete|remove|forget)\s+(?:the\s+|my\s+)?flow[\s-]?chart\s+(?P<n>.+?)\s*$")
_LIST = re.compile(r"(?i)^\s*(?:list|what are)\s+(?:my\s+|the\s+)?flow\s?charts?\s*$")


def parse(raw):
    """-> {"say":..., "action":...} or None."""
    if _EDIT.match(raw):
        return {"say": "Opening the flowchart maker.", "action": {"kind": "flow_editor", "fail_say": "I couldn't open it."}}
    m = _RUN.match(raw) or _RUN2.match(raw)
    if m:
        key = resolve(m.group("n"))
        if not key or key not in _charts() or not teach._D["flows"].get(key):
            have = ", ".join("%d %s" % (i + 1, k) for i, k in enumerate(names()[:8]))
            return {"say": "I don't have a flowchart %s.%s" % (m.group("n"), (" I have " + have + ".") if have else "")}
        f = teach._D["flows"][key]
        return {"say": "Running %s." % key,
                "action": {"kind": "teach", "op": "run", "flow": f, "fail_say": "I got stuck while running %s." % key}}
    m = _DEL.match(raw)
    if m:
        key = resolve(m.group("n"))
        if not key:
            return {"say": "I don't have a flowchart %s." % m.group("n")}
        delete(key)
        return {"say": "Deleted flowchart %s." % key}
    if _LIST.match(raw):
        nm = names()
        return {"say": ("Flowcharts: " + ", ".join("%d %s" % (i + 1, k) for i, k in enumerate(nm)) + ".") if nm else "No flowcharts yet. Say open flowchart."}
    return None


# ------------------------------------------------------------------ analyze: "analyze iphone 17 in flipkart"
_ANALYZE = re.compile(r"(?i)^\s*(?:(?:jerry|hey jerry)[, ]+)?(?P<v>analy[sz]e|review|check out)\s+(?:the\s+)?(?P<kw>.+?)\s+(?:in|on|at|from|using)\s+(?P<app>[a-z0-9 ]+?)\s*$")


def _uses_keyword(blocks):
    return any("{keyword}" in json.dumps(b) for b in blocks or [])


def chart_for_app(app):
    """The analyze chart that belongs to an app: its name matches, or it opens that app."""
    a = teach.norm_label(app).replace(" ", "")
    if not a:
        return None
    best = None
    for key, c in _charts().items():
        if not _uses_keyword(c.get("blocks")):
            continue
        names = [key.replace(" ", "")] + [teach.norm_label(b.get("label", "")).replace(" ", "") for b in c.get("blocks", []) if b.get("t") == "open"]
        if any(n and (n == a or a in n or n in a) for n in names):
            if best is None or key.replace(" ", "") == a:
                best = key
    return best


def parse_analyze(raw):
    m = _ANALYZE.match(raw)
    if not m:
        return None
    kw = " ".join(m.group("kw").split())
    key = chart_for_app(m.group("app"))
    if not key and not re.match(r"(?i)analy", m.group("v")):
        return None
    if not key:
        mine = [k for k, c in _charts().items() if _uses_keyword(c.get("blocks"))]
        return {"say": "I don't have an analyze flowchart for %s.%s Make one in the flowchart maker with {keyword} in the search step." %
                (m.group("app"), (" I have " + ", ".join(sorted(mine)[:5]) + ".") if mine else "")}
    flow = dict(teach._D["flows"].get(key) or {})
    steps = list(flow.get("steps", []))
    if not any(st.get("k") == "report" for st in steps):
        steps.append({"k": "report"})
    flow["steps"] = steps
    flow["vars"] = {"keyword": kw}
    flow["analyze"] = True
    return {"say": "Analyzing %s in %s. Keep the phone unlocked." % (kw, m.group("app")),
            "action": {"kind": "teach", "op": "run", "flow": flow, "fail_say": "I got stuck while analyzing %s." % kw}}


# ------------------------------------------------------------------ report: turn the lines read off the screen into a summary
_COLOURS = ["black", "white", "blue", "red", "green", "yellow", "pink", "purple", "silver", "gold", "grey", "gray", "orange", "titanium",
            "midnight", "starlight", "graphite", "violet", "cream", "lavender", "teal", "brown", "natural", "desert", "cosmic", "deep blue"]
_SPEC_KEYS = ["display", "screen size", "processor", "chipset", "ram", "storage", "internal storage", "rear camera", "primary camera", "front camera",
              "battery", "battery capacity", "operating system", "os", "warranty", "weight", "network type", "sim type"]


def _tokens(s):
    return [w for w in re.findall(r"[a-z0-9]+", (s or "").lower())]


def _inr(v):
    """Spoken Indian amount: 174501 -> '1 lakh 74 thousand 5 hundred and 1 rupees'."""
    n = int(v)
    if n == 0:
        return "0 rupees"
    parts = []
    for size, word in ((10 ** 7, "crore"), (10 ** 5, "lakh"), (1000, "thousand"), (100, "hundred")):
        q = n // size
        if size == 10 ** 7 or size == 100:
            q = q % 10 if size == 100 else q
        else:
            q = q % 100
        if q:
            parts.append("%d %s" % (q, word))
    rest = n % 100
    if rest:
        parts.append(("and %d" % rest) if parts else str(rest))
    return " ".join(parts) + " rupees"


def report(lines_json, keyword=""):
    """lines_json: list of strings read from the screen (lines starting 'RESULT:' are other matching search results)."""
    try:
        lines = [str(x).strip() for x in json.loads(lines_json)]
    except Exception:
        lines = []
    lines = [l for l in lines if l]
    if not lines:
        return "I couldn't read anything on the screen."
    results = [l[7:].strip() for l in lines if l.startswith("RESULT:")]
    body = [l for l in lines if not l.startswith("RESULT:")]
    text = "\n".join(body)
    out = []
    kt = set(_tokens(keyword))
    title = ""
    best = 0
    for l in body[:80]:
        if 8 <= len(l) <= 140:
            sc = len(kt & set(_tokens(l)))
            if sc > best:
                best, title = sc, l
    if title:
        out.append(title.rstrip(". ") + ".")
    prices = []
    for m in re.finditer(r"₹\s?([\d,]{3,})", text):
        v = m.group(1).replace(",", "")
        if v.isdigit() and v not in prices:
            prices.append(v)
    if prices:
        out.append("Price %s." % _inr(prices[0]) + (" Other prices on the page: %s." % ", ".join(_inr(x) for x in prices[1:3]) if len(prices) > 1 else ""))
    rating = None
    for m in re.finditer(r"(?<![\d.])([1-5](?:\.\d)?)\s*(?:★|/\s*5|out of 5|stars?)", text, re.I):
        rating = m.group(1); break
    if rating is None:
        for l in body:
            if re.fullmatch(r"[1-5]\.\d", l):
                rating = l; break
    count = re.search(r"([\d,]{2,})\s+(?:ratings?|reviews?)", text, re.I)
    if rating or count:
        out.append("Rating %s%s." % (rating + " out of 5" if rating else "not shown",
                                      (" from %s ratings" % count.group(1)) if count else ""))
    low = text.lower()
    cols = []
    for c in _COLOURS:
        if re.search(r"\b%s\b" % re.escape(c), low) and c not in cols and not any(c in x for x in cols):
            cols.append(c)
    if cols:
        out.append("Colours seen: %s." % ", ".join(cols[:8]))
    stor = []
    for m in re.finditer(r"\b(\d{1,4})\s?(GB|TB)\b", text, re.I):
        v = "%s %s" % (m.group(1), m.group(2).upper())
        if v not in stor:
            stor.append(v)
    if stor:
        out.append("Memory and storage options mentioned: %s." % ", ".join(stor[:8]))
    specs = []
    for i, l in enumerate(body):
        ll = l.lower().rstrip(":")
        if ll in _SPEC_KEYS and i + 1 < len(body) and len(body[i + 1]) < 120:
            specs.append("%s %s" % (l.rstrip(":"), body[i + 1]))
        else:
            m = re.match(r"(?i)^(%s)\s*[:\-]\s*(.{2,100})$" % "|".join(re.escape(k) for k in _SPEC_KEYS), l)
            if m:
                specs.append("%s %s" % (m.group(1), m.group(2)))
    seen, keep = set(), []
    for sp in specs:
        k = sp.lower()
        if k not in seen:
            seen.add(k); keep.append(sp)
    if keep:
        out.append("Specifications: " + "; ".join(keep[:6]) + ".")
    if len(results) > 1:
        uniq = []
        for r in results:
            if r not in uniq:
                uniq.append(r)
        n_o = len(uniq) - 1
        out.append("The search also showed %d other matching result%s, such as %s." % (n_o, "" if n_o == 1 else "s", "; ".join(uniq[1:3])))
    if len(out) <= 1:
        out.append("I read the page but could not find a price, rating or specifications on it. The screen may hide its text from accessibility.")
    return " ".join(out)


# ------------------------------------------------------------------ step-by-step creation by voice
# "create a flowchart" -> Jerry asks "Step 1?", you say one step at a time ("open chrome", "search kerala example login",
# "zoom towards user id", "tap login id", "wait 5 seconds"), "done" -> "What should I call it?" -> saved.
_G = {"blocks": [], "stage": ""}
_NUMW = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
         "fifteen": 15, "twenty": 20, "thirty": 30, "sixty": 60}


def web_address(text):
    """'example dot com' / 'example.com/x' -> https://... ; '' when it is not an address."""
    t = re.sub(r"(?i)\s+dot\s+", ".", str(text or "").strip())
    t = re.sub(r"(?i)\s+slash\s+", "/", t).replace(" ", "")
    if re.fullmatch(r"(?i)(?:https?://)?(?:[a-z0-9\-]+\.)+[a-z]{2,}(?:[/?#]\S*)?", t):
        return t if re.match(r"(?i)https?://", t) else "https://" + t
    return ""


def guided_start(raw):
    t = " ".join(re.sub(r"[.,!?]", " ", str(raw).lower()).split())
    t = re.sub(r"^(?:jerry|hey jerry|please|let'?s|can you|help me)\s+", "", t)
    return bool(re.fullmatch(r"(?:create|make|build|start|begin|new)\s+(?:a\s+|the\s+|new\s+)?flow ?chart(?:\s+(?:step by step|with steps|by voice|now))?", t) or
                re.fullmatch(r"(?:guide me|help me)\s+(?:to\s+)?(?:create|make|build)\s+(?:a\s+)?flow ?chart", t))


def guided_begin():
    _G["blocks"] = []; _G["stage"] = "steps"


def guided_blocks():
    return list(_G["blocks"])


def _last_open_is_other_app():
    for b in reversed(_G["blocks"]):
        if b.get("t") == "open":
            lab = (b.get("label") or b.get("pkg") or "").lower()
            return "chrome" not in lab and "browser" not in lab
        if b.get("t") in ("google", "url"):
            return False
    return False


def parse_step(raw):
    """One spoken step -> {"cmd": done|cancel|undo} or {"blocks": [..], "apps": [labels to resolve]} or None."""
    s = " ".join(str(raw or "").strip().rstrip(".!?, ").split())
    s = re.sub(r"(?i)^(?:jerry,?\s+|hey jerry,?\s+|step\s+\w+[:,]?\s*|then\s+|next\s+|and then\s+)+", "", s)
    low = s.lower()
    if not low:
        return None
    if re.fullmatch(r"(?:done|finish(?:ed)?|that'?s (?:all|it)|that is all|save(?: it)?|no more(?: steps)?|end|complete|all done|stop)", low):
        return {"cmd": "done"}
    if re.fullmatch(r"(?:cancel|discard|never ?mind|forget it|cancel (?:the )?flow ?chart)", low):
        return {"cmd": "cancel"}
    if re.fullmatch(r"(?:undo|remove (?:the )?last(?: step)?|delete (?:the )?last(?: step)?|go back one step|that was wrong|wrong)", low):
        return {"cmd": "undo"}
    m = re.match(r"(?i)^zoom\s+(?:in\s+)?(?:to|towards?|on|into|at)\s+(?:the\s+)?(.+)$", s)
    if m:
        return {"blocks": [{"t": "zoom", "text": m.group(1).strip()}]}
    if re.fullmatch(r"(?:hit |press |tap |click )?(?:enter|search|go)(?: key| button)?", low):
        return {"blocks": [{"t": "search"}]}
    m = re.match(r"(?i)^(?:go to|visit|browse(?: to)?|open (?:the )?(?:website|site|web ?page|web address|url|link))\s+(.+)$", s)
    if m:
        u = web_address(m.group(1))
        return {"blocks": [{"t": "url", "url": u}]} if u else None
    m = re.match(r"(?i)^(?:open|launch|start)\s+(?:the\s+)?(.+?)(?:\s+app)?$", s)
    if m:
        u = web_address(m.group(1))
        if u:
            return {"blocks": [{"t": "url", "url": u}]}
        return {"blocks": [{"t": "open", "label": m.group(1).strip(), "pkg": ""}], "apps": [m.group(1).strip()]}
    m = re.match(r"(?i)^close\s+(?:the\s+)?(.+?)(?:\s+app)?$", s)
    if m:
        return {"blocks": [{"t": "close", "label": m.group(1).strip(), "pkg": ""}], "apps": [m.group(1).strip()]}
    m = re.match(r"(?i)^(?:search(?:\s+for|\s+on google|\s+google for)?|google|look up|find on google)\s+(.+)$", s)
    if m:
        q = m.group(1).strip()
        if _last_open_is_other_app():                     # inside an app: type it into the search box and press search
            return {"blocks": [{"t": "type", "text": q}, {"t": "search"}]}
        return {"blocks": [{"t": "google", "query": q}]}
    if re.fullmatch(r"(?:read|get|solve|find)(?: the)? captcha(?: (?:with|using|through|by) (?:google )?(?:lens|photos))?", low):
        return {"blocks": [{"t": "captcha_photo"}]}
    if re.fullmatch(r"(?:type|enter|paste|write|put)(?: in)?(?: the)? captcha(?: code| letters)?", low):
        return {"blocks": [{"t": "paste_captcha"}]}
    if re.fullmatch(r"(?:read|get|find|copy)(?: the)?(?: latest| newest| last)? (?:otp|one time password|verification code)(?: from (?:the )?(?:screen|message|messages))?", low):
        return {"blocks": [{"t": "otp_screen"}]}
    if re.fullmatch(r"(?:type|enter|paste|write|put)(?: in)?(?: the)? (?:otp|one time password)", low):
        return {"blocks": [{"t": "paste_captcha"}]}
    m = re.match(r"(?i)^(?:type|write|input|enter)\s+(.+)$", s)
    if m:
        return {"blocks": [{"t": "type", "text": m.group(1).strip()}]}
    m = re.match(r"(?i)^wait(?:\s+for)?\s+(\d+(?:\.\d+)?|\w+)\s*(?:seconds?|secs?|s)?$", low)
    if m:
        v = m.group(1)
        sec = float(v) if re.fullmatch(r"\d+(?:\.\d+)?", v) else _NUMW.get(v)
        if sec:
            return {"blocks": [{"t": "wait", "ms": int(sec * 1000)}]}
    m = re.fullmatch(r"scroll\s*(down|up)?", low)
    if m:
        return {"blocks": [{"t": "scroll", "dir": m.group(1) or "down"}]}
    if re.fullmatch(r"(?:go |press |tap )?back", low):
        return {"blocks": [{"t": "back"}]}
    if re.fullmatch(r"(?:go |press |tap )?home", low):
        return {"blocks": [{"t": "home"}]}
    if re.fullmatch(r"read(?: the)? (?:screen|page)", low):
        return {"blocks": [{"t": "read", "scrolls": 0}]}
    m = re.match(r"(?i)^(?:click|tap|press|select|touch)\s+(?:on\s+)?(?:the\s+)?(.+?)(?:\s+(?:button|option|link|tab))?$", s)
    if m:
        what = m.group(1).strip()
        key = teach.norm_label(what)
        if key and key in teach._D["items"]:
            return {"blocks": [{"t": "item", "name": key}]}
        return {"blocks": [{"t": "click_text", "text": what}]}
    return None


def guided_add(blocks):
    _G["blocks"].extend(blocks)
    return len(_G["blocks"])


def guided_undo():
    if _G["blocks"]:
        _G["blocks"].pop()
    return len(_G["blocks"])


def guided_cancel():
    _G["blocks"] = []; _G["stage"] = ""


def guided_save(name):
    msg = save(name, json.dumps(_G["blocks"]))
    if msg.startswith("Saved"):
        _G["blocks"] = []; _G["stage"] = ""
    return msg


# ------------------------------------------------------------------ run a saved flowchart by just saying what it is called
_NAME_STOP = set("""can could would will you please pls plz jerry hey hi ok okay kindly just now run start do play execute begin launch
the a an my for me to i want need lets let s go ahead flowchart flow chart workflow and then it do""".split())


def _name_tokens(text):
    t = re.sub(r"[^a-z0-9 ]", " ", str(text).lower())
    t = re.sub(r"\b(?:log|sign)\s*(?:in|on)\b", "login", t)
    return frozenset(w for w in t.split() if w not in _NAME_STOP)


def parse_name(raw):
    """'psc login', 'log in to psc please', 'can you please log in to psc' -> run the saved flowchart whose name has the same
    words (politeness, 'run', 'log in' / 'login' ignored). None when no saved flowchart matches exactly."""
    want = _name_tokens(raw)
    if not want:
        return None
    for key in names():
        if _name_tokens(key) == want and teach._D["flows"].get(key):
            return {"say": "Running %s." % key,
                    "action": {"kind": "teach", "op": "run", "flow": teach._D["flows"][key], "fail_say": "I got stuck while running %s." % key}}
    return None
