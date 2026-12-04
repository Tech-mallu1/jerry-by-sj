"""Skill cards: workflows as plain JSON files you can export, edit, share and import. Jerry runs a card as a plan with guardrails.

Card (schema "jerry-skill/1"):
  skill_id, version, mode, trigger{voice_patterns[], required_network}, guardrails{max_execution_time_ms, abort_on_unknown_package},
  steps[{step_id, action, ...}], on_complete{tts_output}
Actions: LAUNCH_PACKAGE (target_package), MULTI_MODAL_TAP (selectors[{type, value, priority}], retry_policy, verify_state),
         SWIPE (direction), WAIT (ms), TYPE_TEXT (text, press_enter), BACK.
Selector types: RESOURCE_ID, CONTENT_DESC, TEXT, OCR_TEXT (the last one is read from a screenshot when the screen tree has nothing).
"""
import json
import re

import teach

ACTIONS = ("LAUNCH_PACKAGE", "MULTI_MODAL_TAP", "SWIPE", "WAIT", "TYPE_TEXT", "BACK")
SELECTORS = ("RESOURCE_ID", "CONTENT_DESC", "TEXT", "OCR_TEXT")


def _cards():
    return _D().setdefault("cards", {})


def _D():
    return teach._D


def slug(name):
    s = re.sub(r"[^a-z0-9]+", "_", (name or "").lower()).strip("_")
    return s[:48] or "skill"


def validate(card):
    """'' when the card is fine, else a short plain reason."""
    if not isinstance(card, dict):
        return "that is not a skill card"
    if not card.get("skill_id"):
        return "it has no skill_id"
    steps = card.get("steps")
    if not isinstance(steps, list) or not steps:
        return "it has no steps"
    for i, st in enumerate(steps, 1):
        if not isinstance(st, dict) or st.get("action") not in ACTIONS:
            return "step %d has an unknown action" % i
        if st["action"] == "LAUNCH_PACKAGE" and not st.get("target_package"):
            return "step %d needs target_package" % i
        if st["action"] == "MULTI_MODAL_TAP":
            sels = st.get("selectors")
            if not isinstance(sels, list) or not sels or any(not isinstance(s, dict) or s.get("type") not in SELECTORS or not s.get("value") for s in sels):
                return "step %d has bad selectors" % i
        if st["action"] == "TYPE_TEXT" and not st.get("text"):
            return "step %d needs text" % i
    g = card.get("guardrails", {})
    if g and (not isinstance(g, dict) or not isinstance(g.get("max_execution_time_ms", 1), int)):
        return "guardrails are wrong"
    return ""


def from_flow(name):
    """A taught workflow as a skill card, or None."""
    f = _D()["flows"].get(teach.norm_label(name))
    if not f:
        return None
    steps = [{"step_id": 1, "action": "LAUNCH_PACKAGE", "target_package": f.get("pkg", ""),
              "verify_state": {"timeout_ms": 3000, "expected_package": f.get("pkg", "")}}] if f.get("pkg") else []
    for st in f.get("steps", []):
        n = len(steps) + 1
        if st.get("k") == "scroll":
            steps.append({"step_id": n, "action": "SWIPE", "direction": st.get("dir", "down")})
            continue
        s = st.get("s") or {}
        sels = []
        if s.get("r"):
            sels.append({"type": "RESOURCE_ID", "value": s["r"], "priority": len(sels) + 1})
        if s.get("d"):
            sels.append({"type": "CONTENT_DESC", "value": s["d"], "priority": len(sels) + 1})
        if s.get("t"):
            sels.append({"type": "TEXT", "value": s["t"], "priority": len(sels) + 1})
            sels.append({"type": "OCR_TEXT", "value": s["t"], "priority": len(sels) + 1})
        if not sels:
            continue                                   # a button with nothing to recognise it by cannot be written as a card
        steps.append({"step_id": n, "action": "MULTI_MODAL_TAP", "selectors": sels,
                      "retry_policy": {"max_attempts": 2, "backoff_ms": 400, "on_popup_blocker": "DISMISS_BLOCKER"},
                      "verify_state": {"timeout_ms": 3000, "screen_diff_min_percent": 0}})
    return {"skill_id": slug(name), "version": "1.0.0", "mode": "DETERMINISTIC_ZERO_EMOTION",
            "trigger": {"voice_patterns": [teach.norm_label(name)], "required_network": False},
            "guardrails": {"max_execution_time_ms": 60000, "abort_on_unknown_package": True},
            "steps": steps, "on_complete": {"tts_output": "Done."}}


def export_json(name):
    """JSON text of one card (or all taught workflows and imported cards when name is 'all'). '' when nothing matches."""
    if teach.norm_label(name) in ("all", "everything", "all skill", "all workflow"):
        out = [c for c in (from_flow(k) for k in sorted(_D()["flows"])) if c and c["steps"]]
        out += [c for k, c in sorted(_cards().items()) if k not in {x["skill_id"] for x in out}]
        return json.dumps(out, ensure_ascii=False, indent=2) if out else ""
    key = slug(name)
    if key in _cards():
        return json.dumps(_cards()[key], ensure_ascii=False, indent=2)
    c = from_flow(name)
    return json.dumps(c, ensure_ascii=False, indent=2) if c and c["steps"] else ""


