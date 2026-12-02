"""Phone spec answers. The phone fetches the GSMArena spec page; this module reads the table and answers from it.
Nothing is made up: every number comes from the page. Ask for one feature and you get only that feature."""
import html as _html
import json
import re

BRANDS = ("samsung galaxy iphone apple xiaomi redmi poco realme oneplus nord vivo oppo motorola moto pixel google iqoo infinix "
          "tecno techno honor nokia hmd lava itel narzo nazro huawei sony xperia asus rog zenfone fairphone cmf lenovo zte nubia redmagic "
          "ulefone doogee blackview oukitel micromax karbonn intex gionee panasonic htc tcl alcatel meizu coolpad sharp "
          "spark camon pova phantom reno realme ace magic nxtquantum jiophone lyf").split() + [
    "nothing phone", "ai plus", "ai+", "mi note", "mi max", "mix fold", "mi pad", "oppo find", "galaxy s", "galaxy a", "galaxy m",
    "galaxy f", "z fold", "z flip", "google pixel", "moto g", "moto e", "edge 50", "iphone se", "pixel pro"]
BRAND_RE = re.compile(r"(?<![a-z0-9])(?:" + "|".join(re.escape(b) for b in sorted(set(BRANDS), key=len, reverse=True)) +
                      r"|mi\s?\d+[a-z]*|mi\s?(?:note|max|mix|a\d)|(?:phone|poco|moto|narzo|vivo)\s?[a-z]?\d+[a-z]*)(?![a-z0-9])")
# feature -> words the user may say, and which spec rows to read: (section regex, label regex)
FEATURES = {
    "display": (["display", "screen", "panel", "amoled", "refresh rate"], [("Display", "Type|Size|Resolution|Protection|Refresh rate")]),
    "chipset": (["processor", "chipset", "cpu", "soc", "snapdragon", "dimensity", "gpu"], [("Platform", "Chipset|CPU|GPU")]),
    "memory": (["ram", "storage", "memory", "microsd", "sd card", "expandable"], [("Memory", "Card slot|Internal")]),
    "camera": (["camera", "photo", "video recording", "megapixel", "mp"], [("Main Camera", ".*"), ("Selfie camera", ".*")]),
    "selfie": (["selfie", "front camera"], [("Selfie camera", ".*")]),
    "battery": (["battery", "charging", "charger", "mah", "fast charge"], [("Battery", "Type|Charging")]),
    "os": (["os", "android version", "software", "update", "ui"], [("Platform", "OS")]),
    "weight": (["weight", "heavy", "thickness", "dimensions", "size and weight"], [("Body", "Dimensions|Weight")]),
    "network": (["5g", "network", "bands", "volte"], [("Network", "Technology|5G bands|4G bands")]),
    "sim": (["sim", "dual sim", "esim"], [("Body", "SIM")]),
    "connectivity": (["wifi", "wi-fi", "bluetooth", "nfc", "usb", "gps", "infrared"], [("Comms", ".*")]),
    "audio": (["speaker", "speakers", "headphone jack", "3.5mm", "audio", "jack"], [("Sound", ".*")]),
    "sensors": (["sensor", "sensors", "fingerprint", "gyro"], [("Features", "Sensors")]),
    "price": (["price", "cost"], [("Misc", "Price")]),
    "build": (["build", "water resistant", "waterproof", "ip rating", "dust"], [("Body", "Build")]),
    "release": (["release", "launched", "announced", "launch date"], [("Launch", "Announced|Status")]),
}
NAMES = {"display": "Display", "chipset": "Processor", "memory": "RAM and storage", "camera": "Cameras", "selfie": "Selfie camera",
         "battery": "Battery", "os": "Software", "weight": "Size and weight", "network": "Network", "sim": "SIM",
         "connectivity": "Connectivity", "audio": "Audio", "sensors": "Sensors", "price": "Price", "build": "Build", "release": "Release"}
OVERVIEW = ["display", "chipset", "memory", "camera", "battery", "os", "weight"]
_last = {"name": "", "specs": None}


