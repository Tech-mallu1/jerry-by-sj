# -*- coding: utf-8 -*-
"""Jerry's own memory: what it learns from using the phone, saved in one small JSON file on the phone.

Nothing leaves the device and no AI service is used. Jerry learns by:
  * watching which buttons each app really has (observe) and which ones worked (aliases),
  * fixing itself when a button is renamed (heal): it picks the closest visible button and remembers it,
  * asking you when it doesn't understand a phrase, then remembering what you meant (phrases),
  * connecting things you do together: who you message on which app, which apps you use when (links, habits).
"""
import difflib
import json
import os
import re
import time

_db = {}
_path = ""
MAX_LABELS = 150


def _fresh():
    return {"labels": {}, "aliases": {}, "phrases": {}, "links": {}, "habits": {}, "uses": {}}


def init(path):
    """Load the memory file (or start empty). Safe to call again."""
    global _db, _path
    _path = path or ""
    _db = _fresh()
    if _path and os.path.exists(_path):
        try:
            with open(_path, encoding="utf-8") as f:
                data = json.load(f)
            for k in _db:
                if isinstance(data.get(k), dict):
                    _db[k] = data[k]
        except Exception:
            _db = _fresh()
    return "ok"


def reset_for_tests():
    global _db, _path
    _db, _path = _fresh(), ""


def save():
    if not _path:
        return False
    try:
        tmp = _path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(_db, f, ensure_ascii=False)
        os.replace(tmp, _path)
        return True
    except Exception:
        return False


if not _db:
    _db = _fresh()


def _n(s):
    return re.sub(r"\s+", " ", re.sub(r"[^\wഀ-ൿ ]+", " ", (s or "").lower())).strip()


# ---------------------------------------------------------------- eyes: what each app really shows
def observe(app_key, nodes):
    """Remember the pressable labels this app showed (bounded, most-seen first)."""
    if not app_key:
        return
    seen = _db["labels"].setdefault(app_key, {})
    changed = False
    for n in nodes or []:
        if not n.get("c"):
            continue
        lab = (n.get("d") or n.get("t") or "").strip()
        if 2 <= len(lab) <= 40:
            seen[lab] = seen.get(lab, 0) + 1
            changed = True
    if len(seen) > MAX_LABELS:
        for k, _ in sorted(seen.items(), key=lambda kv: kv[1])[: len(seen) - MAX_LABELS]:
            del seen[k]
    if changed and sum(seen.values()) % 15 == 0:
        save()


# ---------------------------------------------------------------- self-healing buttons
def aliases(app_key, wanted):
    """Labels that worked before for any of the wanted labels in this app (best first)."""
    out = []
    table = _db["aliases"].get(app_key or "", {})
    for w in wanted or []:
        for lab, cnt in sorted((table.get(_n(w)) or {}).items(), key=lambda kv: -kv[1]):
            if lab not in out:
                out.append(lab)
    return out


def learn_alias(app_key, wanted, found):
    if not app_key or not wanted or not found or _n(wanted) == _n(found):
        return False
    t = _db["aliases"].setdefault(app_key, {}).setdefault(_n(wanted), {})
    t[found] = t.get(found, 0) + 1
    save()
    return True


def heal(app_key, wanted, nodes):
    """The wanted button wasn't found. Pick the visible pressable label that looks most like it, or ""."""
    wants = [_n(w) for w in (wanted or []) if w and not w.startswith("id:")]
    known = set(_db["labels"].get(app_key or "", {}))
    best, best_s = "", 0.0
    for n in nodes or []:
        if not n.get("c"):
            continue
        lab = (n.get("d") or n.get("t") or "").strip()
        if not lab or len(lab) > 40:
            continue
        ln = _n(lab)
        for w in wants:
            if not w:
                continue
            ratio = difflib.SequenceMatcher(None, w, ln).ratio()
            wt, lt = set(w.split()), set(ln.split())
            overlap = len(wt & lt) / float(max(len(wt), 1))
            sc = max(ratio, overlap * 0.9)
            if w in ln or ln in w:
                sc = max(sc, 0.8)
            if lab in known:
                sc += 0.03
            if sc > best_s:
                best, best_s = lab, sc
    return best if best_s >= 0.72 else ""


def heal_json(app_key, wanted_json, nodes_json):
    """Same as heal(), with JSON strings in (used from Kotlin)."""
    try:
        return heal(app_key, json.loads(wanted_json), json.loads(nodes_json))
    except Exception:
        return ""


# ---------------------------------------------------------------- curiosity: phrases you taught by answering
def learn_phrase(phrase, command):
    p = _n(phrase)
    if not p or not command:
        return False
    _db["phrases"][p] = {"cmd": command.strip(), "n": _db["phrases"].get(p, {}).get("n", 0) + 1}
    if len(_db["phrases"]) > 300:
        for k, _ in sorted(_db["phrases"].items(), key=lambda kv: kv[1].get("n", 0))[:50]:
            del _db["phrases"][k]
    save()
    return True


def phrase_command(text):
    rec = _db["phrases"].get(_n(text))
    if rec:
        rec["n"] = rec.get("n", 0) + 1
        return rec["cmd"]
    return ""


def forget_phrase(phrase):
    ok = _db["phrases"].pop(_n(phrase), None) is not None
    if ok:
        save()
    return ok


# ---------------------------------------------------------------- connections and habits
def link(a, b):
    """Two things happened together (e.g. 'contact:sam' and 'app:telegram')."""
    t = _db["links"].setdefault(a, {})
    t[b] = t.get(b, 0) + 1
    r = _db["links"].setdefault(b, {})
    r[a] = r.get(a, 0) + 1
    save()


def best_link(a, prefix):
    t = _db["links"].get(a, {})
    cands = [(c, k) for k, c in t.items() if k.startswith(prefix)]
    return max(cands)[1] if cands else ""


def count_use(item):
    _db["uses"][item] = _db["uses"].get(item, 0) + 1
    h = time.localtime().tm_hour // 6          # 0 night, 1 morning, 2 afternoon, 3 evening
    k = "%s@%d" % (item, h)
    _db["habits"][k] = _db["habits"].get(k, 0) + 1


def most_used(prefix):
    cands = [(c, k) for k, c in _db["uses"].items() if k.startswith(prefix)]
    return max(cands)[1] if cands else ""


def usual_now(prefix="app:"):
    h = time.localtime().tm_hour // 6
    cands = [(c, k.split("@")[0]) for k, c in _db["habits"].items() if k.startswith(prefix) and k.endswith("@%d" % h)]
    return max(cands)[1] if cands and max(cands)[0] >= 3 else ""


def summary(lang="en"):
    """What Jerry has learned, in a sentence."""
    p, a, l = len(_db["phrases"]), sum(len(v) for v in _db["aliases"].values()), sum(len(v) for v in _db["labels"].values())
    top = most_used("app:")
    en = "I have learned %d phrases, %d renamed buttons and seen %d buttons." % (p, a, l)
    if top:
        en += " You use %s the most." % top.split(":", 1)[1]
    return en
