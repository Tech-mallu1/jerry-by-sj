# -*- coding: utf-8 -*-
"""Jerry's mind: a 5-layer brain for driving phone apps.

  1. Sensory   perceive()      turns the accessibility tree into "which app, which screen, what can I press".
  2. World     PROFILES        what each app looks like: its tabs, buttons, search box, and what a press should lead to.
  3. Planner   plan_for()      turns a goal ("search lo-fi in Instagram") into steps, with fallbacks per step.
  4. Policy    (Kotlin)       PlanRunner executes each step: click by label / id, type, scroll, back, tap a result.
  5. Reflex    (Kotlin+here)  always-on rules: "stop" cancels a plan, a failed step is reported by name, messages and
                              emails are confirmed, video keeps playing.

It is rule-based. It does not learn by itself: the "training" is the app knowledge in PROFILES. App screens change
between versions, so every step carries several label alternatives and a fallback.
"""
import re

# ------------------------------------------------------------------ the world model: what each app looks like
# tabs:  name -> [labels]            (press one of the labels)
#        name -> {"via": [labels], "labels": [labels]}   (press the menu first, then the item)
# ops:   op -> [labels]              (buttons that do the thing on the current screen)
# verify: op -> [words that appear on screen once it worked]
PROFILES = {
    "youtube": dict(
        name="YouTube", names=["youtube", "you tube", "യൂട്യൂബ്", "meow ultimate", "meow"],
        pkgs=["com.google.android.youtube"], pkg_has=["meow"],
        search=["Search"], web=False,
        tabs={"home": ["Home"], "shorts": ["Shorts"], "subscriptions": ["Subscriptions"],
              "library": ["Library", "You"], "you": ["You", "Library"], "create": ["Create"],
              "history": {"via": ["Library", "You"], "labels": ["History"]},
              "downloads": {"direct": ["Downloads"], "via": ["Library", "You"], "labels": ["Downloads"]},
              "trending": ["Explore", "Trending"], "explore": ["Explore"]},
        ops={"like": ["Like this video", "like"], "dislike": ["Dislike this video", "dislike"],
             "subscribe": ["Subscribe", "സബ്സ്ക്രൈബ്"], "comment": ["Comments", "Comment", "Add a comment"],
             "share": ["Share"], "save": ["Save", "Save to playlist"], "download": ["Download"],
             "fullscreen": ["Enter fullscreen", "Fullscreen"], "captions": ["Captions", "Subtitles"],
             "minimize": ["Minimize"], "next": ["Next video", "Next"], "remix": ["Remix"]},
        verify={"like": ["liked", "unlike", "remove like"], "subscribe": ["subscribed", "unsubscribe"]},
        screens={"watch": ["pause video", "play video", "minimize", "enter fullscreen", "captions"],
                 "shorts": ["like this video", "dislike this video", "remix", "sound"],
                 "feed": ["go to channel", "views"]},
    ),
    "whatsapp": dict(
        name="WhatsApp", names=["whatsapp", "whats app", "വാട്സ്ആപ്പ്", "വാട്സ്ആപ്പ്", "വാട്ട്സ്ആപ്പ്"],
        pkgs=["com.whatsapp", "com.whatsapp.w4b"], pkg_has=[],
        search=["Search"], web=False,
        tabs={"chats": ["Chats"], "updates": ["Updates", "Status"], "status": ["Updates", "Status"],
              "communities": ["Communities"], "calls": ["Calls"],
              "new chat": ["New chat", "id:fab"],
              "settings": {"via": ["More options"], "labels": ["Settings"]},
              "starred": {"via": ["More options"], "labels": ["Starred messages", "Starred"]}},
        ops={"call": ["Voice call", "Audio call"], "video call": ["Video call"], "attach": ["Attach"],
             "camera": ["Camera"], "mic": ["Voice message", "Voice"], "send": ["Send"]},
        verify={},
        screens={"chats": ["chats", "updates", "communities", "calls"], "chat": ["type a message", "message"]},
    ),
    "telegramx": dict(
        name="Telegram X", names=["telegram x", "telegramx", "telegram", "ടെലിഗ്രാം"],
        pkgs=["org.thunderdog.challegram", "org.telegram.messenger", "org.telegram.messenger.web"], pkg_has=[],
        search=["Search"], web=False,
        tabs={"new message": ["New message", "Compose", "New chat"], "compose": ["New message", "Compose"],
              "contacts": ["Contacts"], "saved messages": ["Saved Messages", "Saved messages"],
              "settings": ["Settings"], "calls": ["Calls"]},
        ops={"call": ["Call", "Voice call"], "video call": ["Video call"], "attach": ["Attach"],
             "send": ["Send"], "mute": ["Mute"]},
        verify={}, screens={},
    ),
    "chrome": dict(
        name="Chrome", names=["chrome", "ക്രോം", "browser"],
        pkgs=["com.android.chrome", "com.chrome.beta", "com.brave.browser"], pkg_has=[],
        search=["Search or type web address", "id:url_bar", "id:search_box_text", "Search"], web=True,
        tabs={"new tab": {"via": ["More options", "Customize and control Google Chrome"], "labels": ["New tab"]},
              "incognito": {"via": ["More options", "Customize and control Google Chrome"],
                            "labels": ["New Incognito tab", "New incognito tab"]},
              "bookmarks": {"via": ["More options", "Customize and control Google Chrome"], "labels": ["Bookmarks"]},
              "history": {"via": ["More options", "Customize and control Google Chrome"], "labels": ["History"]},
              "downloads": {"direct": ["Downloads"], "via": ["More options", "Customize and control Google Chrome"],
                            "labels": ["Downloads"]},
              "tabs": ["Switch or close tabs", "tab switcher", "id:tab_switcher_button"],
              "refresh": ["Refresh", "Reload"], "reload": ["Refresh", "Reload"],
              "home": ["Home"]},
        ops={"save": ["Bookmark", "Add bookmark", "Bookmark this page"], "share": ["Share"],
             "download": ["Download"], "refresh": ["Refresh", "Reload"], "reload": ["Refresh", "Reload"],
             "close": ["Close tab", "Close"]},
        verify={}, screens={},
    ),
    "browser": dict(
        name="Browser", names=["meow browser", "firefox", "brave", "edge", "opera", "samsung internet", "web browser",
                               "browser"],
        pkgs=["org.mozilla.firefox", "org.mozilla.firefox_beta", "com.brave.browser", "com.microsoft.emmx",
              "com.opera.browser", "com.opera.mini.native", "com.sec.android.app.sbrowser", "com.duckduckgo.mobile.android",
              "com.mi.globalbrowser"], pkg_has=["browser"],
        search=["Search or type web address", "Search or type URL", "id:url_bar", "Search"], web=True,
        tabs={"downloads": {"direct": ["Downloads"], "via": ["More options", "Menu", "Open menu", "Settings and more",
                                                             "Tools"], "labels": ["Downloads"]},
              "bookmarks": {"via": ["More options", "Menu", "Open menu", "Settings and more"], "labels": ["Bookmarks"]},
              "history": {"via": ["More options", "Menu", "Open menu", "Settings and more"], "labels": ["History"]},
              "new tab": {"via": ["More options", "Menu", "Open menu", "Settings and more"], "labels": ["New tab"]},
              "incognito": {"via": ["More options", "Menu", "Open menu", "Settings and more"],
                            "labels": ["New private tab", "New Incognito tab", "Private tab", "New private window"]},
              "tabs": ["Tabs", "Switch or close tabs", "Show tabs"], "refresh": ["Refresh", "Reload"]},
        ops={"save": ["Bookmark", "Add bookmark"], "share": ["Share"], "download": ["Download"],
             "refresh": ["Refresh", "Reload"]},
        verify={}, screens={},
    ),
    "google": dict(
        name="Google", names=["google app", "google search app", "google"],
        pkgs=["com.google.android.googlequicksearchbox"], pkg_has=[],
        search=["Search", "id:search_box", "Search or type URL"], web=False,
        tabs={"lens": ["Search with your camera", "Google Lens", "Lens"],
              "voice": ["Search by voice", "Voice search"], "discover": ["Discover", "Home"],
              "saved": ["Saved", "Collections"], "history": {"via": ["Profile", "Account"], "labels": ["Search history"]}},
        ops={"share": ["Share"], "save": ["Save"]}, verify={}, screens={},
    ),
    "gmail": dict(
        name="Gmail", names=["gmail", "ജിമെയിൽ"],
        pkgs=["com.google.android.gm"], pkg_has=[],
        search=["Search in mail", "Search"], web=False,
        tabs={"inbox": ["Inbox", "Mail"], "mail": ["Mail"], "chat": ["Chat"], "spaces": ["Spaces"],
              "meet": ["Meet"], "compose": ["Compose"], "sent": {"via": ["Open navigation drawer"], "labels": ["Sent"]},
              "drafts": {"via": ["Open navigation drawer"], "labels": ["Drafts"]},
              "starred": {"via": ["Open navigation drawer"], "labels": ["Starred"]},
              "spam": {"via": ["Open navigation drawer"], "labels": ["Spam"]},
              "trash": {"via": ["Open navigation drawer"], "labels": ["Trash", "Bin"]}},
        ops={"archive": ["Archive"], "delete": ["Delete"], "reply": ["Reply"], "forward": ["Forward"],
             "star": ["Star", "Add star"], "mark read": ["Mark as read"], "refresh": ["Refresh"]},
        verify={}, screens={},
    ),
    "camera": dict(
        name="Camera", names=["camera app"],
        pkgs=["com.android.camera"],
        pkg_has=[], search=[], web=False, tabs={}, ops={}, verify={}, screens={},
    ),
    "hotstar": dict(
        name="JioHotstar", names=["jiohotstar", "jio hotstar", "hotstar", "disney hotstar", "ഹോട്ട്സ്റ്റാർ"],
        pkgs=["in.startv.hotstar", "in.startv.hotstar.dplus", "com.jio.jiohotstar"], pkg_has=["hotstar"],
        search=["Search", "id:search"], web=False,
        tabs={"home": ["Home"], "sports": ["Sports"], "movies": ["Movies"], "tv": ["TV", "Shows"],
              "shows": ["Shows", "TV"], "search": ["Search"], "downloads": ["Downloads"],
              "my space": ["My Space", "Profile"], "profile": ["My Space", "Profile"], "live": ["Live"]},
        ops={"play": ["Play", "Resume", "Watch now"], "pause": ["Pause"], "forward": ["Forward 10", "Skip forward"],
             "rewind": ["Rewind 10", "Skip back", "Backward 10"], "next": ["Next episode", "Next"],
             "subtitles": ["Audio & Subtitles", "Subtitles", "Audio and subtitles"],
             "download": ["Download"], "watchlist": ["Watchlist", "Add to watchlist"], "share": ["Share"]},
        verify={}, screens={},
    ),
    "playstore": dict(
        name="Play Store", names=["play store", "playstore", "google play", "പ്ലേ സ്റ്റോർ"],
        pkgs=["com.android.vending"], pkg_has=[],
        search=["Search Google Play", "Search", "id:search"], web=False,
        tabs={"apps": ["Apps"], "games": ["Games"], "search": ["Search"], "books": ["Books"],
              "updates": {"via": ["Profile", "Account", "Signed in as"], "labels": ["Manage apps & device",
                                                                                   "Manage apps and device"]},
              "my apps": {"via": ["Profile", "Account", "Signed in as"], "labels": ["Manage apps & device",
                                                                                    "Manage apps and device"]}},
        ops={"install": ["Install", "Get"], "open": ["Open"], "update": ["Update", "Update all"],
             "uninstall": ["Uninstall"], "wishlist": ["Add to wishlist"], "update all": ["Update all"]},
        verify={}, screens={},
    ),
    "phone": dict(
        name="Phone", names=["phone app", "dialer", "dialler", "google phone app", "google phone", "call app"],
        pkgs=["com.google.android.dialer", "com.android.dialer", "com.samsung.android.dialer", "com.android.contacts"],
        pkg_has=["dialer"], search=["Search contacts & places", "Search contacts", "Search"], web=False,
        tabs={"keypad": ["Key pad", "Keypad", "Dial pad", "Dialpad"], "dialpad": ["Key pad", "Keypad", "Dial pad", "Dialpad"],
              "recents": ["Recents", "Recent", "Call log"], "contacts": ["Contacts"],
              "favourites": ["Favorites", "Favourites"], "favorites": ["Favorites", "Favourites"],
              "voicemail": ["Voicemail"], "settings": {"via": ["More options"], "labels": ["Settings"]},
              "call history": {"via": ["More options"], "labels": ["Call history"]}},
        ops={"call": ["Call", "Dial", "id:dialpad_voice_call_button"], "end call": ["End call", "End"],
             "speaker": ["Speaker"], "mute": ["Mute"], "hold": ["Hold"], "keypad": ["Keypad", "Key pad"]},
        verify={}, screens={},
    ),
    "linkedin": dict(
        name="LinkedIn", names=["linkedin", "linked in", "ലിങ്ക്ഡ്ഇൻ"],
        pkgs=["com.linkedin.android"], pkg_has=["linkedin"],
        search=["Search"], web=False,
        tabs={"home": ["Home"], "my network": ["My Network", "Network"], "network": ["My Network", "Network"],
              "post": ["Post"], "notifications": ["Notifications"], "jobs": ["Jobs"],
              "messages": ["Messaging", "Messages"], "profile": ["Me", "View profile", "Profile"]},
        ops={"like": ["Like", "React Like"], "comment": ["Comment"], "repost": ["Repost"], "send": ["Send"],
             "connect": ["Connect"], "follow": ["Follow"], "apply": ["Easy Apply", "Apply"], "save": ["Save"],
             "share": ["Send", "Share"], "message": ["Message"]},
        verify={"like": ["liked", "unlike"], "connect": ["pending"]}, screens={},
    ),
    "instagram": dict(
        name="Instagram", names=["instagram", "insta", "ഇൻസ്റ്റാഗ്രാം"],
        pkgs=["com.instagram.android", "com.instagram.lite"], pkg_has=["instagram"],
        search=["Search and explore", "Search", "id:action_bar_search_edit_text"], web=False,
        tabs={"home": ["Home"], "search": ["Search and explore", "Search"], "explore": ["Search and explore", "Search"],
              "reels": ["Reels"], "shop": ["Shop"], "profile": ["Profile"], "create": ["Create", "New post"],
              "messages": ["Messenger", "Direct", "Message"], "dms": ["Messenger", "Direct", "Message"],
              "notifications": ["Notifications", "Activity"], "activity": ["Notifications", "Activity"],
              "story": ["Your story", "Add to story"]},
        ops={"like": ["Like"], "comment": ["Comment"], "share": ["Send post", "Share", "Send"],
             "save": ["Save", "Add to saved"], "follow": ["Follow"], "repost": ["Repost"],
             "message": ["Message"], "mute": ["Toggle audio", "Mute"]},
        verify={"like": ["liked", "unlike"], "follow": ["following", "requested"]}, screens={},
    ),
    "fblite": dict(
        name="Facebook Lite", names=["fb lite", "facebook lite", "fb", "facebook", "ഫേസ്ബുക്ക്"],
        pkgs=["com.facebook.lite", "com.facebook.katana"], pkg_has=[],
        search=["Search", "Search Facebook"], web=False,
        tabs={"home": ["Home"], "friends": ["Friends"], "watch": ["Watch", "Video"], "videos": ["Watch", "Video"],
              "marketplace": ["Marketplace"], "notifications": ["Notifications"], "menu": ["Menu"],
              "profile": ["Profile", "Your profile"], "messages": ["Messenger", "Messages"], "groups": ["Groups"]},
        ops={"like": ["Like"], "comment": ["Comment"], "share": ["Share"], "follow": ["Follow"],
             "add friend": ["Add Friend", "Add friend"], "save": ["Save"], "message": ["Message"]},
        verify={"like": ["liked", "unlike"]}, screens={},
    ),
    "x": dict(
        name="X", names=["twitter", "x app", "x.com", r"re:\b(?:on|in|open|launch|from|at|to)\s+x\b"],
        pkgs=["com.twitter.android", "com.twitter.android.lite"], pkg_has=["twitter"],
        search=["Search and Explore", "Search", "id:explore_moments"], web=False,
        tabs={"home": ["Home"], "search": ["Search and Explore", "Search"], "explore": ["Search and Explore", "Search"],
              "notifications": ["Notifications"], "messages": ["Messages", "Direct Messages"],
              "communities": ["Communities"], "bookmarks": {"via": ["Show navigation drawer", "Open navigation drawer",
                                                                    "Account menu"], "labels": ["Bookmarks"]},
              "compose": ["New post", "Compose", "Post", "New Tweet", "id:composer_write"],
              "new post": ["New post", "Compose", "Post", "New Tweet"]},
        ops={"like": ["Like"], "repost": ["Repost", "Retweet"], "retweet": ["Repost", "Retweet"],
             "reply": ["Reply"], "comment": ["Reply"], "bookmark": ["Bookmark", "Add to Bookmarks"],
             "save": ["Bookmark", "Add to Bookmarks"], "share": ["Share post", "Share"], "follow": ["Follow"],
             "post": ["Post", "Tweet", "Post all"], "quote": ["Quote"]},
        verify={"like": ["liked", "unlike"], "repost": ["undo repost", "reposted"]}, screens={},
    ),
}