def _clean(s):
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def parse_specs(page):
    """{'title': ..., 'rows': [(section, label, value)]} from a GSMArena spec page."""
    title = ""
    m = re.search(r'data-spec="modelname"[^>]*>(.*?)<', page, re.S) or re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S)
    if m:
        title = _clean(m.group(1))
    rows, section = [], ""
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S):
        th = re.search(r"<th[^>]*>(.*?)</th>", tr, re.S)
        if th and _clean(th.group(1)):
            section = _clean(th.group(1))
        ttl = re.search(r'<td[^>]*class="[^"]*\bttl\b[^"]*"[^>]*>(.*?)</td>', tr, re.S)
        nfo = re.search(r'<td[^>]*class="[^"]*\bnfo\b[^"]*"[^>]*>(.*?)</td>', tr, re.S)
        if not nfo:                       # a layout without the ttl/nfo classes (the mobile site): plain two-cell rows
            cells = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
            if len(cells) == 2 and _clean(cells[0]) and _clean(cells[1]) and len(_clean(cells[0])) < 40:
                ttl = re.match(r"(.*)", cells[0], re.S)
                nfo = re.match(r"(.*)", cells[1], re.S)
        if nfo:
            label = _clean(ttl.group(1)) if ttl else ""
            val = _clean(nfo.group(1))
            if val:
                rows.append((section, label, val))
    return {"title": title, "rows": rows}


def first_link(page):
    m = re.search(r'<a href="([a-z0-9_]+-\d+\.php)"', page)
    return m.group(1) if m else ""


def get(sp, section_rx, label_rx):
    out = []
    for sec, lab, val in sp["rows"]:
        if re.fullmatch(section_rx, sec, re.I) and (re.fullmatch(label_rx, lab, re.I) or label_rx == ".*" or re.search(label_rx, lab, re.I)):
            out.append((lab, val))
    return out


def one(sp, section_rx, label_rx):
    r = get(sp, section_rx, label_rx)
    return r[0][1] if r else ""


def feature_text(sp, feat):
    parts = []
    for sec, lab in FEATURES[feat][1]:
        for l, v in get(sp, sec, lab):
            parts.append(("%s: %s" % (l, v)) if l and l != "\xa0" else v)
    return NAMES[feat] + ". " + ("; ".join(parts) if parts else "not listed on the spec page") + "."


def _num(rx, s):
    m = re.search(rx, s or "", re.I)
    return float(m.group(1).replace(",", "")) if m else None


def pros_cons(sp):
    pros, cons = [], []
    disp = one(sp, "Display", "Type")
    bat = one(sp, "Battery", "Type")
    chg = one(sp, "Battery", "Charging")
    mem = one(sp, "Memory", "Internal")
    card = one(sp, "Memory", "Card slot")
    comms = " ".join(v for _, v in get(sp, "Comms", ".*"))
    jack = one(sp, "Sound", "3.5mm jack")
    build = one(sp, "Body", "Build")
    net = one(sp, "Network", "Technology")
    mah = _num(r"(\d{3,5})\s*mAh", bat)
    watt = _num(r"(\d{2,3})\s*W\b", chg)
    hz = _num(r"(\d{2,3})\s*Hz", disp)
    if re.search(r"amoled|oled", disp, re.I):
        pros.append("OLED-type display (%s)" % disp.split(",")[0])
    elif re.search(r"\bips\b|lcd", disp, re.I):
        cons.append("%s panel, not OLED" % ("IPS LCD" if re.search(r"ips", disp, re.I) else "LCD"))
    if hz and hz >= 120:
        pros.append("%d Hz refresh rate" % hz)
    elif hz and hz <= 60:
        cons.append("only %d Hz refresh rate" % hz)
    if mah and mah >= 5000:
        pros.append("large %d mAh battery" % mah)
    elif mah and mah < 4300:
        cons.append("modest %d mAh battery" % mah)
    if watt and watt >= 65:
        pros.append("%d W fast charging" % watt)
    elif watt and watt <= 20:
        cons.append("slow %d W charging" % watt)
    if re.search(r"\b5G\b", net):
        pros.append("5G supported")
    elif net:
        cons.append("no 5G")
    if re.search(r"NFC", comms) and not re.search(r"NFC\s*(No|—)", comms):
        pros.append("NFC")
    elif comms:
        cons.append("no NFC")
    if re.search(r"microSD", card, re.I) and not re.search(r"\bNo\b", card):
        pros.append("microSD slot")
    elif card:
        cons.append("no microSD slot")
    if re.search(r"\byes\b", jack, re.I):
        pros.append("3.5 mm headphone jack")
    elif jack:
        cons.append("no 3.5 mm headphone jack")
    if re.search(r"IP6\d|IP5\d", build + " " + " ".join(v for _, v in get(sp, "Body", ".*")) , re.I):
        pros.append("dust and water resistance rating")
    elif sp.get("full", True):
        cons.append("no IP water-resistance rating listed")
    if re.search(r"UFS", mem):
        pros.append("UFS storage")
    elif re.search(r"eMMC", mem):
        cons.append("slow eMMC storage")
    return pros, cons


