"""Look at a product inside a shopping app (Flipkart, Amazon, Myntra ...), step by step:
open the app, close pop-ups, search, open the matching result, ask which colour / storage, show the photos
full screen, then open the specifications and read the main ones aloud.

Python does the understanding (what was said, which result matches, which options exist, what to read out);
ShopApp.kt does the tapping. Nothing is ever bought or added to a cart.
"""
import json
import re

import shop

APPS = {
    "flipkart": {"name": "Flipkart", "pkgs": ["com.flipkart.android"],
                 "search": ["Search for Products, Brands and More", "Search Flipkart", "Search"]},
    "amazon": {"name": "Amazon", "pkgs": ["in.amazon.mShop.android.shopping", "com.amazon.mShop.android.shopping"],
               "search": ["Search Amazon.in", "Search", "id:rs_search_src_text"]},
    "myntra": {"name": "Myntra", "pkgs": ["com.myntra.android"], "search": ["Search for brands & products", "Search"]},
    "ajio": {"name": "Ajio", "pkgs": ["com.ril.ajio"], "search": ["Search AJIO", "Search"]},
    "meesho": {"name": "Meesho", "pkgs": ["com.meesho.supply"], "search": ["Search for Sarees, Kurtis, Cosmetics", "Search"]},
    "bigbasket": {"name": "BigBasket", "pkgs": ["com.bigbasket.mobileapp"], "search": ["Search for Products", "Search"]},
    "instamart": {"name": "Swiggy Instamart", "pkgs": ["in.swiggy.android"], "search": ["Search for", "Search"]},
    "tatacliq": {"name": "Tata CLiQ", "pkgs": ["com.tul.tatacliq"], "search": ["Search", "Search for products"]},
    "croma": {"name": "Croma", "pkgs": ["com.tatadigital.croma", "com.croma.android"], "search": ["Search", "Search for products"]},
}
ALIASES = {"flipkart": "flipkart", "flip kart": "flipkart", "amazon": "amazon", "amazon.in": "amazon", "amazon india": "amazon",
           "myntra": "myntra", "ajio": "ajio", "meesho": "meesho", "bigbasket": "bigbasket", "big basket": "bigbasket",
           "instamart": "instamart", "swiggy instamart": "instamart", "tata cliq": "tatacliq", "tatacliq": "tatacliq",
           "tata click": "tatacliq", "croma": "croma"}
SITE_RX = "|".join(sorted((re.escape(a) for a in ALIASES), key=len, reverse=True))
_CMD = re.compile(r"^(?:please\s+)?(?:check\s*out|checkout|look\s*up|lookup|look\s+at|show\s+me|find|search\s+for|search|open|view)\s+"
                  r"(?:the\s+)?(?P<q>.+?)\s+(?:in|on|at|from|using|inside)\s+(?:the\s+)?(?P<site>" + SITE_RX + r")(?:\s+app)?\s*$")
_PRICE_WORDS = re.compile(r"\b(price|prices|cost|cheapest|cheap|compare|best deal|how much)\b")
COLORS = ["black", "blue", "white", "green", "red", "pink", "purple", "silver", "gold", "grey", "gray", "yellow", "orange", "brown",
          "violet", "titanium", "cyan", "lavender", "cream", "beige", "maroon", "navy", "midnight", "graphite", "mint", "teal",
          "bronze", "champagne", "rose", "coral", "lime", "emerald", "sapphire", "aqua", "elegant", "pearl", "starlight"]
_P = {"pending": None, "tries": 0}


def reset():
    _P["pending"], _P["tries"] = None, 0


def pending():
    return _P["pending"] is not None


def site_key(text):
    return ALIASES.get((text or "").strip().lower(), "")


def pick_pkg(site, installed):
    for p in APPS[site]["pkgs"]:
        if p in installed:
            return p
    return ""


_SITE_END = re.compile(r"\b(?:in|on|at|from|using|inside)\s+(?:the\s+)?(?P<site>" + SITE_RX + r")(?:\s+app)?\s*$")
_PRICE_JUNK = re.compile(r"\b(?:check|what(?:'?s| is| are)|tell me|show me|find|look\s*up|lookup|search(?:\s+for)?|how much(?:\s+(?:is|does|for))?|"
                         r"the|price|prices|cost|costs|of|for|rate|cheapest|cheap|compare|best deal|in rupees|please|me|a|an)\b")