# spoken word -> op name used by the brain (existing + new)
OP_VOCAB = {
    "like": ["like", "heart", "ലൈക്ക്", "ലൈക്"],
    "dislike": ["dislike", "ഡിസ്ലൈക്ക്"],
    "comment": ["comment", "കമന്റ്"],
    "share": ["share", "ഷെയർ"],
    "save": ["save this", "save it", "save post", "save video", "bookmark", "save"],
    "subscribe": ["subscribe", "സബ്സ്ക്രൈബ്"],
    "follow": ["follow", "ഫോളോ"],
    "repost": ["repost", "retweet"],
    "reply": ["reply"],
    "connect": ["connect with", "send connection"],
    "download": ["download this", "download it", "download video", "download"],
    "fullscreen": ["fullscreen", "full screen"],
    "captions": ["captions", "subtitles"],
    "forward": ["forward 10", "skip forward"],
    "rewind": ["rewind", "skip back", "go back 10"],
    "post": ["post it", "publish", "post now"],
    "add friend": ["add friend"],
    "apply": ["easy apply", "apply for this job"],
}
OP_NEG = {
    "like": ["dislike", "unlike", "likes", "liked", "comment"],
    "save": ["saved", "saves"],
    "share": ["shared"],
    "follow": ["following", "followers", "unfollow", "follows"],
    "connect": ["connected", "connections"],
    "download": ["downloads", "downloaded"],
    "comment": ["comments"],
    "reply": ["replies"],
    "repost": ["reposted"],
}

