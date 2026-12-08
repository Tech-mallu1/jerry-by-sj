"""Flowcharts: join marked spots, taught workflows and app steps into one workflow you can run by name.

A chart is a list of blocks, edited on the Flowchart screen. Saving it compiles it into an ordinary taught workflow
(teach flow), so "run workflow <name>" / "run flowchart <name>" replays it.

Blocks (dict, key "t"):
  item   {name}              a marked spot or taught button
  flow   {name}              another taught workflow, inserted in place
  open   {pkg, label}        open an app
  close  {pkg, label}        close an app (home, then end its background process)
  wait   {ms}
  type   {text}              type into the focused box
  search                     press the search / go button (or the keyboard's search key)
  back | home
  scroll {dir}
  google {query}             open a Google search for the words (in Chrome)
  click_text {text}          find that term or web address on the screen (search result or page), scrolling down if needed, and tap it
"""
import json
import re
import urllib.parse

import teach


def _charts():
    return teach._D.setdefault("charts", {})


def clean_term(text):
    """A web address is matched without https://, www. and the path: thulasi.psc.kerala.gov.in/thulasi/ -> thulasi.psc.kerala.gov.in"""
    t = str(text or "").strip()
    if re.match(r"(?i)^(?:https?://)?(?:www\.)?[a-z0-9\-]+(?:\.[a-z0-9\-]+)+(?:[/?#].*)?$", t):
        t = re.sub(r"(?i)^https?://", "", t)
        t = re.sub(r"(?i)^www\.", "", t)
        t = re.split(r"[/?#]", t)[0]
    return t


def blocks_text(b):
    t = b.get("t")
    if t == "item":
        return "Tap " + b.get("name", "")
    if t == "flow":
        return "Run " + b.get("name", "")
    if t == "open":
        return "Open " + (b.get("label") or b.get("pkg", ""))
    if t == "close":
        return "Close " + (b.get("label") or b.get("pkg", ""))
    if t == "wait":
        return "Wait %.1f s" % (int(b.get("ms", 1000)) / 1000.0)
    if t == "type":
        return "Type “%s”" % b.get("text", "")
    if t == "scroll":
        return "Scroll " + b.get("dir", "down")
    if t == "google":
        return "Google “%s”" % b.get("query", "")
    if t == "click_text":
        return "Find and tap “%s”" % b.get("text", "")
    return {"search": "Press search", "back": "Press back", "home": "Press home"}.get(t, str(t))


def _item_step(name):
    lst = teach._D["items"].get(teach.norm_label(name)) or []
    if not lst:
        return None
    return {"k": "click", "l": name, "s": lst[-1]}


def compile_blocks(blocks, depth=0):
    """Blocks -> teach flow steps. Unknown items/flows are reported by name in the second value."""
    steps, missing = [], []
    for b in blocks or []:
        t = b.get("t")
        if t == "item":
            st = _item_step(b.get("name", ""))
            if st:
                steps.append(st)
            else:
                missing.append(b.get("name", ""))
        elif t == "flow":
            f = teach._D["flows"].get(teach.norm_label(b.get("name", "")))
            c = _charts().get(teach.norm_label(b.get("name", "")))
            if c and depth < 3:
                sub, miss = compile_blocks(c.get("blocks", []), depth + 1)
                steps.extend(sub); missing.extend(miss)
            elif f:
                if f.get("pkg"):
                    steps.append({"k": "open", "pkg": f["pkg"]})
                steps.extend(f.get("steps", []))
            else:
                missing.append(b.get("name", ""))
        elif t in ("open", "close"):
            steps.append({"k": t, "pkg": b.get("pkg", ""), "l": b.get("label", "")})
        elif t == "wait":
            steps.append({"k": "wait", "ms": max(200, min(int(b.get("ms", 1000)), 60000))})
        elif t == "type":
            steps.append({"k": "type", "text": str(b.get("text", ""))})
        elif t == "scroll":
            steps.append({"k": "scroll", "dir": b.get("dir", "down")})
        elif t == "google":
            q = str(b.get("query", "")).strip()
            if q:
                steps.append({"k": "url", "url": "https://www.google.com/search?q=" + urllib.parse.quote_plus(q), "l": q})
        elif t == "click_text":
            txt = clean_term(b.get("text", ""))
            if txt:
                steps.append({"k": "click_text", "text": txt, "l": txt})
        elif t in ("search", "back", "home"):
            steps.append({"k": t})
    return steps, missing


def lists():
    """Everything the editor can offer, as JSON."""
    return json.dumps({
        "items": sorted(teach._D["items"].keys()),
        "flows": sorted(k for k in teach._D["flows"].keys() if k not in _charts()),
        "charts": {k: v.get("blocks", []) for k, v in _charts().items()},
    })


def save(name, blocks_json):
    """Returns the sentence Jerry says."""
    key = teach.norm_label(name)
    if not key:
        return "Give the flowchart a name first."
    try:
        blocks = json.loads(blocks_json)
    except Exception:
        return "I couldn't read that flowchart."
    if not isinstance(blocks, list) or not blocks:
        return "Add at least one block first."
    steps, missing = compile_blocks(blocks)
    if missing:
        return "I don't know %s. Teach or mark it first." % ", ".join(sorted(set(missing))[:3])
    _charts()[key] = {"name": key, "blocks": blocks}
    teach._D["flows"][key] = {"name": key, "pkg": "", "steps": steps}
    teach._save()
    return "Saved the flowchart %s with %d blocks. Say run flowchart %s." % (key, len(blocks), key)


def delete(name):
    key = teach.norm_label(name)
    had = key in _charts()
    _charts().pop(key, None)
    teach._D["flows"].pop(key, None)
    teach._save()
    return had


_EDIT = re.compile(r"(?i)^\s*(?:(?:jerry|hey jerry)[, ]+)?(?:(?:open|edit|make|create|build|new|show|start)\s+)?(?:a\s+|the\s+|my\s+|new\s+)?flow[\s-]?charts?(?:\s+maker|\s+editor)?\s*$")
_RUN = re.compile(r"(?i)^\s*(?:run|start|do|play)\s+(?:the\s+|my\s+)?flow[\s-]?chart\s+(?P<n>.+?)\s*$")
_LIST = re.compile(r"(?i)^\s*(?:list|what are)\s+(?:my\s+|the\s+)?flow\s?charts?\s*$")


def parse(raw):
    """-> {"say":..., "action":...} or None."""
    if _EDIT.match(raw):
        return {"say": "Opening the flowchart maker.", "action": {"kind": "flow_editor", "fail_say": "I couldn't open it."}}
    m = _RUN.match(raw)
    if m:
        key = teach.norm_label(m.group("n"))
        f = teach._D["flows"].get(key)
        if not f or key not in _charts():
            have = ", ".join(sorted(_charts().keys())[:6])
            return {"say": "I don't have a flowchart called %s.%s" % (key, (" I have " + have + ".") if have else "")}
        return {"say": "Running %s." % key,
                "action": {"kind": "teach", "op": "run", "flow": f, "fail_say": "I got stuck while running %s." % key}}
    if _LIST.match(raw):
        names = sorted(_charts().keys())
        return {"say": ("Flowcharts: " + ", ".join(names) + ".") if names else "No flowcharts yet. Say open flowchart."}
    return None
