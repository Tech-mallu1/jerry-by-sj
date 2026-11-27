# -*- coding: utf-8 -*-
"""Weather text for Jerry. Kotlin downloads Open-Meteo JSON; this turns it into speech.

Expected request (done in Kotlin):
  https://api.open-meteo.com/v1/forecast?latitude=..&longitude=..
    &current=temperature_2m,weather_code,precipitation,wind_speed_10m
    &hourly=weather_code,precipitation_probability&forecast_hours=4&timezone=auto
"""
import json

# WMO weather codes -> (kind, english, malayalam)
_NAMES = {
    "clear": ("clear skies", "തെളിഞ്ഞ ആകാശം"),
    "cloudy": ("cloudy", "മേഘാവൃതം"),
    "fog": ("foggy", "മൂടൽമഞ്ഞ്"),
    "drizzle": ("drizzling", "ചാറ്റൽ മഴ"),
    "rain": ("rain", "മഴ"),
    "heavy_rain": ("heavy rain", "കനത്ത മഴ"),
    "thunder": ("thunderstorm", "ഇടിമിന്നൽ"),
    "snow": ("snow", "മഞ്ഞുവീഴ്ച"),
    "wind": ("strong winds", "ശക്തമായ കാറ്റ്"),
}
_SEVERITY = {"none": 0, "drizzle": 1, "rain": 2, "wind": 2, "heavy_rain": 3, "thunder": 4}


def _kind(code):
    try:
        c = int(code)
    except Exception:
        return "clear"
    if c in (95, 96, 99):
        return "thunder"
    if c in (65, 67, 82):
        return "heavy_rain"
    if c in (61, 63, 66, 80, 81):
        return "rain"
    if c in (51, 53, 55, 56, 57):
        return "drizzle"
    if c in (71, 73, 75, 77, 85, 86):
        return "snow"
    if c in (45, 48):
        return "fog"
    if c in (0, 1):
        return "clear"
    return "cloudy"


def _get(d, *names, default=None):
    for n in names:
        if n in d and d[n] is not None:
            return d[n]
    return default


def _parse(j):
    cur = j.get("current", {}) or {}
    hr = j.get("hourly", {}) or {}
    codes = _get(hr, "weather_code", "weathercode", default=[]) or []
    probs = hr.get("precipitation_probability", []) or []
    return cur, codes, probs


def alert(json_str, lang="en"):
    """Worst weather in the next few hours -> {kind, say}. kind == 'none' when calm."""
    try:
        cur, codes, probs = _parse(json.loads(json_str))
    except Exception:
        return json.dumps({"kind": "none", "say": ""})
    worst, when = "none", 0
    series = [_get(cur, "weather_code", "weathercode", default=0)] + list(codes[:4])
    for i, c in enumerate(series):
        k = _kind(c)
        # only count rain-type codes when the model also says rain is likely (or for current)
        if k in ("rain", "heavy_rain", "drizzle") and i > 0:
            p = probs[i - 1] if i - 1 < len(probs) else 100
            if p is not None and p < 40:
                continue
        if _SEVERITY.get(k, 0) > _SEVERITY[worst]:
            worst, when = k, i
    wind = _get(cur, "wind_speed_10m", "windspeed", default=0) or 0
    if wind >= 50 and _SEVERITY["wind"] > _SEVERITY[worst]:
        worst, when = "wind", 0
    if worst == "none":
        return json.dumps({"kind": "none", "say": ""})
    en, ml = _NAMES[worst]
    if lang == "ml":
        say = "ശ്രദ്ധിക്കൂ. %s %s." % (ml, "ഇപ്പോൾ ഉണ്ട്" if when == 0 else "അടുത്ത കുറച്ച് മണിക്കൂറിൽ ഉണ്ടാകാം")
    else:
        say = "Weather alert. %s %s." % (en.capitalize(), "right now" if when == 0 else "expected in the next few hours")
    return json.dumps({"kind": worst, "say": say}, ensure_ascii=False)


def report(json_str, lang="en"):
    """Spoken weather summary for 'what's the weather'."""
    try:
        cur, codes, probs = _parse(json.loads(json_str))
    except Exception:
        msg = "I couldn't get the weather right now." if lang == "en" else "ഇപ്പോൾ കാലാവസ്ഥ ലഭിച്ചില്ല."
        return json.dumps({"say": msg}, ensure_ascii=False)
    temp = _get(cur, "temperature_2m", "temperature")
    k = _kind(_get(cur, "weather_code", "weathercode", default=0))
    en, ml = _NAMES[k]
    t = "%d" % round(temp) if isinstance(temp, (int, float)) else "?"
    a = json.loads(alert(json_str, lang))
    if lang == "ml":
        s = "ഇപ്പോൾ %s, %s ഡിഗ്രി സെൽഷ്യസ്." % (ml, t)
        if a["kind"] != "none" and a["kind"] != k:
            s += " " + a["say"]
    else:
        s = "Right now it's %s and %s degrees." % (en, t)
        if a["kind"] != "none" and a["kind"] != k:
            s += " " + a["say"]
    return json.dumps({"say": s}, ensure_ascii=False)