def overview(sp):
    lines = ["%s." % sp["title"]]
    for f in OVERVIEW:
        t = feature_text(sp, f)
        lines.append(t)
    pros, cons = pros_cons(sp)
    lines.append("Pros: " + ("; ".join(pros) if pros else "none stand out on paper") + ".")
    lines.append("Cons: " + ("; ".join(cons) if cons else "none stand out on paper") + ".")
    lines.append("Pros and cons are judged from the listed specs, not from testing.")
    return " ".join(lines)


def mismatch(title, query):
    """A warning when the page opened is not obviously the phone that was asked for."""
    if not query:
        return ""
    low = re.sub(r"[^a-z0-9 ]", " ", title.lower())
    miss = [w for w in re.findall(r"[a-z0-9]+", query.lower()) if w not in low.split()]
    return ("Heads up: you asked for %s but the page is for %s. " % (query, title)) if miss else ""


def answer_html(page, feature, query=""):
    sp = parse_specs(page)
    if not sp["rows"]:
        return "I couldn't read that spec page."
    _last.update(name=sp["title"], specs=sp)
    warn = mismatch(sp["title"], query)
    if feature and feature in FEATURES:
        return "%s%s. %s" % (warn, sp["title"], feature_text(sp, feature))
    return warn + overview(sp)


def answer_json(page, feature="", query=""):
    try:
        return answer_html(page, feature or None, query)
    except Exception:
        return "I couldn't read that spec page."


def _feature_in(t):
    for f, (words, _) in FEATURES.items():
        for w in words:
            if re.search(r"(?<![a-z0-9])" + re.escape(w) + r"(?![a-z0-9])", t):
                return f
    return None