ALL_TAB_WORDS = sorted({t for p in PROFILES.values() for t in p["tabs"]}, key=len, reverse=True)
# tab words that are only ever a tab (never also another command), so they work without naming the app
UNAMBIGUOUS_TABS = {"shorts", "subscriptions", "reels", "marketplace", "my network", "jobs", "communities",
                    "keypad", "dialpad", "recents", "favourites", "favorites", "voicemail", "incognito", "bookmarks",
                    "my space", "watch", "updates", "inbox", "sports", "movies", "explore", "notifications",
                    "saved messages", "downloads", "library", "history", "new tab", "story", "groups"}


# ------------------------------------------------------------------ helpers
def _l(s):
    return (s or "").lower().strip()


def _has_name(t, name):
    if name.startswith("re:"):
        return re.search(name[3:], t) is not None
    if re.search(r"[ഀ-ൿ]", name):
        return name in t
    return re.search(r"(?<![a-z0-9])" + re.escape(name) + r"(?![a-z0-9])", t) is not None


def find_app(t):
    """The app named in what the user said -> (key, profile, matched text) or (None, None, "")."""
    t = _l(t)
    best = (None, None, "", 0)
    for key, p in PROFILES.items():
        for name in p["names"]:
            if _has_name(t, name):
                ln = len(name) if not name.startswith("re:") else 3
                if ln > best[3]:
                    best = (key, p, name, ln)
    return best[0], best[1], best[2]


