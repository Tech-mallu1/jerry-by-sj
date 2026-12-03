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
    return {"labels": {}, "aliases": {}, "skills": {}, "links": {}, "habits": {}, "uses": {}, "tutor": {}, "jobs": {}, "qa": {}}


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
            for ph, rec in (data.get("phrases") or {}).items():       # older files kept plain phrases
                if isinstance(rec, dict) and rec.get("cmd") and ph not in _db["skills"]:
                    _db["skills"][ph] = _new_skill(ph, [ph], [rec["cmd"]])
        except Exception:
            _db = _fresh()
    _rebind()
    return "ok"


def reset_for_tests():
    global _db, _path
    _db, _path = _fresh(), ""
    _rebind()


def _rebind():
    try:
        import cyber_tutor
        cyber_tutor.bind(_db["tutor"])
        import skills100
        skills100.bind(_db.setdefault("jobs", {}))
        import skills200
        skills200.bind(_db.setdefault("jobs", {}).setdefault("s2", {}))
    except Exception:
        pass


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
    _rebind()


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


# ---------------------------------------------------------------- learned skills (curiosity + the Learned section)
# A skill: trigger phrases -> one or more voice commands, run only when its rules/conditions hold.
#   rules = {"apps": ["youtube"], "media": "any|playing|idle", "from": "HH:MM", "to": "HH:MM",
#            "battery_below": 0, "days": [0..6], "enabled": true}
_state = {"app": "", "media": False, "battery": 100}


def set_state(app_key, media, battery):
    _state["app"] = app_key or ""
    _state["media"] = bool(media)
    _state["battery"] = int(battery) if battery is not None else 100
    return "ok"


def _new_skill(name, phrases, commands, rules=None):
    return {"name": name, "phrases": list(phrases), "commands": list(commands),
            "rules": rules or {}, "n": 0}


def _minutes(hhmm):
    m = re.match(r"^\s*(\d{1,2}):(\d{2})\s*$", hhmm or "")
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None


def check_rules(sk, now=None):
    """(ok, reason): do this skill's conditions hold right now?"""
    r = sk.get("rules") or {}
    if r.get("enabled") is False:
        return False, "it is switched off"
    apps = [a.lower() for a in (r.get("apps") or []) if a]
    if apps and _state["app"] not in apps:
        return False, "it only works in " + ", ".join(apps)
    media = r.get("media", "any")
    if media == "playing" and not _state["media"]:
        return False, "it only works while media is playing"
    if media == "idle" and _state["media"]:
        return False, "it only works when nothing is playing"
    b = int(r.get("battery_below") or 0)
    if b and _state["battery"] >= b:
        return False, "it only works when the battery is below %d percent" % b
    t = now or time.localtime()
    if r.get("days") and t.tm_wday not in r["days"]:
        return False, "it doesn't run today"
    f, to = _minutes(r.get("from")), _minutes(r.get("to"))
    if f is not None and to is not None:
        cur = t.tm_hour * 60 + t.tm_min
        inside = (f <= cur <= to) if f <= to else (cur >= f or cur <= to)
        if not inside:
            return False, "it only works between %s and %s" % (r["from"], r["to"])
    return True, ""


def learn_phrase(phrase, command):
    """Curiosity: you told Jerry what a phrase means. Saved as a skill (shows in the Learned section)."""
    p = _n(phrase)
    if not p or not command:
        return False
    sk = _db["skills"].get(p) or _new_skill(p, [p], [])
    if command.strip() not in sk["commands"]:
        sk["commands"] = [command.strip()]
    _db["skills"][p] = sk
    if len(_db["skills"]) > 300:
        for k, _ in sorted(_db["skills"].items(), key=lambda kv: kv[1].get("n", 0))[:50]:
            del _db["skills"][k]
    save()
    return True


def match_skill(text):
    """The skill whose trigger phrase equals what was said (or None)."""
    t = _n(text)
    if not t:
        return None
    for sk in _db["skills"].values():
        if t in [_n(p) for p in sk.get("phrases", [])]:
            sk["n"] = sk.get("n", 0) + 1
            return sk
    return None


