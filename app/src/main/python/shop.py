"""Price comparison. The phone opens each shop's search page, reads the prices off the screen, and this module ranks them.
It reads the first few results on each page, so check the exact model, seller and delivery before paying."""
import json
import re
import urllib.parse

SITES = {
    "amazon": ("Amazon", "https://www.amazon.in/s?k={q}"),
    "flipkart": ("Flipkart", "https://www.flipkart.com/search?q={q}"),
    "myntra": ("Myntra", "https://www.myntra.com/{qd}"),
    "instamart": ("Swiggy Instamart", "https://www.swiggy.com/instamart/search?custom_back=true&query={q}"),
    "bigbasket": ("BigBasket", "https://www.bigbasket.com/ps/?q={q}"),
    "croma": ("Croma", "https://www.croma.com/searchB?q={q}%3Arelevance&text={q}"),
    "reliance": ("Reliance Digital", "https://www.reliancedigital.in/search?q={q}"),
    "tatacliq": ("Tata CLiQ", "https://www.tatacliq.com/search/?searchCategory=all&text={q}"),
}
ALIASES = {"amazon": "amazon", "flipkart": "flipkart", "myntra": "myntra", "instamart": "instamart", "swiggy": "instamart",
           "bigbasket": "bigbasket", "big basket": "bigbasket", "croma": "croma", "reliance": "reliance", "tata cliq": "tatacliq",
           "tatacliq": "tatacliq"}
FASHION = r"\b(shirt|t-?shirt|jeans|shoes?|sneakers?|kurta|dress|saree|jacket|hoodie|watch|bag|sandals?|trousers?|shorts)\b"
GROCERY = r"\b(milk|rice|atta|oil|sugar|tea|coffee|eggs?|bread|biscuits?|chips|soap|shampoo|detergent|dal|paneer|butter|curd|vegetables?|fruits?)\b"


def pick_sites(t):
    named = [v for k, v in ALIASES.items() if k in t]
    if named:
        return list(dict.fromkeys(named))
    if re.search(GROCERY, t):
        return ["instamart", "bigbasket", "amazon"]
    if re.search(FASHION, t):
        return ["myntra", "amazon", "flipkart"]
    return ["amazon", "flipkart", "croma", "reliance"]


def url_for(site, query):
    q = urllib.parse.quote_plus(query)
    qd = re.sub(r"[^a-z0-9]+", "-", query.lower()).strip("-")
    return SITES[site][1].format(q=q, qd=qd)


def parse(raw, t):
    m = re.search(r"\b(?:best|lowest|cheapest|compare)\s+(?:price|prices|deal|deals)?\s*(?:for|of|on)?\s*(.+)$", t) or \
        re.search(r"\b(?:price|cost)\s+(?:of|for)\s+(.+)$", t) or re.search(r"\bfind\s+(?:me\s+)?(?:the\s+)?(?:best|cheapest)\s+(.+)$", t) or \
        re.search(r"\bwhere (?:can i )?(?:buy|get)\s+(.+?)\s+(?:cheap|cheapest|for less)", t)
    if not m or not re.search(r"\b(price|prices|cheap|cheapest|best deal|deal|deals|lowest|compare|cost)\b", t):
        return None
    q = m.group(1)
    q = re.sub(r"\b(on|at|from|in)\s+(amazon|flipkart|myntra|instamart|swiggy|bigbasket|croma|reliance|tata cliq|tatacliq)(\s+and\s+\w+)*", " ", q)
    q = re.sub(r"\b(price|prices|best|cheapest|lowest|the|online|please|deal|deals|for|of)\b", " ", q)
    q = re.sub(r"\s+", " ", q).strip()
    if len(q) < 2:
        return None
    sites = pick_sites(t)
    names = ", ".join(SITES[s][0] for s in sites)
    return {"say": "Checking %s for %s. Watch it in Jerry browser; it takes about a minute. I will mark the cheapest price." % (names, q), "ask": False,
            "action": {"kind": "shop", "query": q, "sites": sites,
                       "urls": {s: url_for(s, q) for s in sites}}}


# -------- reading a results screen
_PRICE = re.compile(r"(?:₹|Rs\.?|INR)\s?([\d,]+(?:\.\d{1,2})?)")
_SKIP = re.compile(r"(?i)\b(emi|/month|per month|cashback|off on|save|coupon|delivery|shipping|free|bank|offer|ratings?|reviews?|sponsored|ad)\b")