def import_json(text):
    """Add one card or a list of cards. Returns what Jerry says."""
    try:
        data = json.loads(text)
    except Exception:
        return "That file isn't valid JSON."
    cards = data if isinstance(data, list) else [data]
    ok, bad = [], []
    for c in cards:
        why = validate(c)
        if why:
            bad.append("%s: %s" % ((c or {}).get("skill_id", "a card") if isinstance(c, dict) else "a card", why))
        else:
            c["skill_id"] = slug(c["skill_id"])
            _cards()[c["skill_id"]] = c
            ok.append(c["skill_id"])
    if ok:
        teach._save()
    if ok and not bad:
        return "Added %d skill%s: %s." % (len(ok), "" if len(ok) == 1 else "s", ", ".join(ok[:6]))
    if ok:
        return "Added %s, but skipped %d: %s." % (", ".join(ok[:4]), len(bad), "; ".join(bad[:2]))
    return "I couldn't add it: %s." % (bad[0] if bad else "nothing found")


def list_text():
    c = sorted(_cards())
    return ("Skill cards: %s." % ", ".join(c[:12])) if c else "I have no imported skill cards."


def delete(name):
    return _cards().pop(slug(name), None) is not None and (teach._save() or True)


def to_plan(card):
    """A card as the action the plan runner executes."""
    pkg = ""
    for st in card["steps"]:
        if st["action"] == "LAUNCH_PACKAGE":
            pkg = st["target_package"]
            break
    g = card.get("guardrails") or {}
    steps = []
    for st in card["steps"]:
        a = st["action"]
        if a == "LAUNCH_PACKAGE":
            steps.append({"op": "open", "pkg": st["target_package"]})
        elif a == "MULTI_MODAL_TAP":
            sels = sorted(st["selectors"], key=lambda s: s.get("priority", 99))
            labels, ocr = [], []
            for s in sels:
                if s["type"] == "RESOURCE_ID":
                    labels.append("id:" + s["value"])
                elif s["type"] in ("CONTENT_DESC", "TEXT"):
                    labels.append(s["value"])
                elif s["type"] == "OCR_TEXT":
                    ocr.append(s["value"])
            v = st.get("verify_state") or {}
            steps.append({"op": "click", "labels": labels or ocr, "ocr": ocr or labels, "timeout": int(v.get("timeout_ms", 6000)) * 2,
                          "verify": float(v.get("screen_diff_min_percent", 0) or 0),
                          "retry_scroll": False, "clear_blocker": (st.get("retry_policy") or {}).get("on_popup_blocker", "DISMISS_BLOCKER") != "NONE"})
        elif a == "SWIPE":
            steps.append({"op": "scroll", "dir": st.get("direction", "down")})
        elif a == "WAIT":
            steps.append({"op": "wait", "ms": int(st.get("ms", 500))})
        elif a == "TYPE_TEXT":
            steps.append({"op": "await_edit", "timeout": 6000})
            steps.append({"op": "type", "text": st["text"]})
            if st.get("press_enter"):
                steps.append({"op": "enter"})
        elif a == "BACK":
            steps.append({"op": "back"})
    out = {"kind": "plan", "pkg": pkg if g.get("abort_on_unknown_package", True) else "", "steps": steps,
           "deadline_ms": int(g.get("max_execution_time_ms", 60000)), "ok_say": (card.get("on_complete") or {}).get("tts_output", "Done."),
           "fail_say": "I couldn't finish that skill."}
    return out


def match(raw):
    """The card whose voice pattern the sentence matches (exact, or the sentence starts with it), else None."""
    t = teach.norm_label(raw)
    if not t:
        return None
    for key, c in _cards().items():
        for p in (c.get("trigger") or {}).get("voice_patterns", []) + [key.replace("_", " ")]:
            pn = teach.norm_label(p)
            if pn and (t == pn or t == "run " + pn or t == "run skill " + pn or t == "do " + pn):
                return c
    return None


_EXPORT = re.compile(r"(?i)^\s*(?:export|share)\s+(?:the\s+|my\s+)?(?:skill|skill\s+card|workflow)s?\s*(?:card\s+)?(?:called\s+|named\s+)?(?P<n>.*?)\s*$")
_IMPORT = re.compile(r"(?i)^\s*(?:import|add|load|upload)\s+(?:a\s+|my\s+)?skill(?:\s+card)?s?(?:\s+file)?\s*$")
_LIST = re.compile(r"(?i)^\s*(?:list|show|what)\s+(?:are\s+)?(?:my\s+|the\s+)?(?:imported\s+)?skill\s*cards?\s*$")
_DEL = re.compile(r"(?i)^\s*(?:delete|remove|forget)\s+skill\s+card\s+(?P<n>.+?)\s*$")


def parse(raw):
    """None or {say, kind: run|export|import, ...}"""
    t = (raw or "").strip()
    if not t:
        return None
    if _IMPORT.match(t):
        return {"kind": "import", "say": "Pick the skill card file."}
    m = _EXPORT.match(t)
    if m:
        n = (m.group("n") or "all").strip() or "all"
        text = export_json(n)
        if not text:
            return {"say": "I have no workflow or skill card called %s." % n}
        return {"kind": "export", "name": slug(n) if teach.norm_label(n) != "all" else "all", "json": text,
                "say": "Saving the skill card to your Downloads folder."}
    if _LIST.match(t):
        return {"say": list_text()}
    m = _DEL.match(t)
    if m:
        return {"say": "Deleted." if delete(m.group("n")) else "I have no skill card called %s." % m.group("n")}
    c = match(t)
    if c:
        return {"kind": "run", "plan": to_plan(c), "say": " "}
    return None
