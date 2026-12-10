"""Voice commands for working with the Claude app and the GitHub loop, and reading Claude's "limit reached" message."""
import re

_CLAUDE = r"claude(?:\s+app)?"
_TYPE = re.compile(r"(?is)^\s*(?:please\s+)?(?:type|write|send|say|tell|ask|message)\s+(?:in\s+|to\s+|on\s+|into\s+)?" + _CLAUDE +
                   r"\s*[:,]?\s*(?:that\s+|to\s+)?(?P<q>.+?)\s*$")
_TYPE2 = re.compile(r"(?is)^\s*(?:please\s+)?(?:type|write|send)\s+(?P<q>.+?)\s+(?:in|to|into|on)\s+(?:the\s+)?" + _CLAUDE + r"\s*$")
_LIMIT = re.compile(r"(?i)\b(?:claude\b.*\blimit|limit\b.*\bclaude|(?:continue|resume|say continue|type continue)\b.*\b(?:limit|reset|restor)|"
                    r"wait for (?:the )?(?:claude )?limit)")
_PUSH = re.compile(r"(?i)^\s*(?:please\s+)?(?:push|upload|send|put|deploy)\s+(?:the\s+|my\s+|this\s+)?(?:new\s+|latest\s+)?(?:jerry\s+)?(?:zip|build|update|code|project)"
                   r"(?:\s+file)?(?:\s+(?:to|on|in)\s+github)?\s*$|^\s*push\s+(?:it\s+)?to\s+github\s*$")
_FROM_CLAUDE = re.compile(r"(?i)^\s*(?:please\s+)?(?:update|upgrade|rebuild)\s+jerry\s+(?:from|with|using)\s+claude\s*$|"
                          r"^\s*(?:get|take|download)\s+(?:the\s+)?(?:zip|file)\s+from\s+claude(?:\s+and\s+(?:push|upload|update).*)?$")
_OPEN_PUSH = re.compile(r"(?i)^\s*(?:please\s+)?(?:open|go to|start)\s+claude\s*(?:app)?\s*(?:and|then|,)?\s*(?:upload|push|send|put|take|get)\s+(?:the\s+|my\s+)?(?:latest|last|newest|new)?\s*(?:jerry\s+)?(?:zip|zip file|file|build|update)?"
                        r"(?:\s+(?:from\s+(?:the\s+)?(?:chat|there))?)?(?:\s*(?:to|on|in)\s+github)?\s*$")
_STATUS = re.compile(r"(?i)^\s*(?:check|what(?:'s| is)|how(?:'s| is)|tell me)?\s*(?:the\s+)?(?:github\s+)?build\s*(?:status|progress)?\s*$|^\s*is\s+the\s+build\s+(?:done|ready|finished)\s*$")


def parse(raw, t=""):
    """-> {'say', 'action'} or None"""
    s = re.sub(r"(?i)^(?:(?:hey|ok|okay|eda|edi) )?jerry[ ,]+", "", (raw or "").strip())
    if _STATUS.match(s):
        return {"say": " ", "action": {"kind": "gh_sync", "mode": "status", "fail_say": "I couldn't check the build."}}
    if _FROM_CLAUDE.match(s) or _OPEN_PUSH.match(s):
        return {"say": "Getting the zip from Claude, then pushing it to GitHub.",
                "action": {"kind": "gh_sync", "mode": "claude", "fail_say": "I couldn't start that."}}
    if _PUSH.match(s):
        return {"say": "Pushing the newest zip to GitHub.", "action": {"kind": "gh_sync", "mode": "push", "fail_say": "I couldn't start that."}}
    if _LIMIT.search(s) and not _TYPE.match(s):
        return {"say": "Checking Claude's limit.", "action": {"kind": "claude_limit", "fail_say": "I couldn't read Claude's screen."}}
    m = _TYPE.match(s) or _TYPE2.match(s)
    if m and len(m.group("q").strip()) >= 2:
        q = m.group("q").strip()
        return {"say": "Typing that in Claude.", "action": {"kind": "claude_type", "text": q, "fail_say": "I couldn't type in Claude."}}
    return None


# ---------------------------------------------------------------- the limit message
def _texts(nodes_json):
    import json
    try:
        out = []
        for n in json.loads(nodes_json):
            for k in ("t", "d"):
                v = (n.get(k) or "").strip()
                if v:
                    out.append(v)
        return out
    except Exception:
        return []


def limit_seconds(nodes_json, secs_of_day=0):
    """Seconds until Claude's limit is back, read from the screen text: JSON-free int, or 0 when no limit message is shown.
    Understands 'resets at 4:30 PM', 'resets 4 PM', 'try again in 2 hours 15 minutes', 'in 45 min'. A minute is added for safety."""
    txt = " ".join(_texts(nodes_json)).lower()
    if not re.search(r"limit|usage|reset|too many messages|try again", txt):
        return 0
    rel = re.search(r"\b(?:in|after|within)\s+(?:about\s+|around\s+)?(?:(\d{1,2})\s*(?:hours?|hrs?|h)\b)?[\s,]*(?:and\s+)?(?:(\d{1,3})\s*(?:minutes?|mins?|m)\b)?", txt)
    if rel and (rel.group(1) or rel.group(2)):
        return int(rel.group(1) or 0) * 3600 + int(rel.group(2) or 0) * 60 + 60
    ab = re.search(r"\b(?:reset|resets|resetting|back|available|until|after|at)\s+(?:at\s+)?(?:around\s+)?(\d{1,2})(?::(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)", txt)
    ab = ab or re.search(r"\b(?:reset|resets|resetting|available|until)\s+(?:at\s+)?(\d{1,2}):(\d{2})()", txt)
    if not ab:
        return 0
    h, mi = int(ab.group(1)), int(ab.group(2) or 0)
    ap = (ab.group(3) or "").replace(".", "")
    if ap == "pm" and h < 12:
        h += 12
    if ap == "am" and h == 12:
        h = 0
    if h > 23 or mi > 59:
        return 0
    delta = (h * 3600 + mi * 60) - int(secs_of_day)
    if delta <= 0:
        delta += 86400
    return delta + 60


def send_bounds(nodes_json):
    """The Send button when it has no readable name: a small clickable button at the far right, low on the screen."""
    import json
    try:
        nodes = json.loads(nodes_json)
    except Exception:
        return ""
    sw = max([n["b"][2] for n in nodes if n.get("b")] or [1080])
    sh = max([n["b"][3] for n in nodes if n.get("b")] or [2400])
    best = None
    for n in nodes:
        b = n.get("b")
        if not b or not n.get("c"):
            continue
        w, h = b[2] - b[0], b[3] - b[1]
        label = ((n.get("d") or "") + " " + (n.get("t") or "") + " " + (n.get("r") or "")).lower()
        if "send" in label:
            return json.dumps(b)
        if b[0] > sw * 0.75 and b[1] > sh * 0.55 and 40 <= w <= sw * 0.2 and 40 <= h <= sw * 0.2:
            if best is None or b[1] > best[1]:
                best = b
    return json.dumps(best) if best else ""