def parse(raw, t):
    """Returns {'say','action'} for the phone to fetch, or None."""
    has_brand = BRAND_RE.search(t.replace("+", " plus ").replace("ai plus", "ai plus")) or re.search(r"\b(phone|mobile|smartphone)\b", t)
    wants_overview = re.search(r"\b(specs?|specifications?|features?|pros and cons|review|tell me about|details of|about the)\b", t)
    feat = _feature_in(t)
    # follow-up about the phone we just discussed: "what about its camera"
    if _last["name"] and re.search(r"\b(its|it's|the same phone)\b", t) and feat and not has_brand:
        return {"say": feature_text(_last["specs"], feat), "ask": False}
    if re.search(r"\b(my|mine|this|our)\b|\b(percent|percentage|level|left|remaining|charging now|call|open|turn)\b", t) and not re.search(r"\b(specs?|features?)\b", t):
        return None            # about the phone in your hand, not a spec lookup
    bare = False
    if has_brand and not (wants_overview or feat or re.search(r"\b(is|how is|good)\b", t)):
        # just a product name ("iphone 12 pro"): treat it as a phone lookup unless it sounds like another command
        words = t.split()
        if (len(words) <= 6 and BRAND_RE.search(t.replace("+", " plus ")) and re.search(r"\d", t) and
                not re.search(r"\b(open|call|play|send|turn|set|take|go|click|tap|install|search|message|text|whatsapp|record|"
                              r"alarm|timer|remind|battery|volume|brightness|price|cost|buy|cheapest|compare)\b", t)):
            bare = True
    if not has_brand or not (wants_overview or feat or bare or re.search(r"\b(is|how is|good)\b", t)):
        return None
    if re.search(r"\b(price|cost)\b", t) and re.search(r"\b(best|cheapest|buy|lowest|compare)\b", t):
        return None            # shopping, handled by shop.py
    name = re.sub(r"(?i)\b(what('?s| is| are)|tell me|give me|show me|about|the|of|for|in|on|specs?|specifications?|features?|pros and cons|"
                  r"review|details|phone|mobile|smartphone|is|how|good|please|its|camera|battery|display|screen|processor|chipset|ram|storage|"
                  r"weight|price|5g|os|sim|nfc|usb|speakers?|charging|software|sensors?)\b", " ", raw)
    name = re.sub(r"[^\w\s+.-]", " ", name)
    name = re.sub(r"\s+", " ", name).strip()
    if re.search(r"(?i)\bnothing\s+phone", raw) and "phone" not in name.lower():
        name = re.sub(r"(?i)\bnothing\b", "Nothing Phone", name, count=1)
    name = " ".join(w[:1].upper() + w[1:] for w in name.split())
    for bad, good in (("Nazro", "Narzo"), ("Techno", "Tecno"), ("Iphone", "iPhone"), ("Ai+", "AI+"), ("Ai Plus", "AI+")):
        name = re.sub(r"\b" + re.escape(bad) + r"\b" if bad[-1].isalpha() else re.escape(bad), good, name)
    if len(name) < 3:
        return None
    return {"say": "Opening GSMArena in Jerry browser for %s." % name, "ask": False,
            "action": {"kind": "phone_info", "query": name, "feature": feat if not wants_overview or feat else ""}}


def highlight_json(feature=""):
    """Which spec rows to mark with the highlighter: [[section_regex, label_regex], ...]."""
    feats = [feature] if feature in FEATURES else OVERVIEW
    rules = []
    for f in feats:
        for sec, lab in FEATURES[f][1]:
            rules.append([sec, lab])
    return json.dumps(rules)


# ---------------------------------------------------------------- other spec sites (Smartprix, 91mobiles, Beebom) from page text
# (page label regex, section, canonical label). The page text is read as a flat list of cells: a label cell, then its value cell.
_TEXT_LABELS = [
    (r"screen size|display size|size \(inches?\)|screen size \(inches?\)", "Display", "Size"),
    (r"display type|screen type|panel type|display technology|type of display", "Display", "Type"),
    (r"resolution|screen resolution|display resolution", "Display", "Resolution"),
    (r"refresh rate|screen refresh rate|display refresh rate", "Display", "Refresh rate"),
    (r"screen protection|display protection|protection|screen guard", "Display", "Protection"),
    (r"chipset|processor|processor name|soc|processor type|chipset name", "Platform", "Chipset"),
    (r"cpu|processor cores?|cpu cores?|core|clock speed", "Platform", "CPU"),
    (r"gpu|graphics|graphics processor", "Platform", "GPU"),
    (r"operating system|os|os version|android version|os version name", "Platform", "OS"),
    (r"ram|ram size|memory \(ram\)", "_ram", ""),
    (r"internal storage|storage|rom|internal memory|storage capacity|inbuilt storage", "_rom", ""),
    (r"expandable memory|memory card|memory card slot|card slot|expandable storage|microsd|external memory", "Memory", "Card slot"),
    (r"rear camera|primary camera|main camera|back camera|rear camera setup|primary camera setup", "Main Camera", "Camera"),
    (r"front camera|selfie camera|secondary camera|front camera setup|selfie camera setup", "Selfie camera", "Camera"),
    (r"battery capacity|battery|battery size|capacity", "Battery", "Type"),
    (r"charging|fast charging|charger|quick charging|charging speed|fast charge", "Battery", "Charging"),
    (r"dimensions|dimension|size & weight", "Body", "Dimensions"),
    (r"weight|weight \(g\)|phone weight", "Body", "Weight"),
    (r"build material|build|body material|water resistant|ip rating|dust resistant|water & dust resistance", "Body", "Build"),
    (r"sim|sim slots?|sim type|sim card|sim configuration", "Body", "SIM"),
    (r"network|network type|network support|supported networks|technology", "Network", "Technology"),
    (r"5g bands?|5g band|5g network|5g bands supported", "Network", "5G bands"),
    (r"wi-?fi|wlan|wi-?fi version", "Comms", "WLAN"),
    (r"bluetooth|bluetooth version", "Comms", "Bluetooth"),
    (r"nfc", "Comms", "NFC"),
    (r"usb|usb connectivity|usb type|usb port", "Comms", "USB"),
    (r"gps|navigation|positioning", "Comms", "Positioning"),
    (r"3\.5mm headphone jack|headphone jack|audio jack|3\.5 mm jack", "Sound", "3.5mm jack"),
    (r"loudspeaker|speakers?|stereo speakers?", "Sound", "Loudspeaker"),
    (r"sensors?|sensor", "Features", "Sensors"),
    (r"price|starting price|price in india", "Misc", "Price"),
    (r"launch date|launched|announced|release date|launch|availability", "Launch", "Announced"),
]
_TEXT_RX = [(re.compile(r"(?:%s)" % p, re.I), sec, lab) for p, sec, lab in _TEXT_LABELS]


