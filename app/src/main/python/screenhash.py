"""Screen hashing, state diff and popup-blocker detection for Jerry's plan runner.

Kotlin sends the screen as [{t, d, r, cl, b[l,t,r,b], c, e, v, i}] (see JerryAccessibilityService.snapshot).
  hash64     64-bit structural signature: package + the shape of the screen (ids, kinds, rough places), not the words in it.
  diff       how much of the screen changed between two snapshots, in percent (words and places count).
  blocker    the label of a safe "dismiss" button if a pop-up (ad, "turn on notifications", permission box) is in the way, else "".
"""
import json

_FNV = 0xcbf29ce484222325
_PRIME = 0x100000001b3
_MASK = 0xFFFFFFFFFFFFFFFF

IN_APP = ["not now", "no thanks", "no, thanks", "maybe later", "remind me later", "not interested", "skip for now", "dismiss"]
SYSTEM = IN_APP + ["don't allow", "dont allow", "deny", "cancel", "close", "got it", "ok"]
SYSTEM_PKGS = ("com.google.android.permissioncontroller", "com.android.permissioncontroller", "com.android.packageinstaller",
               "com.google.android.packageinstaller", "com.miui.packageinstaller", "android", "com.google.android.gms")


def _nodes(snap_json):
    try:
        data = json.loads(snap_json) if isinstance(snap_json, str) else snap_json
    except Exception:
        return []
    return [n for n in data if isinstance(n, dict)] if isinstance(data, list) else []


def _bucket(n):
    b = n.get("b")
    if not b or len(b) != 4:
        return ""
    return "%d,%d" % (b[0] // 90, b[1] // 120)


def hash64(snap_json, pkg=""):
    sigs = sorted("%s|%s|%s|%s" % (n.get("r") or "", n.get("cl") or "", int(bool(n.get("e"))), _bucket(n)) for n in _nodes(snap_json))
    h = _FNV
    for ch in (pkg + "\n" + "\n".join(sigs)).encode("utf-8"):
        h = ((h ^ ch) * _PRIME) & _MASK
    return "%016x" % h


def _content_set(snap_json):
    return {"%s|%s|%s|%s" % (n.get("r") or "", (n.get("t") or "")[:60], (n.get("d") or "")[:60], _bucket(n)) for n in _nodes(snap_json)
            if n.get("t") or n.get("d") or n.get("r")}


def diff(a_json, b_json):
    """Percent (0-100) of the screen that is different."""
    a, b = _content_set(a_json), _content_set(b_json)
    if not a and not b:
        return 0.0
    return round(100.0 * (1 - len(a & b) / float(len(a | b))), 1)


def _clean(s):
    return (s or "").strip().lower().replace("’", "'")


def blocker(snap_json, pkg, expected_pkg="", step_labels=None):
    """A safe button to press to get rid of a pop-up, or ''. Never one the step itself wants to press."""
    mine = {_clean(x) for x in (step_labels or [])}
    foreign_system = bool(pkg) and pkg != expected_pkg and pkg in SYSTEM_PKGS
    if pkg and expected_pkg and pkg != expected_pkg and not foreign_system:
        return ""                                     # some other app is in front: not ours to dismiss
    allowed = SYSTEM if foreign_system else IN_APP
    seen = {}
    for n in _nodes(snap_json):
        for key in ("t", "d"):
            v = _clean(n.get(key))
            if v in allowed and v not in mine and v not in seen:
                seen[v] = (n.get("t") or n.get("d")).strip()
    for lab in allowed:                               # best label first
        if lab in seen:
            return seen[lab]
    return ""