def phrase_command(text):
    sk = match_skill(text)
    return sk["commands"][0] if sk and sk.get("commands") and check_rules(sk)[0] else ""


def forget_phrase(phrase):
    t = _n(phrase)
    for name, sk in list(_db["skills"].items()):
        if name == t or t in [_n(p) for p in sk.get("phrases", [])]:
            del _db["skills"][name]
            save()
            return True
    return False


def skills_json():
    return json.dumps(sorted(_db["skills"].values(), key=lambda s: s.get("name", "")), ensure_ascii=False)


def skill_save_json(data_json, old_name=""):
    """Create or update a skill from the Learned section. Returns "ok" or an error sentence."""
    try:
        d = json.loads(data_json)
    except Exception:
        return "That skill could not be read."
    name = (d.get("name") or "").strip()
    phrases = [p.strip() for p in d.get("phrases", []) if p and p.strip()]
    cmds = [c.strip() for c in d.get("commands", []) if c and c.strip()]
    if not name:
        return "Give the skill a name."
    if not phrases:
        return "Add at least one phrase to say."
    if not cmds:
        return "Add at least one command."
    key = _n(name)
    if old_name and _n(old_name) != key:
        _db["skills"].pop(_n(old_name), None)
    sk = _db["skills"].get(key) or _new_skill(name, [], [])
    sk.update({"name": name, "phrases": phrases, "commands": cmds, "rules": d.get("rules") or {}})
    _db["skills"][key] = sk
    save()
    return "ok"


def skill_delete(name):
    ok = _db["skills"].pop(_n(name), None) is not None
    if ok:
        save()
    return ok


# ---------------------------------------------------------------- card file: export / import
CARD_FORMAT = "jerry-card"
CARD_VERSION = 1


def export_card():
    """Everything Jerry learned that is worth carrying to the next version, as one JSON document."""
    return json.dumps({"format": CARD_FORMAT, "version": CARD_VERSION, "saved": time.strftime("%Y-%m-%d %H:%M"),
                       "skills": list(_db["skills"].values()), "aliases": _db["aliases"],
                       "links": _db["links"], "uses": _db["uses"], "habits": _db["habits"], "tutor": _db["tutor"]},
                      ensure_ascii=False, indent=1)


def import_card(text):
    """Merge a card file in. Returns a sentence for the user."""
    try:
        d = json.loads(text)
    except Exception:
        return "That file is not a Jerry card."
    if not isinstance(d, dict) or d.get("format") != CARD_FORMAT:
        return "That file is not a Jerry card."
    n = 0
    for sk in d.get("skills") or []:
        if isinstance(sk, dict) and sk.get("name") and sk.get("commands"):
            sk.setdefault("phrases", [sk["name"]])
            sk.setdefault("rules", {})
            sk.setdefault("n", 0)
            _db["skills"][_n(sk["name"])] = sk
            n += 1
    for app, table in (d.get("aliases") or {}).items():
        for wanted, found in (table or {}).items():
            for lab, cnt in (found or {}).items():
                t = _db["aliases"].setdefault(app, {}).setdefault(wanted, {})
                t[lab] = max(t.get(lab, 0), int(cnt))
    for key in ("links", "uses", "habits"):
        tgt = _db[key]
        for k, v in (d.get(key) or {}).items():
            if isinstance(v, dict):
                sub = tgt.setdefault(k, {})
                for k2, v2 in v.items():
                    sub[k2] = max(sub.get(k2, 0), int(v2))
            else:
                tgt[k] = max(tgt.get(k, 0), int(v))
    save()
    return "Loaded %d skills." % n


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
    p, a, l = len(_db["skills"]), sum(len(v) for v in _db["aliases"].values()), sum(len(v) for v in _db["labels"].values())
    top = most_used("app:")
    en = "I have learned %d skills, %d renamed buttons and seen %d buttons." % (p, a, l)
    if top:
        en += " You use %s the most." % top.split(":", 1)[1]
    return en