def _label_of(cell):
    low = re.sub(r"\s+", " ", cell.strip().lower().rstrip(":")).strip()
    if not low or len(low) > 40:
        return None
    for rx, sec, lab in _TEXT_RX:
        if rx.fullmatch(low):
            return sec, lab
    return None


def parse_text(text):
    """{'title', 'rows', 'full': False} from a page's visible text: the first line is the page title, the rest is read as label/value cells."""
    lines = [re.sub(r"\s+", " ", x).strip() for x in (text or "").replace("\r", "").split("\n")]
    lines = [x for x in lines if x]
    title = lines[0] if lines else ""
    title = re.split(r"\s+[-|\u2013\u2014]\s+|\s*\|\s*", title)[0]
    title = re.sub(r"(?i)\b(full )?(specifications?|specs|price in india|price|features)\b.*$", "", title).strip(" :-")
    cells = []
    for ln in lines[1:]:
        for c in ln.split("\t"):
            c = c.strip()
            if not c:
                continue
            m = re.match(r"^([A-Za-z0-9 &./()+-]{2,34}):\s+(.+)$", c)      # "Label: value" in one cell
            if m and _label_of(m.group(1)):
                cells.extend([m.group(1), m.group(2)])
            else:
                cells.append(c)
    found, ram, rom = {}, [], []
    for i, c in enumerate(cells[:-1]):
        key = _label_of(c)
        if not key:
            continue
        val = cells[i + 1]
        if _label_of(val) or len(val) > 160 or val.lower() in ("yes", "no", "-") and key[0] not in ("Comms", "Sound"):
            continue
        sec, lab = key
        if sec == "_ram":
            if len(ram) < 2 and val not in ram:
                ram.append(val)
        elif sec == "_rom":
            if len(rom) < 2 and val not in rom:
                rom.append(val)
        elif (sec, lab) not in found:
            found[(sec, lab)] = val
    rows = [(sec, lab, v) for (sec, lab), v in found.items()]
    if ram or rom:
        rows.append(("Memory", "Internal", ", ".join(x for x in (" / ".join(rom), (" / ".join(ram) + " RAM") if ram else "") if x)))
    return {"title": title, "rows": rows, "full": False}


def answer_text(text, feature="", query=""):
    """Same answer as answer_json, from another site's page text (see parse_text)."""
    try:
        sp = parse_text(text)
        if len(sp["rows"]) < 3:
            return "I couldn't read that page."
        if not sp["title"]:
            sp["title"] = query
        _last.update(name=sp["title"], specs=sp)
        warn = mismatch(sp["title"], query)
        if feature and feature in FEATURES:
            return "%s%s. %s" % (warn, sp["title"], feature_text(sp, feature))
        return warn + overview(sp)
    except Exception:
        return "I couldn't read that page."
