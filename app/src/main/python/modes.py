"""Jerry's six filters.  Every command is sorted into one mode; a mode that is switched off says so instead of acting.
1 google_ai   open questions answered only from Google AI Mode
2 navigation  basic: voice + map navigation, Claude/GitHub, TV, alarms, voice lock, library, mark mode, Truecaller bot
3 air_hand    hand control, also while YouTube or another player is running
4 job_hunt    Gmail address scan, Naukri/LinkedIn/Indeed/Apna job hunt, resume editor
5 learning    what Jerry could not answer or do is saved with a number; used for training later
6 automation  movie download through the Telegram bot
"""
import json
import re
import time

NAMES = {"google_ai": "Google AI mode", "navigation": "Basic navigation", "air_hand": "Air hand mode", "job_hunt": "Job hunt mode",
         "learning": "My learning mode", "automation": "Automation mode"}
_ON = {k: True for k in NAMES}
_PATH = [None]

KIND = {}
for _k in ("ai_mode", "chat_show", "chat_close", "chat_history"): KIND[_k] = "google_ai"
for _k in ("airhand",): KIND[_k] = "air_hand"
for _k in ("gmail_job", "job_hunt", "resume", "news", "job_log"): KIND[_k] = "job_hunt"
for _k in ("learn", "teach", "phrase", "flow_record", "flow_step", "zoom_text"): KIND[_k] = "learning"
for _k in ("insta", "ig_stop", "ig_log", "ig_clear", "ig_nonfollow"): KIND[_k] = "navigation"
for _k in ("tg_movie", "tg_choice"): KIND[_k] = "automation"


def init(path):
    _PATH[0] = path


def set_modes(js):
    try:
        d = json.loads(js)
        for k in NAMES:
            if k in d: _ON[k] = bool(d[k])
    except Exception:
        pass
    return "ok"


def enabled(mode): return _ON.get(mode, True)


def mode_of(resp):
    """resp is Brain's JSON result.  Returns a mode name, or None for plain speech."""
    try:
        d = json.loads(resp) if isinstance(resp, str) else resp
    except Exception:
        return None
    a = d.get("action")
    if not a:
        return "navigation" if d.get("type") in ("execute", "screen") else None
    k = a.get("kind", "")
    if k == "open_url" and a.get("site") in ("Naukri", "LinkedIn", "Indeed", "Apna"): return "job_hunt"
    if k == "chat_show" and not a.get("question"): return "navigation"
    return KIND.get(k, "navigation")


def gate(resp):
    m = mode_of(resp)
    if m and not enabled(m):
        return json.dumps({"type": "say", "say": "%s is switched off. Turn it on in Jerry's settings, under Modes." % NAMES[m], "lang": "en"})
    return resp


# ------------------------------------------------------------------ My learning mode
def _load():
    try:
        with open(_PATH[0], "r", encoding="utf-8") as f: return json.load(f)
    except Exception:
        return {"items": []}


def _save(d):
    if not _PATH[0]: return
    try:
        with open(_PATH[0], "w", encoding="utf-8") as f: json.dump(d, f, ensure_ascii=False)
        with open(_PATH[0] + "l", "w", encoding="utf-8") as f:                      # JSONL beside it, one line per item, for training
            for it in d["items"]: f.write(json.dumps(it, ensure_ascii=False) + "\n")
    except Exception:
        pass


def save(text, lang="en", via="unknown"):
    """Save something Jerry could not answer or do.  Returns its number (the same text twice keeps one number)."""
    if not enabled("learning") or not _PATH[0]: return 0
    t = " ".join((text or "").split())
    if not t: return 0
    d = _load()
    for it in d["items"]:
        if it["q"].lower() == t.lower():
            it["count"] = it.get("count", 1) + 1
            _save(d); return it["n"]
    n = (d["items"][-1]["n"] + 1) if d["items"] else 1
    d["items"].append({"n": n, "q": t, "lang": lang, "via": via, "t": time.strftime("%Y-%m-%d %H:%M"), "count": 1, "a": ""})
    _save(d)
    return n


def teach_answer(n, answer):
    d = _load()
    for it in d["items"]:
        if it["n"] == n: it["a"] = answer; _save(d); return True
    return False


def parse(raw):
    t = " ".join(raw.lower().replace("?", " ").split())
    if not re.search(r"\b(?:learning|learn list|things you (?:don't|do not) know|unknown questions)\b", t): return None
    m = re.search(r"\b(?:item|number|no)\s*(\d+)\b", t)
    if m: return {"op": "item", "n": int(m.group(1))}
    if re.search(r"\b(?:clear|delete|empty)\b", t): return {"op": "clear"}
    if re.search(r"\b(?:how many|count)\b", t): return {"op": "count"}
    if re.search(r"\b(?:show|read|list|open|what)\b", t): return {"op": "list"}
    return None