def _parse_price(low):
    """'price of realme 14 pro on amazon' -> a price check inside that one shopping app (None when no app is named)."""
    if re.search(r"\b(?:cheapest|best price|best deal|lowest|compare|comparison|deals?)\b", low):
        return None                                      # shopping around: shop.py compares on the web
    m = _SITE_END.search(low)
    if not m or len(re.findall(SITE_RX, low)) != 1:      # no app named, or several shops: shop.py compares on the web
        return None
    site = site_key(m.group("site"))
    q = re.sub(r"\s+", " ", _PRICE_JUNK.sub(" ", low[:m.start()])).strip()
    if not site or len(q) < 2:
        return None
    app = APPS[site]
    return {"say": "Checking the price of %s in %s." % (q, app["name"]),
            "action": {"kind": "shop_app", "op": "start", "mode": "price", "site": site, "name": app["name"], "pkgs": app["pkgs"],
                       "search": app["search"], "query": q, "fail_say": "I couldn't finish that in %s." % app["name"]}}


def dump_parse(raw):
    """'dump screen' -> True: copy what Jerry sees on the screen so it can be pasted to the developer."""
    low = re.sub(r"[.!?,]+", " ", re.sub(r"(?i)^((?:hey|ok|okay|eda|edi) )?jerry\b[ ,]*", "", (raw or "").strip()).lower()).strip()
    return bool(re.fullmatch(r"(?:please )?(?:dump|copy|save|export)\s+(?:the\s+)?screen(?:\s+(?:details|info|nodes|data|dump))?|screen dump", low))


def parse(raw, t):
    """'checkout realme p4x 5g in flipkart' -> {'say', 'action'} or None."""
    low = re.sub(r"[.!?,]+", " ", re.sub(r"(?i)^((?:hey|ok|okay|eda|edi) )?jerry\b[ ,]*", "", (raw or "").strip()).lower())
    low = re.sub(r"\s+", " ", low).strip()
    if _PRICE_WORDS.search(low):
        return _parse_price(low)
    m = _CMD.match(low)
    if not m:
        return None
    site = site_key(m.group("site"))
    q = m.group("q").strip()
    q = re.sub(r"^(?:for|a|an|the)\s+", "", q).strip()
    if not site or len(q) < 2:
        return None
    q = " ".join(w if not w.isalpha() or len(w) > 4 else w for w in q.split())
    app = APPS[site]
    return {"say": "Opening %s for %s." % (app["name"], q),
            "action": {"kind": "shop_app", "op": "start", "site": site, "name": app["name"], "pkgs": app["pkgs"],
                       "search": app["search"], "query": q, "fail_say": "I couldn't finish that in %s." % app["name"]}}


# ---------------------------------------------------------------- reading the screen
def _nodes(nodes_json):
    try:
        return json.loads(nodes_json) if isinstance(nodes_json, str) else nodes_json
    except Exception:
        return []


def _screen(nodes):
    sw = max([n["b"][2] for n in nodes if n.get("b")] or [1080])
    sh = max([n["b"][3] for n in nodes if n.get("b")] or [2400])
    return sw, sh


def result_bounds(nodes_json, query):
    """Bounds of the first search result whose title is the asked product ('' if none)."""
    nodes = _nodes(nodes_json)
    sw, sh = _screen(nodes)
    best, loose = None, None
    for n in nodes:
        b = n.get("b")
        title = (n.get("t") or n.get("d") or "").strip()
        if not b or len(title) < 6 or b[1] < sh * 0.12 or b[3] > sh * 0.97:
            continue
        low = title.lower()
        if "sponsored" in low or low in ("ad", "sponsored"):
            continue
        if shop.title_matches(title, query):
            if best is None or b[1] < best[1]:
                best = b
        elif loose is None and sum(1 for w in query.lower().split() if w in low) >= max(1, len(query.split()) - 1) and len(title) > 12:
            loose = b
    pick = best or loose
    return json.dumps(pick) if pick else ""


def search_bounds(nodes_json):
    """Where the search box is, from its shape, when it has no readable label (Flipkart's shows a rotating hint such as "mobiles"):
    a wide, short box in the upper part of the screen. Prefers one that says 'search', is editable or clickable. '' if none."""
    nodes = _nodes(nodes_json)
    sw, sh = _screen(nodes)
    best, score_best = None, 0
    for n in nodes:
        b = n.get("b")
        if not b:
            continue
        w, h = b[2] - b[0], b[3] - b[1]
        if w < sw * 0.45 or h < sh * 0.03 or h > sh * 0.11 or b[1] < sh * 0.04 or b[1] > sh * 0.32:
            continue
        label = ((n.get("t") or "") + " " + (n.get("d") or "") + " " + (n.get("r") or "")).lower()
        sc = 1
        if "search" in label:
            sc += 6
        if n.get("e"):
            sc += 5
        if n.get("c"):
            sc += 2
        if w >= sw * 0.7:
            sc += 1
        if sc > score_best or (sc == score_best and best and w * h > (best[2] - best[0]) * (best[3] - best[1])):
            best, score_best = b, sc
    return json.dumps(best) if best and score_best >= 2 else ""