def key_for_pkg(pkg, label=""):
    pkg = _l(pkg)
    lab = _l(label)
    if "browser" in pkg or "browser" in lab:        # "Meow Browser" must not be taken for "Meow Ultimate"
        for key, p in PROFILES.items():
            if pkg in [x.lower() for x in p["pkgs"]]:
                return key
        return "browser"
    for key, p in PROFILES.items():
        if pkg in [x.lower() for x in p["pkgs"]]:
            return key
    for key, p in PROFILES.items():
        if any(h in pkg for h in p["pkg_has"]):
            return key
    if lab:
        for key, p in PROFILES.items():
            if key in ("camera",):
                continue
            if lab == _l(p["name"]):
                return key
    return None


def resolve_pkg(key, apps):
    """Pick the installed package for this app (first match among the user's apps)."""
    p = PROFILES.get(key)
    if not p:
        return ""
    known = [x.lower() for x in p["pkgs"]]
    for a in apps or []:
        if _l(a.get("pkg")) in known:
            return a["pkg"]
    for a in apps or []:
        if any(h in _l(a.get("pkg")) for h in p["pkg_has"]) and key != "camera":
            return a["pkg"]
    names = [_l(n) for n in p["names"] if not n.startswith("re:")]
    for a in apps or []:
        if _l(a.get("label")) in names or _l(a.get("label")) == _l(p["name"]):
            return a["pkg"]
    return ""