def handle(raw):
    a = parse(raw)
    if not a: return None
    d = _load(); items = d["items"]
    if a["op"] == "clear":
        d["items"] = []; _save(d); return "Cleared My learning."
    if a["op"] == "count":
        return "%d item%s saved in My learning." % (len(items), "" if len(items) == 1 else "s")
    if a["op"] == "item":
        for it in items:
            if it["n"] == a["n"]:
                return "Item %d: %s%s" % (it["n"], it["q"], (". Answer: " + it["a"]) if it.get("a") else ". No answer yet.")
        return "There is no item %d." % a["n"]
    if not items: return "My learning is empty."
    last = items[-5:]
    return "%d saved. The latest: %s." % (len(items), "; ".join("%d, %s" % (i["n"], i["q"]) for i in last))


# ------------------------------------------------------------------ dump unlearned commands to the Claude app
_DUMP = re.compile(r"(?i)\b(?:send|dump|give|share|post|ask|upload|forward)\b.*\b(?:unlearn\w*|unclear|not learned|unknown|learning|my learning|pending)\b.*\bclaude\b|"
                   r"\bclaude\b.*\b(?:solve|fix|find solutions?|answer)\b.*\b(?:learning|unlearn\w*|unclear|unknown)\b")


def claude_dump(raw, redo=False):
    """-> {"say","action"} that types the not-yet-sent, unanswered My learning items into the Claude app, or None."""
    if not _DUMP.search(raw or ""): return None
    d = _load()
    redo = redo or bool(re.search(r"\b(?:all|again|everything)\b", raw.lower()))
    todo = [it for it in d["items"] if not it.get("a") and (redo or not it.get("sent"))]
    if not todo:
        return {"say": "Nothing new to send. Everything in My learning is already with Claude or answered."}
    todo = todo[-40:]
    lines = []
    for it in todo:
        lines.append("%d) \"%s\"%s" % (it["n"], it["q"], (" (said %d times)" % it["count"]) if it.get("count", 1) > 1 else ""))
    text = ("Jerry Android assistant: Jerry could not understand or do these spoken commands. For each one say what it should do and give "
            "the exact code to add (python/brain.py and Kotlin) so Jerry handles it. " + "  ".join(lines))[:3500]
    stamp = time.strftime("%Y-%m-%d %H:%M")
    for it in todo: it["sent"] = stamp
    _save(d)
    return {"say": "Sending %d unlearned command%s to Claude." % (len(todo), "" if len(todo) == 1 else "s"),
            "action": {"kind": "claude_type", "text": text, "fail_say": "I couldn't type in Claude."}}


# ------------------------------------------------------------------ live ears: commands safe to start before you finish the sentence
_SAFE = re.compile(r"^(?:jerry[, ]+)?(?:scroll (?:down|up)|go back|back|go home|home|stop|next|previous|volume (?:up|down)|mute|unmute|pause|play|resume|"
                   r"turn (?:on|off) (?:the )?(?:torch|flashlight|wifi|bluetooth)|switch (?:on|off) (?:the )?(?:torch|flashlight))$")
_NEVER = re.compile(r"\b(?:send|call|message|text|mail|email|pay|transfer|delete|remove|uninstall|install|buy|order|post|apply|submit|forget|clear|reset)\b")


def early_ok(text):
    t = " ".join((text or "").lower().replace(",", " ").split())
    if not t or len(t.split()) > 6 or _NEVER.search(t):
        return False
    m = re.match(r"^(?:jerry[, ]+)?open ([a-z0-9 ]{2,24})$", t)
    if m:
        # a half-heard name ("open you" while you are still saying "open youtube") must not open anything:
        # commit early only when the words are exactly an installed app and no longer app name starts with them
        try:
            import brain
            want = m.group(1).replace(" ", "")
            labels = [str(a.get("label", "")).lower().replace(" ", "") for a in brain._ctx.get("apps", [])]
            return want in labels and not any(l != want and l.startswith(want) for l in labels)
        except Exception:
            return False
    if _SAFE.match(t):
        return True
    try:
        import tvremote
        a = tvremote.parse(t)
        return bool(a) and a.get("kind") == "tv" and a.get("key") not in ("power",)
    except Exception:
        return False