_PRICE_RX = re.compile(r"(?:₹|rs\.?\s?|inr\s?)\s?([\d,]{3,9}(?:\.\d+)?)", re.I)
_NOT_PRICE = re.compile(r"(?i)emi|/\s?mo|per month|month|off\b|cashback|save|discount|bank|exchange|coupon|cart|delivery")


def _title_node(nodes, query):
    sw, sh = _screen(nodes)
    best = None
    for n in nodes:
        b = n.get("b")
        title = (n.get("t") or n.get("d") or "").strip()
        if not b or len(title) < 6 or b[1] < sh * 0.12 or b[3] > sh * 0.97:
            continue
        low = title.lower()
        if "sponsored" in low or low in ("ad", "sponsored"):
            continue
        if shop.title_matches(title, query) and (best is None or b[1] < best["b"][1]):
            best = n
    return best


def price_of(nodes_json, query):
    """The price shown with the first search result that is the asked phone: {'title','price','num'} as JSON, or ''."""
    nodes = _nodes(nodes_json)
    tn = _title_node(nodes, query)
    if not tn:
        return ""
    tb = tn["b"]
    cands = []
    for n in nodes:
        b = n.get("b")
        txt = " ".join(x for x in ((n.get("t") or ""), (n.get("d") or "")) if x)
        if not b or n is tn or not txt or _NOT_PRICE.search(txt):
            continue
        m = _PRICE_RX.search(txt)
        if not m or b[1] < tb[1] - 40 or b[1] > tb[3] + 460:
            continue
        try:
            num = float(m.group(1).replace(",", ""))
        except ValueError:
            continue
        if num < 2000:
            continue
        cands.append((abs(b[1] - tb[3]), num, m.group(1)))
    if not cands:
        return ""
    cands.sort()
    _d, num, shown = cands[0]
    return json.dumps({"title": (tn.get("t") or tn.get("d") or "").strip(), "price": "₹" + shown, "num": num}, ensure_ascii=False)


def price_say(nodes_json, query, name):
    p = price_of(nodes_json, query)
    if not p:
        return ""
    d = json.loads(p)
    title = re.sub(r"\s+", " ", d["title"])[:70]
    return "On %s, %s is %s rupees." % (name, title, d["price"].lstrip("₹"))


def variants(texts):
    """{'colors': [...], 'storage': [...]} from the short texts on a product page, in screen order."""
    colors, storage = [], []
    for raw in texts:
        t = (raw or "").strip()
        if not t or len(t) > 24 or "₹" in t or "%" in t:
            continue
        low = t.lower()
        m = re.fullmatch(r"(\d{2,4})\s?(gb|tb)(?:\s*(?:rom|storage))?", low)
        if m:
            label = "%s %s" % (m.group(1), m.group(2).upper())
            if label not in storage:
                storage.append(label)
            continue
        if "ram" in low or "gb" in low or "star" in low or "rating" in low:
            continue
        words = re.findall(r"[a-z]+", low)
        if words and len(words) <= 3 and any(w in COLORS for w in words) and not re.search(r"\d", low):
            label = t.title()
            if label.lower() not in [c.lower() for c in colors]:
                colors.append(label)
    return {"colors": colors[:8], "storage": storage[:6]}


def _join(items):
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def ask(texts_json, site, query, pkg):
    """Sets up the question. Returns the spoken question, or '' when there is nothing to choose."""
    v = variants(_nodes(texts_json))
    if len(v["colors"]) < 2 and len(v["storage"]) < 2:
        reset()
        return ""
    _P["pending"] = {"site": site, "query": query, "pkg": pkg, "colors": v["colors"], "storage": v["storage"]}
    _P["tries"] = 0
    parts = []
    if v["colors"]:
        parts.append("colours %s" % _join(v["colors"]))
    if v["storage"]:
        parts.append("storage %s" % _join(v["storage"]))
    return "I found it. It comes in %s. Which one do you want? Say a colour, a storage, or both. Or say any." % " and ".join(parts)