def labels_for(key, op):
    p = PROFILES.get(key or "")
    return list(p["ops"].get(op, [])) if p else []


def tab_entry(key, tab):
    p = PROFILES.get(key or "")
    if not p:
        return None
    tab = _l(tab)
    if tab in p["tabs"]:
        return p["tabs"][tab]
    for name, ent in p["tabs"].items():
        if tab and (tab in name or name in tab) and len(tab) >= 4:
            return ent
    return None


# ------------------------------------------------------------------ layer 1: sensory
def perceive(nodes, pkg="", label="", ctx=""):
    """Reduce the screen to what the planner needs."""
    key = key_for_pkg(pkg, label)
    texts = []
    for n in nodes or []:
        for f in ("t", "d", "lb"):
            v = _l(n.get(f))
            if v:
                texts.append(v)
    screen = ctx or ""
    p = PROFILES.get(key or "")
    if not screen and p:
        best, best_hits = "", 0
        for name, hints in (p.get("screens") or {}).items():
            hits = sum(1 for h in hints if any(h == x or h in x for x in texts))
            if hits > best_hits:
                best, best_hits = name, hits
        screen = best
    clickable = [n for n in nodes or [] if n.get("c")]
    return {"app": key, "app_name": p["name"] if p else "", "screen": screen, "texts": texts,
            "clickable": len(clickable), "editable": any(n.get("e") for n in nodes or [])}


