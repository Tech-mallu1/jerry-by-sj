"""Shared by the phone and the PC: what gets synced and how two copies are merged.
Learning items are merged by text (newest answer wins, then renumbered by time), astrology profiles by name, the learned-method scores add up."""
import json
import time

import jyotish
import modes


def bundle(extra=None):
    b = {"ts": time.time(), "learning": modes._load().get("items", []), "jyotish": jyotish._load().get("profiles", {})}
    if extra: b.update(extra)
    return b


def _merge_learning(a, b):
    by = {}
    for it in list(a) + list(b):
        k = it["q"].strip().lower()
        cur = by.get(k)
        if not cur:
            by[k] = dict(it)
        else:
            cur["count"] = max(cur.get("count", 1), it.get("count", 1))
            if it.get("a") and (not cur.get("a") or it.get("t", "") >= cur.get("t", "")): cur["a"] = it["a"]
    items = sorted(by.values(), key=lambda x: (x.get("t", ""), x.get("n", 0)))
    for i, it in enumerate(items, 1): it["n"] = i
    return items


def merge(incoming, extra_local=None):
    """Merge a bundle from the other device into this one, save it, and return the merged bundle to send back."""
    d = modes._load()
    d["items"] = _merge_learning(d.get("items", []), incoming.get("learning", []))
    modes._save(d)
    j = jyotish._load()
    prof = j.get("profiles", {})
    for name, p in (incoming.get("jyotish") or {}).items():
        prof.setdefault(name, p)
    j["profiles"] = prof
    jyotish._save(j)
    out = bundle(extra_local)
    return out


def apply_reply(merged):
    """The phone calls this with what the PC sent back (same merge, no reply needed)."""
    merge(merged)
    return "ok"


def merge_json(incoming_json):
    try:
        return json.dumps(merge(json.loads(incoming_json)), ensure_ascii=False)
    except Exception:
        return "{}"


def bundle_json():
    return json.dumps(bundle(), ensure_ascii=False)