def _toks(q):
    return [w for w in re.findall(r"[a-z0-9+]+", q.lower()) if w not in ("the", "for", "and", "with", "a", "of")]


VARIANTS = {"pro", "max", "plus", "ultra", "lite", "mini", "fe", "neo", "se", "air", "prime", "turbo", "gt", "fold", "flip"}


def title_matches(title, query):
    """True only if title is the asked model: every query word present and no extra
    variant word (pro/max/plus/ultra...) that the query did not ask for."""
    low = re.sub(r"[^a-z0-9+ ]", " ", title.lower().replace("+", " plus "))
    q = re.sub(r"[^a-z0-9+ ]", " ", query.lower().replace("+", " plus "))
    qt, tt = q.split(), low.split()
    if not qt:
        return False
    for w in qt:
        if w not in tt:
            return False
    # token window: find the query's first word in the title and read what follows
    try:
        i = tt.index(qt[0])
    except ValueError:
        return True
    tail = tt[i + len(qt): i + len(qt) + 2]
    for w in tail:
        if w in VARIANTS and w not in qt:
            return False
        if w in ("(", ")"):
            break
        if w in VARIANTS:
            continue
        break
    return True


def parse_screen(lines, query, site):
    """[{'title','price'}] for results on the screen that match the query."""
    out, last_title = [], ""
    toks = _toks(query)
    for ln in lines:
        s = ln.strip()
        if not s:
            continue
        m = _PRICE.search(s)
        if m and not _SKIP.search(s.replace(m.group(0), "")) or (m and len(s) < 40):
            try:
                price = float(m.group(1).replace(",", ""))
            except ValueError:
                continue
            if price >= 10 and last_title:
                out.append({"title": last_title, "price": price})
                last_title = ""
        elif len(s) >= 12 and not _PRICE.search(s):
            last_title = s[:140]
    # keep only titles that really match what was asked (same variant, not a sibling model)
    good = [r for r in out if title_matches(r["title"], query)]
    seen, res = set(), []
    for r in good:
        k = (r["title"][:40], r["price"])
        if k not in seen:
            seen.add(k)
            res.append(r)
    return res[:5]


def parse_screen_json(lines_json, query, site):
    try:
        return json.dumps(parse_screen(json.loads(lines_json), query, site))
    except Exception:
        return "[]"


def _inr(x):
    return "{:,.0f}".format(x)


def summary(results, query):
    """results: {site: [{'title','price'}]}"""
    best = []
    for site, items in results.items():
        if items:
            it = min(items, key=lambda r: r["price"])
            best.append((it["price"], SITES.get(site, (site,))[0], it["title"]))
    if not best:
        return "I couldn't read matching prices for %s. The shop apps may need to be opened once, or they showed a login or captcha page." % query
    best.sort()
    top = best[0]
    s = "Lowest for %s: %s rupees on %s (%s)." % (query, _inr(top[0]), top[1], top[2][:60])
    if len(best) > 1:
        s += " Others: " + "; ".join("%s %s rupees" % (n, _inr(p)) for p, n, _ in best[1:]) + "."
    s += " This is the first matching result on each page, so check the exact model, seller and delivery before buying."
    return s


def summary_json(results_json, query):
    try:
        return summary(json.loads(results_json), query)
    except Exception:
        return "I couldn't compare the prices."


def lines(results, sites=None):
    """One display line per shop: price + title, or 'no exact match'."""
    out = []
    for site in (sites or list(results.keys())):
        name = SITES.get(site, (site,))[0]
        items = results.get(site) or []
        if items:
            it = min(items, key=lambda r: r["price"])
            out.append("%s: \u20b9%s  %s" % (name, _inr(it["price"]), it["title"][:48]))
        else:
            out.append("%s: no exact match" % name)
    return out


def lines_json(results_json, sites_json="[]"):
    try:
        return json.dumps(lines(json.loads(results_json), json.loads(sites_json) or None))
    except Exception:
        return "[]"


def best_json(results_json):
    """{'site','price'} of the cheapest matching result across shops, or {}."""
    try:
        res = json.loads(results_json)
        best = None
        for site, items in res.items():
            for it in items:
                if best is None or it["price"] < best["price"]:
                    best = {"site": site, "price": it["price"], "title": it["title"]}
        return json.dumps(best or {})
    except Exception:
        return "{}"