def where_am_i(nodes, pkg, label, ctx, lang):
    pc = perceive(nodes, pkg, label, ctx)
    app = pc["app_name"] or label or ""
    if not app:
        return ("I can't tell which app this is.", "ഇത് ഏത് ആപ്പ് ആണെന്ന് എനിക്ക് മനസ്സിലായില്ല.")
    scr = {"watch": "a video player", "shorts": "Shorts", "feed": "a list of videos", "chats": "the chat list",
           "chat": "a chat"}.get(pc["screen"], "")
    en = "You're in %s%s." % (app, (", on %s" % scr) if scr else "")
    return (en, en)


# ------------------------------------------------------------------ layer 3: planner
def _step(op, **kw):
    d = {"op": op}
    d.update(kw)
    return d


def _tab_steps(key, tab, entry):
    """Steps to reach a tab/menu entry."""
    steps = []
    if isinstance(entry, dict) and entry.get("direct"):
        # the item may already be on screen (a Downloads tab, say): try it first and stop if it works
        steps.append(_step("click", labels=entry["direct"], timeout=2500, optional=True, done_on_success=True))
    if isinstance(entry, dict):
        steps.append(_step("click", labels=entry["via"], timeout=5000, optional=False))
        steps.append(_step("wait", ms=500))
        steps.append(_step("click", labels=entry["labels"], timeout=5000, retry_scroll=True))
    else:
        steps.append(_step("click", labels=entry, timeout=6000))
    return steps


