"""Control the TV through the phone's own 'Remote for Android TV' app: "turn on tv", "tv volume up 5", "open youtube on tv"."""
import re

_N = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
      "twice": 2, "thrice": 3, "fifteen": 15, "twenty": 20}
_TV = re.compile(r"\b(?:tv|t v|television|ടിവി)\b", re.I)

# (regex on the sentence, key); first match wins
_KEYS = [
    (r"\b(?:turn|switch|power)\s*(?:on|off)\b|\bpower\b|\bstandby\b|\bshut ?down\b", "power"),
    (r"\bmute\b|\bunmute\b|\bsilence\b", "mute"),
    (r"\b(?:volume|vol|sound)\s*(?:up|increase|higher|louder)\b|\b(?:increase|raise|louder|turn up)\b.*\b(?:volume|vol|sound)\b|\bvolume plus\b|\blouder\b", "vol_up"),
    (r"\b(?:volume|vol|sound)\s*(?:down|decrease|lower|reduce|quieter)\b|\b(?:decrease|lower|reduce|turn down)\b.*\b(?:volume|vol|sound)\b|\bvolume minus\b|\bquieter\b", "vol_down"),
    (r"\b(?:next|up|plus)\s*channel\b|\bchannel\s*(?:up|next|plus)\b", "ch_up"),
    (r"\b(?:previous|prev|down|minus|last)\s*channel\b|\bchannel\s*(?:down|previous|prev|minus)\b", "ch_down"),
    (r"\bguide\b", "guide"),
    (r"\binput\b|\bsource\b|\bhdmi\b", "input"),
    (r"\bsettings?\b", "settings"),
    (r"\bmenu\b", "menu"),
    (r"\bhome\b", "home"),
    (r"\bback\b|\bgo back\b", "back"),
    (r"\b(?:ok|okay|select|enter|confirm)\b", "ok"),
    (r"\bup\b", "up"), (r"\bdown\b", "down"), (r"\bleft\b", "left"), (r"\bright\b", "right"),
    (r"\bplay\b|\bpause\b|\bresume\b|\bstop\b", "play_pause"),
    (r"\bforward\b|\bskip\b|\bfast ?forward\b", "ff"),
    (r"\brewind\b", "rew"),
]
_APPS = {"youtube": "YouTube", "you tube": "YouTube", "netflix": "Netflix", "prime video": "Prime Video", "prime": "Prime Video",
         "amazon prime": "Prime Video", "hotstar": "Hotstar", "disney": "Disney", "jio cinema": "JioCinema", "spotify": "Spotify"}
_SAY = {"power": "Power pressed on the TV.", "mute": "TV mute pressed.", "vol_up": "", "vol_down": "", "play_pause": "Play pause pressed on the TV."}


def parse(raw):
    t = " ".join(raw.lower().replace(",", " ").split())
    if not _TV.search(t):
        return None
    for key, label in _APPS.items():
        if re.search(r"\b(?:open|start|launch|play|put on|go to)\b.*\b" + key + r"\b", t):
            return {"kind": "tv", "key": "app", "app": label, "n": 1}
    n = 1
    explicit = True
    m = re.search(r"\b(\d{1,2})\s*(?:times|steps|notches|level|levels)?\b", t)
    if m and not re.search(r"\bchannel\s*\d", t):
        n = int(m.group(1))
    else:
        for w, v in _N.items():
            if re.search(r"\b" + w + r"\b", t):
                n = v; break
        else:
            explicit = False
    n = max(1, min(n, 30))
    for rx, key in _KEYS:
        if re.search(rx, t):
            if key == "power" and not re.search(r"\b(?:on|off|power|standby|shut)", t):
                continue
            if key in ("vol_up", "vol_down") and not explicit:
                n = 3                                          # "volume up" alone = a few steps
            return {"kind": "tv", "key": key, "app": "", "n": n if key in ("vol_up", "vol_down", "ch_up", "ch_down", "up", "down", "left", "right", "ff", "rew") else 1}
    return None


_CAST = re.compile(r"^(?:please\s+)?(?:jerry\s+)?(?:play|put on|cast|watch|show|stream)\s+(.+?)\s+(?:on|in|to|onto)\s+(?:the\s+|my\s+)?(?:living room\s+)?(?:tv|t v|television)\s*$", re.I)
_CAST2 = re.compile(r"^(?:please\s+)?(?:jerry\s+)?(?:on|in)\s+(?:the\s+|my\s+)?(?:tv|television)\s+(?:play|put on|cast|watch)\s+(.+)$", re.I)


def parse_cast(raw):
    """"play khali bali on tv" -> search it in YouTube and cast it to the TV."""
    t = " ".join(raw.strip().rstrip(".?!").split())
    m = _CAST.match(t) or _CAST2.match(t)
    if not m:
        return None
    q = m.group(1).strip(" ,")
    if not q or q.lower() in _APPS or q.lower() in ("it", "this", "that", "music", "video", "something", "pause", "resume"):
        return None
    q = re.sub(r"^(?:the\s+)?(?:song|video|movie)\s+", "", q, flags=re.I) or q
    return {"kind": "tv_cast", "q": q}
