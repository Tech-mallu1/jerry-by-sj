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
    """A web address is matched without https://, www. and the path: thulasi.psc.kerala.gov.in/thulasi/ -> thulasi.psc.kerala.gov.in"""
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
    for ln in lines:
        for m in _AFTER.finditer(ln):
            c = m.group(1)
            if re.fullmatch(r"[A-Za-z][a-z]+", c) or c.islower():       # an ordinary word, not captcha letters
                continue
            return c
    return ""


def lists():
    """Everything the editor can offer, as JSON."""
    return json.dumps({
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
    return "Saved the flowchart %s with %d blocks. Say run flowchart %s." % (key, len(blocks), key)


def delete(name):
    key = teach.norm_label(name)
    had = key in _charts()
    _charts().pop(key, None)
    teach._D["flows"].pop(key, None)
    teach._save()
    return had


_EDIT = re.compile(r"(?i)^\s*(?:(?:jerry|hey jerry)[, ]+)?(?:(?:open|edit|make|create|build|new|show|start)\s+)?(?:a\s+|the\s+|my\s+|new\s+)?flow[\s-]?charts?(?:\s+maker|\s+editor)?\s*$")
_RUN = re.compile(r"(?i)^\s*(?:run|start|do|play)\s+(?:the\s+|my\s+)?flow[\s-]?chart\s+(?P<n>.+?)\s*$")
_LIST = re.compile(r"(?i)^\s*(?:list|what are)\s+(?:my\s+|the\s+)?flow\s?charts?\s*$")


def parse(raw):
    """-> {"say":..., "action":...} or None."""
    if _EDIT.match(raw):
        return {"say": "Opening the flowchart maker.", "action": {"kind": "flow_editor", "fail_say": "I couldn't open it."}}
    m = _RUN.match(raw)
    if m:
        key = teach.norm_label(m.group("n"))
        f = teach._D["flows"].get(key)
        if not f or key not in _charts():
            have = ", ".join(sorted(_charts().keys())[:6])
            return {"say": "I don't have a flowchart called %s.%s" % (key, (" I have " + have + ".") if have else "")}
        return {"say": "Running %s." % key,
                "action": {"kind": "teach", "op": "run", "flow": f, "fail_say": "I got stuck while running %s." % key}}
    if _LIST.match(raw):
        names = sorted(_charts().keys())
        return {"say": ("Flowcharts: " + ", ".join(names) + ".") if names else "No flowcharts yet. Say open flowchart."}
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