def plan_action(key, pkg, steps, say_en, say_ml, ok_en, ok_ml, fail_en, fail_ml, start=True):
    return {"kind": "plan", "key": key, "pkg": pkg if start else "", "steps": steps, "app": PROFILES[key]["name"] if key in PROFILES else "",
            "say_en": say_en, "say_ml": say_ml, "ok_en": ok_en, "ok_ml": ok_ml, "fail_en": fail_en, "fail_ml": fail_ml}


SEARCH_RE = re.compile(r"(?i)^\s*(?:please\s+)?(?:search|find|look\s*up|look\s*for)\s+(?:for\s+)?(?P<q>.+?)\s+"
                       r"(?:in|on|inside|using|within)\s+(?:the\s+)?(?P<app>.+?)\s*$")
SEARCH_RE2 = re.compile(r"(?i)^\s*(?:please\s+)?(?:search|find)\s+(?:in|on|inside)\s+(?:the\s+)?(?P<app>.+?)\s+(?:for\s+)?(?P<q>.+?)\s*$")
TAB_RE = re.compile(r"(?i)^\s*(?:please\s+)?(?:open|go\s+to|goto|show(?:\s+me)?|switch\s+to|take\s+me\s+to|select|click|tap|press)"
                    r"\s+(?:the\s+|my\s+)?(?P<tab>.+?)(?:\s+(?:tab|page|section|screen|menu))?"
                    r"(?:\s+(?:in|on|inside|of)\s+(?:the\s+)?(?P<app>.+?))?\s*$")
URL_RE = re.compile(r"(?i)^\s*(?:please\s+)?(?:open|go\s+to|visit|browse|load)\s+(?:the\s+)?(?:website\s+|site\s+|url\s+)?"
                    r"(?P<u>(?:https?://)?(?:www\.)?[a-z0-9][a-z0-9\-]*(?:\.[a-z0-9\-]+)*\.(?:com|in|org|net|io|co|app|dev|edu|gov|info|me|tv|ai)(?:/\S*)?)\s*$")
PLAY_RE = re.compile(r"(?i)^\s*(?:please\s+)?(?:play|watch|stream)\s+(?P<q>.+?)\s+(?:in|on|using)\s+(?:the\s+)?(?P<app>.+?)\s*$")
WHERE_RE = re.compile(r"(?i)\b(where am i|which app is this|what app is this|which screen|what screen)\b")