def choose(raw):
    """The answer to the question. -> {'say', 'action'} / {'say'} (ask again) / None (not an answer)."""
    p = _P["pending"]
    if not p:
        return None
    low = re.sub(r"[.!?,]+", " ", re.sub(r"(?i)^((?:hey|ok|okay|eda|edi) )?jerry\b[ ,]*", "", (raw or "").strip()).lower())
    low = re.sub(r"\s+", " ", low).strip()
    if re.match(r"^(?:cancel|stop|never mind|forget it|no thanks)\b", low):
        reset()
        return {"say": "Okay, I'll stop there."}
    labels = []
    if re.search(r"\b(any|anything|first|default|doesn'?t matter|no preference|whatever|skip)\b", low):
        pass
    else:
        nums = re.findall(r"\b(\d{2,4})\b", low)
        for st in p["storage"]:
            if st.split()[0] in nums or st.lower() in low:
                labels.append(st)
        for c in p["colors"]:
            if any(w in low for w in re.findall(r"[a-z]+", c.lower()) if w in COLORS) :
                labels.append(c)
        if not labels:
            _P["tries"] += 1
            if _P["tries"] >= 2:
                labels = []                      # give up asking: carry on with what the page shows
            else:
                opts = ([c for c in p["colors"]] + [s for s in p["storage"]])
                return {"say": "Sorry, which one: %s?" % _join(opts)}
    act = {"kind": "shop_app", "op": "pick", "site": p["site"], "pkg": p["pkg"], "query": p["query"], "labels": labels,
           "fail_say": "I couldn't finish that."}
    reset()
    return {"say": ("Choosing %s." % _join(labels)) if labels else "Okay, going with what's showing.", "action": act}


def image_bounds(nodes_json):
    """The big product photo near the top of the product page ('' if none)."""
    nodes = _nodes(nodes_json)
    sw, sh = _screen(nodes)
    best, area = None, 0
    for n in nodes:
        b = n.get("b")
        if not b:
            continue
        cl = (n.get("cl") or "")
        w, h = b[2] - b[0], b[3] - b[1]
        if w < sw * 0.6 or h < sh * 0.15 or b[1] > sh * 0.6 or b[3] > sh * 0.85:
            continue
        if cl in ("ImageView", "ViewPager", "RecyclerView", "ViewGroup", "FrameLayout", "Image") and w * h > area:
            best, area = b, w * h
    return json.dumps(best) if best else ""


KEYS = [("RAM", r"^(?:ram|memory)$"), ("Storage", r"^(?:internal storage|storage|rom|internal memory)$"),
        ("Display", r"^(?:display size|screen size|display|display type|resolution)$"),
        ("Processor", r"^(?:processor type|processor|chipset|processor brand|soc)$"),
        ("Rear camera", r"^(?:primary camera|rear camera|camera|primary camera features)$"),
        ("Front camera", r"^(?:secondary camera|front camera|selfie camera)$"),
        ("Battery", r"^(?:battery capacity|battery)$"), ("Charging", r"^(?:charging|fast charging|charger)$"),
        ("Software", r"^(?:operating system|os|os version name)$"), ("Network", r"^(?:network type|network|supported networks)$")]
_LOOSE = [("Battery", r"\b\d{4,5}\s?mah\b"), ("Rear camera", r"\b\d{2,3}\s?mp\b.*(?:rear|primary|camera)|(?:rear|primary).*\b\d{2,3}\s?mp\b"),
          ("Display", r"\b\d\.\d{1,2}\s?(?:inch|cm|\")"), ("RAM", r"\b\d{1,2}\s?gb\s?ram\b"),
          ("Charging", r"\b\d{2,3}\s?w\b.*charg|charg.*\b\d{2,3}\s?w\b")]


def spec_summary(texts_json, name=""):
    """A few lines to read aloud from the specification page's texts (key, value, key, value ...)."""
    lines = [re.sub(r"\s+", " ", (x or "")).strip() for x in _nodes(texts_json)]
    lines = [x for x in lines if x]
    found = {}
    for i, ln in enumerate(lines):
        low = ln.lower().rstrip(":")
        for label, rx in KEYS:
            if label in found or not re.match(rx, low):
                continue
            if i + 1 < len(lines):
                val = lines[i + 1]
                if 0 < len(val) <= 80 and not any(re.match(r2, val.lower().rstrip(":")) for _, r2 in KEYS):
                    found[label] = val
    for ln in lines:
        for label, rx in _LOOSE:
            if label not in found and re.search(rx, ln.lower()) and len(ln) <= 90:
                found[label] = ln
    if not found:
        return "I opened the page but couldn't read its specifications."
    order = [k for k, _ in KEYS if k in found]
    return ("%s: " % name if name else "Specifications: ") + ". ".join("%s %s" % (k, found[k]) for k in order[:8]) + "."
