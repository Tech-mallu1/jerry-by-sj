"""Phone-control voice commands for v1.8: updates, Device Owner / root actions, scheduled relay calls.
Pure Python. It only decides WHAT was asked; Kotlin does the work and refuses politely when the power
(Device Owner or root) is not there."""
import re

TOGGLES = {"data": "data", "mobile data": "data", "wifi": "wifi", "wi fi": "wifi",
           "airplane mode": "airplane", "aeroplane mode": "airplane", "flight mode": "airplane"}


def parse(raw, t):
    """Return None or a dict: {"action": {...}, "confirm": bool, "en": str, "ml": str}."""
    if re.search(r"\b(check|search|look)\b.*\bupdates?\b|\bupdate (?:jerry|yourself|apps?)\b|\bupdate check\b", t):
        return {"action": {"kind": "update_check"}, "confirm": False,
                "en": "Checking for updates.", "ml": "അപ്ഡേറ്റ് നോക്കുന്നു."}
    if re.search(r"\binstall (?:the )?update\b", t):
        return {"action": {"kind": "update_install"}, "confirm": True,
                "en": "Install the update now? The app will restart.", "ml": "അപ്ഡേറ്റ് ഇപ്പോൾ ഇൻസ്റ്റാൾ ചെയ്യട്ടെ?"}
    if re.search(r"\b(lock (?:the )?(?:phone|screen)|lock now|lock it)\b", t):
        return {"action": {"kind": "priv", "op": "lock"}, "confirm": False, "en": "", "ml": ""}
    if re.search(r"\bfocus mode (on|off)\b", t):
        on = re.search(r"\bfocus mode on\b", t) is not None
        return {"action": {"kind": "priv", "op": "focus", "on": on}, "confirm": False,
                "en": "Focus mode on." if on else "Focus mode off.", "ml": "ഫോക്കസ് മോഡ് ഓൺ." if on else "ഫോക്കസ് മോഡ് ഓഫ്."}
    if re.search(r"\b(reboot|restart) (?:the )?(?:phone|device)\b|\bphone reboot\b", t):
        return {"action": {"kind": "priv", "op": "reboot"}, "confirm": True,
                "en": "Reboot the phone now?", "ml": "ഫോൺ റീബൂട്ട് ചെയ്യട്ടെ?"}
    m = re.search(r"\b(?:turn|switch|root)\s+(on|off)\s+(mobile data|data|wi ?fi|airplane mode|aeroplane mode|flight mode)\b", t) or \
        re.search(r"\broot\s+(mobile data|data|wi ?fi|airplane mode)\s+(on|off)\b", t)
    if m:
        a, b = m.group(1), m.group(2)
        on, name = (a == "on", b) if a in ("on", "off") else (b == "on", a)
        key = TOGGLES.get(name.replace("wifi", "wifi"), TOGGLES.get(name.replace(" ", ""), None)) or "wifi"
        if re.search(r"\broot\b", t) or key == "airplane" or key == "data":
            return {"action": {"kind": "priv", "op": "net", "what": key, "on": on}, "confirm": False,
                    "en": "", "ml": ""} if re.search(r"\broot\b", t) else None
    m = re.search(r"\b(?:charge limit|limit (?:the )?charge)\b.*?(\d{2})", t)
    if m:
        return {"action": {"kind": "priv", "op": "charge_limit", "pct": max(50, min(100, int(m.group(1))))},
                "confirm": False, "en": "", "ml": ""}
    if re.search(r"\b(play|hear|listen to)\b.*\b(replies|reply|voice replies|recordings?)\b", t):
        return {"action": {"kind": "relay_play"}, "confirm": False, "en": "", "ml": ""}
    return None


def parse_relay(raw):
    """'call Amma at 7 pm and tell her happy birthday' -> (name, time_text, message) or None."""
    r = raw.strip()
    m = re.search(r"(?i)\b(?:call|phone|ring)\s+(.+?)\s+(?:at|by)\s+(\d{1,2}(?:[:. ]\d{2})?\s*(?:a\.?m\.?|p\.?m\.?)?)\s*(?:and\s+)?"
                  r"(?:tell|say|ask|give a message|message)\s+(?:him|her|them)?\s*(?:that\s+)?(.+)$", r)
    if m:
        return m.group(1).strip(), m.group(2).strip(), m.group(3).strip(" .")
    m = re.search(r"(?i)\bat\s+(\d{1,2}(?:[:. ]\d{2})?\s*(?:a\.?m\.?|p\.?m\.?)?)\s*(?:please\s+)?(?:call|phone|ring)\s+(.+?)\s+(?:and\s+)?"
                  r"(?:tell|say|ask)\s+(?:him|her|them)?\s*(?:that\s+)?(.+)$", r)
    if m:
        return m.group(2).strip(), m.group(1).strip(), m.group(3).strip(" .")
    return None