def plan_for(raw, t, lang, apps):
    """Try to understand the sentence as an app goal. Returns an action dict (kind=plan) / ("screen", op, target) / None."""
    raw = (raw or "").strip()
    low = _l(raw)
    if WHERE_RE.search(low):
        return ("screen", "where", "")

    # --- open a website
    m = URL_RE.match(raw)
    if m:
        url = m.group("u")
        if not url.lower().startswith("http"):
            url = "https://" + url
        pkg = resolve_pkg("chrome", apps)
        return {"kind": "plan", "pkg": "", "app": "Chrome", "steps": [_step("url", url=url, pkg=pkg)],
                "say_en": "Opening %s." % m.group("u"), "say_ml": "%s തുറക്കുന്നു." % m.group("u"),
                "ok_en": "", "ok_ml": "", "fail_en": "I couldn't open that website.", "fail_ml": "ആ വെബ്സൈറ്റ് തുറക്കാൻ കഴിഞ്ഞില്ല."}

    # --- search inside an app (YouTube and plain Google keep their own, faster routes)
    for rx in (SEARCH_RE, SEARCH_RE2):
        m = rx.match(raw)
        if not m:
            continue
        key, prof, _ = find_app(m.group("app"))
        if not key or key in ("youtube", "google", "camera"):
            continue
        q = m.group("q").strip(" .,")
        if not q:
            continue
        pkg = resolve_pkg(key, apps)
        if not pkg:
            return {"kind": "say_only", "say_en": "%s isn't installed." % prof["name"], "say_ml": "%s ഇൻസ്റ്റാൾ ചെയ്തിട്ടില്ല." % prof["name"]}
        if key == "chrome":
            url = "https://www.google.com/search?q=" + re.sub(r"\s+", "+", q)
            return {"kind": "plan", "pkg": "", "app": "Chrome", "steps": [_step("url", url=url, pkg=pkg)],
                    "say_en": "Searching %s in Chrome." % q, "say_ml": "ക്രോമിൽ %s തിരയുന്നു." % q,
                    "ok_en": "", "ok_ml": "", "fail_en": "I couldn't search in Chrome.", "fail_ml": "ക്രോമിൽ തിരയാൻ കഴിഞ്ഞില്ല."}
        steps = [_step("open", pkg=pkg), _step("wait", ms=2200),
                 _step("click", labels=prof["search"], timeout=7000, retry_scroll=False),
                 _step("await_edit", timeout=6000), _step("type", text=q), _step("enter"), _step("wait", ms=1500)]
        return plan_action(key, pkg, steps, "Searching %s in %s." % (q, prof["name"]),
                           "%s ൽ %s തിരയുന്നു." % (prof["name"], q), "", "",
                           "I couldn't search in %s." % prof["name"], "%s ൽ തിരയാൻ കഴിഞ്ഞില്ല." % prof["name"], start=False)

    # --- play something in a streaming app that has no YouTube-style cards ("play kalki on hotstar")
    m = PLAY_RE.match(raw)
    if m:
        key, prof, _ = find_app(m.group("app"))
        if key == "hotstar":
            pkg = resolve_pkg(key, apps)
            q = m.group("q").strip(" .,")
            if pkg and q:
                steps = [_step("open", pkg=pkg), _step("wait", ms=2500),
                         _step("click", labels=prof["search"], timeout=7000),
                         _step("await_edit", timeout=6000), _step("type", text=q), _step("enter"),
                         _step("first_result", timeout=10000), _step("wait", ms=2500),
                         _step("click", labels=prof["ops"]["play"], timeout=5000, optional=True)]
                return plan_action(key, pkg, steps, "Playing %s on %s." % (q, prof["name"]),
                                   "%s %s ൽ പ്ലേ ചെയ്യുന്നു." % (q, prof["name"]), "", "",
                                   "I couldn't play %s on %s." % (q, prof["name"]),
                                   "%s പ്ലേ ചെയ്യാൻ കഴിഞ്ഞില്ല." % q, start=False)

    # --- tabs and menus: "open shorts in youtube", "go to reels", "show notifications"
    m = TAB_RE.match(raw)
    if m:
        tab = _l(m.group("tab"))
        app_txt = m.group("app")
        key, prof, _ = find_app(app_txt) if app_txt else (None, None, "")
        if not key:
            # the "tab" may itself contain the app name ("open youtube shorts")
            k2, p2, nm = find_app(tab)
            if k2 and nm:
                rest = tab.replace(nm, " ").strip()
                if rest and (rest in p2["tabs"]):
                    key, prof, tab = k2, p2, rest
        if key:
            ent = tab_entry(key, tab)
            if ent is not None:
                pkg = resolve_pkg(key, apps)
                if not pkg:
                    return {"kind": "say_only", "say_en": "%s isn't installed." % prof["name"],
                            "say_ml": "%s ഇൻസ്റ്റാൾ ചെയ്തിട്ടില്ല." % prof["name"]}
                steps = [_step("open", pkg=pkg), _step("wait", ms=1800)] + _tab_steps(key, tab, ent)
                return plan_action(key, pkg, steps, "Opening %s in %s." % (tab, prof["name"]),
                                   "%s ൽ %s തുറക്കുന്നു." % (prof["name"], tab), "", "",
                                   "I couldn't find %s in %s." % (tab, prof["name"]),
                                   "%s ൽ %s കണ്ടില്ല." % (prof["name"], tab), start=False)
        elif tab in UNAMBIGUOUS_TABS:
            return ("screen", "tab", tab)
    return None


def tab_action_for_screen(key, pkg, tab, lang):
    """The current app is `key`; build the steps for a tab press (used by handle_screen)."""
    ent = tab_entry(key, tab)
    if ent is None:
        return None
    prof = PROFILES[key]
    return plan_action(key, pkg, _tab_steps(key, tab, ent), "", "", "", "",
                       "I couldn't find %s in %s." % (tab, prof["name"]), "%s ൽ %s കണ്ടില്ല." % (prof["name"], tab), start=False)
