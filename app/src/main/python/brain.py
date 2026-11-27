# -*- coding: utf-8 -*-
"""Jerry's brain: turns what you say (Malayalam / English) into confirmed actions.

Kotlin owns the phone (mic, speech, taps, intents). This module owns the thinking:
  * intent detection + multi-turn slot filling (email, WhatsApp, Telegram, call ...)
  * contact / app / on-screen-button matching (fuzzy, Malayalam aware)
  * the "confirm before executing" gate

Everything crosses the boundary as JSON strings. Standard library only.
"""
import json
import re
import time

from jerry_text import (has_any, has_word, is_ml, norm, phon, rank, score,
                        strip_words, translit)

# ---------------------------------------------------------------- state
_cfg = {"confirm_screen": True}
_ctx = {"contacts": [], "apps": []}
_S = {}


def reset():
    _S.clear()
    _S.update(wait=None, intent=None, slots={}, pending=None, lang="en",
              misses=0, last_say="", cands=[])
    return "ok"


reset()


def configure(cfg_json):
    try:
        _cfg.update(json.loads(cfg_json))
    except Exception:
        pass
    return "ok"


def set_context(contacts_json, apps_json):
    """contacts: [{name, phone, email}], apps: [{label, pkg}]"""
    try:
        _ctx["contacts"] = json.loads(contacts_json)
    except Exception:
        _ctx["contacts"] = []
    try:
        _ctx["apps"] = json.loads(apps_json)
    except Exception:
        _ctx["apps"] = []
    return "ok"


# ---------------------------------------------------------------- vocab
END_EXACT = {"stop listening", "stop jerry", "jerry stop", "goodbye", "bye", "bye jerry",
             "good bye", "that's all", "thats all", "that is all", "stop", "exit", "sleep",
             "go to sleep", "നിർത്തൂ", "നിർത്ത്", "നിർത്തു", "ബൈ", "മതി", "ജെറി നിർത്തൂ",
             "ജെറി മതി", "നിർത്തി", "ഗുഡ്ബൈ"}
END_CONTAINS = ["stop listening", "stop jerry", "ലിസണിംഗ് നിർത്ത", "കേൾക്കുന്നത് നിർത്ത"]

YES_W = ["yes", "yeah", "yep", "yup", "ok", "okay", "sure", "confirm", "confirmed", "go ahead",
         "do it", "send it", "correct", "right", "proceed", "please do",
         "അതെ", "ശരി", "ഉവ്വ്", "ഓക്കെ", "ഓകെ", "ആവാം", "ചെയ്യൂ", "ചെയ്യ്", "കൺഫേം",
         "അയക്കൂ", "അയക്ക്", "അയയ്ക്കൂ", "ശരിയാണ്", "യെസ്", "വിളിക്കൂ", "വിളിക്ക്"]
NO_W = ["no", "nope", "don't", "dont", "do not", "cancel", "stop", "wait", "never mind",
        "nevermind", "forget it", "വേണ്ട", "വേണ്ടാ", "ഇല്ല", "അല്ല", "നിർത്ത്", "ക്യാൻസൽ",
        "കാൻസൽ", "നോ"]

EMAIL_W = ["email", "e-mail", "gmail", "mail", "ഇമെയിൽ", "ഈമെയിൽ", "ഇ മെയിൽ", "ഈ മെയിൽ",
           "മെയിൽ", "ജിമെയിൽ", "ജീമെയിൽ", "മെയിൽ"]
WA_W = ["whatsapp", "whats app", "whatsap", "വാട്സ", "വാട്ട്സ", "വാട്സ്"]
TG_W = ["telegram", "ടെലിഗ്രാം", "ടെലഗ്രാം", "ടെലിഗ്രം", "ടെലിഗ്രാമിൽ"]
CALL_W = ["call", "dial", "കോൾ", "വിളിക്ക", "വിളിച്ച", "വിളി", "ഫോൺ ചെയ്യ"]
SEND_W = ["send", "message", "text", "msg", "അയക്ക", "അയയ്ക്ക", "അയച്ച", "സന്ദേശം",
          "മെസ്സേജ്", "മെസേജ്", "മെസ്സെജ്"]
OPEN_W = ["open", "launch", "start", "തുറക്ക", "തുറ", "ഓപ്പൺ"]
SCROLL_W = ["scroll", "swipe", "സ്ക്രോൾ", "സ്വൈപ്പ്", "നീക്ക"]
DOWN_W = ["down", "താഴേക്ക്", "താഴെ", "താഴോട്ട്", "ഡൗൺ", "താഴേയ്ക്ക്"]
UP_W = ["up", "മുകളിലേക്ക്", "മുകളിൽ", "മേലോട്ട്", "അപ്പ്", "മുകളിലോട്ട്"]
LEFT_W = ["left", "ഇടത്തേക്ക്", "ഇടത്", "ലെഫ്റ്റ്"]
RIGHT_W = ["right", "വലത്തേക്ക്", "വലത്", "റൈറ്റ്"]
NEXT_W = ["next video", "next reel", "next short", "next one", "അടുത്ത വീഡിയോ", "അടുത്തത്", "next"]
PREV_W = ["previous video", "previous reel", "previous one", "previous", "മുമ്പത്തെ", "പഴയ വീഡിയോ"]
BACK_W = ["go back", "back", "പിന്നോട്ട്", "ബാക്ക്", "തിരികെ"]
HOME_W = ["go home", "home screen", "home", "ഹോം"]
READ_W = ["read screen", "read the screen", "read my screen", "what's on screen",
          "what is on screen", "what's on the screen", "what is on the screen",
          "describe screen", "describe the screen", "analyze screen", "analyse screen",
          "analyze the screen", "scan screen", "scan the screen", "what do you see",
          "സ്ക്രീൻ വായിക്ക", "സ്ക്രീനിൽ എന്താണ്", "സ്ക്രീനിൽ എന്ത്", "സ്ക്രീൻ നോക്ക്",
          "സ്ക്രീൻ വിവരിക്ക"]
CLICK_W = ["click", "tap", "press", "select", "choose", "hit", "ക്ലിക്ക്", "ടാപ്പ്", "അമർത്ത്",
           "സെലക്ട്", "ക്ലിക്"]
WEATHER_W = ["weather", "forecast", "temperature", "will it rain", "is it raining", "കാലാവസ്ഥ",
             "മഴ", "വെതർ", "താപനില"]
TIME_W = ["what time", "time now", "current time", "what's the time", "സമയം", "ടൈം"]
DATE_W = ["what date", "what day", "today's date", "date today", "തീയതി", "ഇന്ന് ഏത് ദിവസം"]
HELP_W = ["help", "what can you do", "your features", "സഹായം", "നിനക്ക് എന്ത് ചെയ്യാൻ"]
HELLO_W = ["hello", "hi", "hey", "hai", "ഹലോ", "ഹായ്", "ഹൈ"]
REPEAT_W = ["repeat", "say again", "say that again", "once more", "ഒന്നുകൂടി പറയൂ", "വീണ്ടും പറയൂ"]
SKIP_W = ["skip", "no subject", "none", "സ്കിപ്", "വേണ്ട"]

OPS = {
    "like": dict(w=["like", "like this video", "like this", "heart", "love", "ലൈക്ക്", "ലൈക്"],
                 neg=["dislike", "unlike", "likes", "liked", "comment"]),
    "share": dict(w=["share", "ഷെയർ", "പങ്കിടുക", "പങ്കിട്"], neg=["shared"]),
    "subscribe": dict(w=["subscribe", "സബ്സ്ക്രൈബ്", "സബ്സ്ക്രൈബ"],
                      neg=["subscribed", "unsubscribe", "subscriptions", "subscription"]),
    "follow": dict(w=["follow", "ഫോളോ"], neg=["following", "followers", "unfollow", "follows"]),
}
OP_WORDS = {
    "like": ["like", "ലൈക്ക്", "ലൈക്"],
    "share": ["share", "ഷെയർ"],
    "subscribe": ["subscribe", "സബ്സ്ക്രൈബ്", "സബ്സ്ക്രൈബ"],
    "follow": ["follow", "ഫോളോ"],
}

FILLER = ["please", "jerry", "ജെറി", "can you", "could you", "would you", "will you", "kindly",
          "the", "a", "an", "on", "to", "for", "my", "me", "now", "plz", "pls", "button",
          "ബട്ടൺ", "ഒന്ന്", "ഒന്ന്", "ചെയ്യൂ", "ചെയ്യ്", "ചെയ്യുക", "ചെയ്യണം", "ദയവായി",
          "എനിക്ക്", "എന്റെ", "ഒരു"]

MAL_SUFFIX = ["വിനോട്", "വിനെ", "വിന്", "യോട്", "യെ", "യ്ക്ക്", "നോട്", "നെ", "ന്", "ക്ക്",
              "ഓട്", "ലേക്ക്", "ഇന്", "നു", "ക്ക്"]

DIGITS_EN = {"zero": "0", "oh": "0", "one": "1", "two": "2", "three": "3", "four": "4",
             "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9"}
DIGITS_ML = {"പൂജ്യം": "0", "ഒന്ന്": "1", "രണ്ട്": "2", "മൂന്ന്": "3", "നാല്": "4", "അഞ്ച്": "5",
             "ആറ്": "6", "ഏഴ്": "7", "എട്ട്": "8", "ഒമ്പത്": "9", "ഒൻപത്": "9"}
AT_ML = ["അറ്റ്", "അറ്റ്ദിറേറ്റ്", "അറ്റ് ദി റേറ്റ്"]
DOT_ML = ["ഡോട്ട്", "ഡോട്"]
GMAIL_ML = ["ജിമെയിൽ", "ജീമെയിൽ", "ജിമെയിൽ"]
COM_ML = ["കോം", "കോമ്"]

# ---------------------------------------------------------------- phrases
T = {
    "hello": {"en": "Hi, I'm listening.", "ml": "ഹായ്, ഞാൻ കേൾക്കുന്നുണ്ട്."},
    "bye": {"en": "Okay, I've stopped listening. Tap me when you need me.",
            "ml": "ശരി, കേൾക്കുന്നത് നിർത്തി. ആവശ്യമുള്ളപ്പോൾ എന്നെ ടാപ്പ് ചെയ്യൂ."},
    "cancelled": {"en": "Okay, cancelled.", "ml": "ശരി, റദ്ദാക്കി."},
    "ok": {"en": "Okay.", "ml": "ശരി."},
    "yesno": {"en": "Please say yes or no.", "ml": "അതെ അല്ലെങ്കിൽ വേണ്ട എന്ന് പറയൂ."},
    "sorry": {"en": "Sorry, I didn't get that. You can say send email, call, click, or weather.",
              "ml": "ക്ഷമിക്കണം, മനസ്സിലായില്ല. ഇമെയിൽ അയക്കൂ, വിളിക്കൂ, ക്ലിക്ക്, അല്ലെങ്കിൽ കാലാവസ്ഥ എന്ന് പറയാം."},
    "sorry2": {"en": "Sorry?", "ml": "ക്ഷമിക്കണം?"},
    "help": {"en": "I can send email with Gmail, send WhatsApp and Telegram messages, make calls, "
                   "click, like, share and subscribe on the screen, scroll, open apps, read the "
                   "screen, and tell you the weather. I always ask before I do anything.",
             "ml": "ജിമെയിലിൽ ഇമെയിൽ അയക്കാനും, വാട്സ്ആപ്പ്, ടെലിഗ്രാം സന്ദേശങ്ങൾ അയക്കാനും, വിളിക്കാനും, "
                   "സ്ക്രീനിൽ ക്ലിക്ക്, ലൈക്ക്, ഷെയർ, സബ്സ്ക്രൈബ് ചെയ്യാനും, സ്ക്രോൾ ചെയ്യാനും, "
                   "ആപ്പുകൾ തുറക്കാനും, സ്ക്രീൻ വായിക്കാനും, കാലാവസ്ഥ പറയാനും എനിക്ക് കഴിയും. "
                   "എന്തെങ്കിലും ചെയ്യും മുമ്പ് ഞാൻ ചോദിക്കും."},
    "ask_email_to": {"en": "Who should I email? Say their name, or spell the Gmail ID.",
                     "ml": "ആർക്കാണ് ഇമെയിൽ അയക്കേണ്ടത്? പേര് പറയൂ, അല്ലെങ്കിൽ ജിമെയിൽ ഐഡി പറയൂ."},
    "bad_email": {"en": "I couldn't make an email address from that. Please say it again, like john dot doe at gmail dot com.",
                  "ml": "ആ ഇമെയിൽ ഐഡി മനസ്സിലായില്ല. ഒന്നുകൂടി പറയൂ, ഉദാഹരണം: john dot doe at gmail dot com."},
    "ask_subject": {"en": "What's the subject? Say skip for none.",
                    "ml": "വിഷയം എന്താണ്? വേണ്ടെങ്കിൽ സ്കിപ് എന്ന് പറയൂ."},
    "ask_body": {"en": "What should the email say?", "ml": "ഇമെയിലിൽ എന്താണ് എഴുതേണ്ടത്?"},
    "ask_msg_to": {"en": "Who should I message?", "ml": "ആർക്കാണ് സന്ദേശം അയക്കേണ്ടത്?"},
    "ask_msg_text": {"en": "What should I say?", "ml": "എന്താണ് അയക്കേണ്ടത്?"},
    "ask_call_to": {"en": "Who should I call?", "ml": "ആരെയാണ് വിളിക്കേണ്ടത്?"},
    "ask_click": {"en": "What should I click?", "ml": "എന്താണ് ക്ലിക്ക് ചെയ്യേണ്ടത്?"},
    "ask_app": {"en": "Which app should I open?", "ml": "ഏത് ആപ്പ് തുറക്കണം?"},
    "no_contact": {"en": "I couldn't find {x} in your contacts.",
                   "ml": "{x} നിങ്ങളുടെ കോൺടാക്റ്റുകളിൽ കണ്ടില്ല."},
    "no_phone": {"en": "{x} has no phone number saved.", "ml": "{x} ന് ഫോൺ നമ്പർ സേവ് ചെയ്തിട്ടില്ല."},
    "pick": {"en": "Which one: {x}?", "ml": "ഏതാണ്: {x}?"},
    "no_app": {"en": "I couldn't find an app called {x}.", "ml": "{x} എന്ന ആപ്പ് കണ്ടില്ല."},
    "no_screen": {"en": "I can't see the screen. Please turn on Jerry's screen access in Accessibility settings.",
                  "ml": "എനിക്ക് സ്ക്രീൻ കാണാൻ കഴിയുന്നില്ല. ആക്സസിബിലിറ്റി സെറ്റിംഗ്സിൽ ജെറിയുടെ സ്ക്രീൻ ആക്സസ് ഓൺ ചെയ്യൂ."},
    "no_target": {"en": "I couldn't find {x} on this screen.", "ml": "ഈ സ്ക്രീനിൽ {x} കണ്ടില്ല."},
    "going": {"en": "Okay, doing it.", "ml": "ശരി, ചെയ്യുന്നു."},
}


def tr(key, lang, **kw):
    s = T[key][lang]
    return s.format(**kw) if kw else s


# ---------------------------------------------------------------- results
def _out(type_, say="", lang="en", **kw):
    d = {"type": type_, "say": say, "lang": lang}
    d.update(kw)
    if say:
        _S["last_say"] = say
    return json.dumps(d, ensure_ascii=False)


def _say(key_or_text, lang, **kw):
    text = T[key_or_text][lang] if key_or_text in T else key_or_text
    if kw and key_or_text in T:
        text = text.format(**kw)
    return _out("say", text, lang)


def spoken_email(a):
    return (a.replace("@", " at ").replace(".", " dot ").replace("_", " underscore ")
            .replace("-", " dash "))


# ---------------------------------------------------------------- helpers
def _is_yes(t):
    return has_any(t, YES_W) and not has_any(t, NO_W)


def _is_no(t):
    return has_any(t, NO_W)


def _is_end(t):
    return t in {norm(x) for x in END_EXACT} or any(c in t for c in END_CONTAINS)


def _strip_wake(t):
    return re.sub(r"^(hey |ok |okay )?(jerry|ജെറി)\b[ ,]*", "", t).strip()


def _clean_name(t, extra=()):
    t = strip_words(t, list(extra) + FILLER)
    toks = []
    for tok in t.split():
        if is_ml(tok):
            for suf in sorted(MAL_SUFFIX, key=len, reverse=True):
                if tok.endswith(suf) and len(tok) - len(suf) >= 2:
                    tok = tok[: -len(suf)]
                    break
        toks.append(tok)
    return " ".join(toks).strip()


def spoken_to_email(raw):
    """'john dot doe at gmail dot com' -> 'john.doe@gmail.com' (spaces removed)."""
    s = norm(raw)
    if not s:
        return None
    s = re.sub(r"(?<!\w)at the rate( of)?(?!\w)", " @ ", s)
    for w in AT_ML:
        s = s.replace(norm(w), " @ ")
    out, seen_at = [], "@" in s
    for tok in s.split():
        if tok == "@" or ("@" in tok):
            out.append(tok)
            seen_at = True
        elif tok == "at" and not seen_at:
            out.append("@")
            seen_at = True
        elif tok in ("dot", "period", "point") or tok in [norm(x) for x in DOT_ML]:
            out.append(".")
        elif tok in ("underscore", "under", "അണ്ടർസ്കോർ"):
            out.append("_")
        elif tok in ("dash", "hyphen", "minus"):
            out.append("-")
        elif tok in [norm(x) for x in GMAIL_ML] or tok == "g-mail":
            out.append("gmail")
        elif tok in [norm(x) for x in COM_ML]:
            out.append("com")
        elif tok in DIGITS_EN:
            out.append(DIGITS_EN[tok])
        elif tok in DIGITS_ML:
            out.append(DIGITS_ML[tok])
        else:
            out.append(tok)
    j = "".join(out)
    if "@" not in j:
        m = re.match(r"^(.+?)(gmail|yahoo|outlook|hotmail|icloud|rediffmail)\.?(com|in|co\.in)$", j)
        if m:
            j = "%s@%s.%s" % (m.group(1), m.group(2), m.group(3))
    if "@" in j and re.fullmatch(r"[a-z0-9._%+\-]+@[a-z0-9\-]+(\.[a-z0-9\-]+)*\.[a-z]{2,}", j):
        return j
    return None


def _spoken_digits(t):
    out = []
    for tok in norm(t).split():
        if tok.isdigit():
            out.append(tok)
        elif tok in DIGITS_EN:
            out.append(DIGITS_EN[tok])
        elif tok in DIGITS_ML:
            out.append(DIGITS_ML[tok])
        elif tok in ("plus", "+"):
            out.append("+")
    j = "".join(out)
    return j if len(re.sub(r"\D", "", j)) >= 5 else None


def _find_contacts(query, need=None):
    """Return up to 3 ranked contacts [(score, contact)] that are a good match."""
    cs = [c for c in _ctx["contacts"] if (need is None or c.get(need))]
    if not cs or not query:
        return []
    ranked = rank(query, cs, key=lambda c: c.get("name", ""))
    if not ranked or ranked[0][0] < 0.62:
        return []
    best = ranked[0][0]
    seen, res = set(), []
    for s, c in ranked:
        if s < best - 0.08 or len(res) >= 3:
            break
        key = c.get("name", "").lower()
        if key in seen:
            continue
        seen.add(key)
        res.append((s, c))
    return res


# ---------------------------------------------------------------- confirm
def _confirm(action, summary_en, summary_ml, lang):
    _S["pending"] = action
    _S["wait"] = "confirm"
    action["lang"] = lang
    return _out("confirm", summary_ml if lang == "ml" else summary_en, lang, action=action)


def _finish_email(lang):
    s = _S["slots"]
    to, subj, body = s["to"], s.get("subject", ""), s["body"]
    sp = spoken_email(to)
    en = "Send an email to %s" % sp
    ml = "%s ലേക്ക് ഇമെയിൽ അയക്കട്ടെ" % sp
    if subj:
        en += ", subject %s" % subj
        ml += ", വിഷയം %s" % subj
    en += ", saying: %s. Shall I go ahead?" % body
    ml += ", സന്ദേശം: %s. ശരിയാണോ?" % body
    act = {"kind": "email", "to": to, "subject": subj, "body": body,
           "ok_say": "Email sent." if lang == "en" else "ഇമെയിൽ അയച്ചു.",
           "fail_say": "I opened Gmail but couldn't press send. Please tap send yourself."
           if lang == "en" else "ജിമെയിൽ തുറന്നു, പക്ഷേ സെൻഡ് അമർത്താൻ കഴിഞ്ഞില്ല. ദയവായി സെൻഡ് ടാപ്പ് ചെയ്യൂ."}
    return _confirm(act, en, ml, lang)


def _finish_msg(lang):
    s = _S["slots"]
    app = _S["intent"]  # whatsapp | telegram
    name, text = s["name"], s["text"]
    label = "WhatsApp" if app == "whatsapp" else "Telegram"
    en = "Send %s message to %s: %s. Confirm?" % (label, name, text)
    ml = "%s ന് %s സന്ദേശം അയക്കട്ടെ: %s. ശരിയാണോ?" % (name, "വാട്സ്ആപ്പ്" if app == "whatsapp" else "ടെലിഗ്രാം", text)
    act = {"kind": app, "name": name, "phone": s.get("phone", ""), "text": text,
           "alt_names": s.get("alt_names", []),
           "ok_say": "Message sent." if lang == "en" else "സന്ദേശം അയച്ചു.",
           "fail_say": "I couldn't finish sending in %s. Please check the screen." % label
           if lang == "en" else "%s ൽ അയക്കാൻ കഴിഞ്ഞില്ല. സ്ക്രീൻ പരിശോധിക്കൂ." % label}
    return _confirm(act, en, ml, lang)


def _finish_call(lang):
    s = _S["slots"]
    name = s["name"]
    act = {"kind": "call", "name": name, "phone": s["phone"],
           "ok_say": "Calling %s." % name if lang == "en" else "%s നെ വിളിക്കുന്നു." % name,
           "fail_say": "I couldn't start the call." if lang == "en" else "വിളിക്കാൻ കഴിഞ്ഞില്ല."}
    return _confirm(act, "Call %s?" % name, "%s നെ വിളിക്കട്ടെ?" % name, lang)


# ---------------------------------------------------------------- slot machinery
def _begin(intent, lang, **slots):
    _S["intent"] = intent
    _S["slots"] = dict(slots)
    _S["lang"] = lang
    return _advance()


def _advance():
    """Ask for the next missing slot, or move to confirmation."""
    intent, s, lang = _S["intent"], _S["slots"], _S["lang"]
    if intent == "email":
        if not s.get("to"):
            _S["wait"] = "email_to"
            return _say("ask_email_to", lang)
        if "subject" not in s:
            _S["wait"] = "email_subject"
            return _say("ask_subject", lang)
        if not s.get("body"):
            _S["wait"] = "email_body"
            return _say("ask_body", lang)
        return _finish_email(lang)
    if intent in ("whatsapp", "telegram"):
        if not s.get("name"):
            _S["wait"] = "msg_to"
            return _say("ask_msg_to", lang)
        if not s.get("text"):
            _S["wait"] = "msg_text"
            return _say("ask_msg_text", lang)
        return _finish_msg(lang)
    if intent == "call":
        if not s.get("phone"):
            _S["wait"] = "call_to"
            return _say("ask_call_to", lang)
        return _finish_call(lang)
    if intent in ("click",) or intent in OPS:
        if not s.get("target") and intent == "click":
            _S["wait"] = "click_target"
            return _say("ask_click", lang)
        return _out("screen", "", lang, op=intent, target=s.get("target", ""))
    if intent == "open":
        if not s.get("target"):
            _S["wait"] = "app_name"
            return _say("ask_app", lang)
        return _open_app(s["target"], lang)
    reset()
    return _say("ok", lang)


def _resolve_person(raw, lang, need, soft=False):
    """Resolve spoken name -> contact. Returns (contact|None, response_json|None).

    soft=True: when nothing matches, return (None, None) and keep the flow alive."""
    found = _find_contacts(raw, need=need)
    if not found and soft:
        return None, None
    if not found:
        anyc = _find_contacts(raw)
        if anyc and need:
            return None, _out_end(_say("no_phone", lang, x=anyc[0][1]["name"]))
        return None, _out_end(_say("no_contact", lang, x=raw))
    if len(found) > 1 and found[0][0] < 0.97:
        _S["cands"] = [c for _, c in found]
        _S["wait"] = "pick"
        names = (" ഓ " if lang == "ml" else " or ").join(c["name"] for c in _S["cands"])
        return None, _say("pick", lang, x=names)
    return found[0][1], None


def _out_end(resp):
    """Abort the current flow after a failure message."""
    w = _S["wait"]
    reset()
    return resp


def _apply_contact(contact, lang):
    intent, s = _S["intent"], _S["slots"]
    if intent == "email":
        if not contact.get("email"):
            _S["wait"] = "email_to"
            return _say("ask_email_to", lang)
        s["to"] = contact["email"].lower()
    elif intent in ("whatsapp", "telegram"):
        s["name"] = contact["name"]
        s["phone"] = contact.get("phone", "")
        s["alt_names"] = list({contact["name"], translit(contact["name"])})
    elif intent == "call":
        s["name"] = contact["name"]
        s["phone"] = contact["phone"]
    return _advance()


# ---------------------------------------------------------------- app opening
def _open_app(target, lang):
    apps = _ctx["apps"]
    best = rank(target, apps, key=lambda a: a.get("label", ""))
    if not best or best[0][0] < 0.68:
        reset()
        return _say("no_app", lang, x=target)
    app = best[0][1]
    act = {"kind": "open_app", "package": app["pkg"], "label": app["label"],
           "ok_say": "Opening %s." % app["label"] if lang == "en" else "%s തുറക്കുന്നു." % app["label"],
           "fail_say": "I couldn't open it." if lang == "en" else "തുറക്കാൻ കഴിഞ്ഞില്ല."}
    reset()
    return _out("execute", act["ok_say"], lang, action=act)


# ---------------------------------------------------------------- main entry
def handle(text):
    raw = text or ""
    t = _strip_wake(norm(raw))
    if not t:
        return _out("noop")
    ml_now = is_ml(raw)
    lang = "ml" if ml_now else "en"
    wait = _S["wait"]
    if wait:
        lang = _S["lang"]

    # --- global: end the listening session
    if _is_end(t):
        reset()
        return _out("end", tr("bye", "ml" if ml_now else lang), "ml" if ml_now else lang)

    # --- waiting for something specific
    if wait == "confirm":
        if _is_no(t):
            reset()
            return _say("cancelled", lang)
        if _is_yes(t):
            act = _S["pending"]
            reset()
            return _out("execute", tr("going", lang), lang, action=act)
        return _say("yesno", lang)

    if wait == "pick":
        ranked = rank(t, _S["cands"], key=lambda c: c["name"])
        if ranked and ranked[0][0] >= 0.55:
            _S["wait"] = None
            c = ranked[0][1]
            _S["cands"] = []
            return _apply_contact(c, lang)
        if _is_no(t):
            reset()
            return _say("cancelled", lang)
        return _say("pick", lang, x=", ".join(c["name"] for c in _S["cands"]))

    if wait:
        if _is_no(t) and len(t.split()) <= 3 and wait != "email_subject":
            reset()
            return _say("cancelled", lang)
        _S["wait"] = None
        s = _S["slots"]
        if wait == "email_to":
            addr = spoken_to_email(raw)
            if addr:
                s["to"] = addr
                return _advance()
            name = _clean_name(t, EMAIL_W + SEND_W)
            contact, resp = _resolve_person(name, lang, need="email", soft=True) if name else (None, None)
            if resp:
                return resp
            if contact:
                return _apply_contact(contact, lang)
            _S["wait"] = "email_to"
            return _say("bad_email", lang)
        if wait == "email_subject":
            s["subject"] = "" if has_any(t, SKIP_W) and len(t.split()) <= 3 else raw.strip()
            return _advance()
        if wait == "email_body":
            s["body"] = raw.strip()
            return _advance()
        if wait == "msg_to":
            contact, resp = _resolve_person(_clean_name(t), lang, need="phone")
            if resp:
                return resp
            return _apply_contact(contact, lang)
        if wait == "msg_text":
            s["text"] = raw.strip()
            return _advance()
        if wait == "call_to":
            digits = _spoken_digits(raw)
            if digits:
                s.update(name=digits, phone=digits)
                return _advance()
            contact, resp = _resolve_person(_clean_name(t, CALL_W), lang, need="phone")
            if resp:
                return resp
            return _apply_contact(contact, lang)
        if wait == "click_target":
            s["target"] = _clean_name(t, CLICK_W)
            return _advance()
        if wait == "app_name":
            s["target"] = _clean_name(t, OPEN_W)
            return _advance()

    # --- fresh command
    return _route(raw, t, lang)


def _route(raw, t, lang):
    # confirmations/cancels with nothing pending
    if t in ("yes", "ok", "okay", "അതെ", "ശരി") or (_is_no(t) and len(t.split()) <= 2):
        return _say("ok", lang)

    if has_any(t, REPEAT_W):
        return _out("say", _S["last_say"] or tr("ok", lang), lang)
    if has_any(t, HELP_W):
        return _say("help", lang)

    is_email = has_any(t, EMAIL_W)
    is_call = has_any(t, CALL_W)
    is_send = has_any(t, SEND_W)
    is_wa = has_any(t, WA_W)
    is_tg = has_any(t, TG_W)

    if is_email:
        return _parse_email(raw, t, lang)
    if is_call and not is_send and not is_wa and not is_tg:
        return _parse_call(raw, t, lang)
    if is_wa or is_tg or (is_send and not is_call and not has_any(t, OPEN_W)):
        return _parse_msg("telegram" if is_tg and not is_wa else "whatsapp", raw, t, lang)
    if is_call:
        return _parse_call(raw, t, lang)

    if has_any(t, READ_W):
        return _out("screen", "", lang, op="read", target="")
    for op, words in OP_WORDS.items():
        if has_any(t, words) and len(t.split()) <= 7:
            return _begin(op, lang, target=_clean_name(strip_words(t, words)))
    if has_any(t, CLICK_W):
        return _begin("click", lang, target=_clean_name(t, CLICK_W))

    if has_any(t, BACK_W) and len(t.split()) <= 3:
        return _simple_action({"kind": "back"}, "Going back." if lang == "en" else "പിന്നോട്ട് പോകുന്നു.", lang)
    if has_any(t, HOME_W) and len(t.split()) <= 3:
        return _simple_action({"kind": "home"}, "Going home." if lang == "en" else "ഹോമിലേക്ക് പോകുന്നു.", lang)

    d = _scroll_dir(t)
    if d:
        return _simple_action({"kind": "scroll", "dir": d}, "", lang)

    if has_any(t, OPEN_W):
        target = _clean_name(t, OPEN_W)
        return _begin("open", lang, target=target)

    if has_any(t, WEATHER_W):
        return _out("weather", "", lang)
    if has_any(t, TIME_W):
        return _out("say", time.strftime("It's %I:%M %p." if lang == "en" else "സമയം %I:%M %p ആണ്."), lang)
    if has_any(t, DATE_W):
        return _out("say", time.strftime("Today is %A, %d %B." if lang == "en" else "ഇന്ന് %d %B, %A ആണ്."), lang)

    if t in {norm(x) for x in HELLO_W} or (len(t.split()) <= 2 and has_any(t, HELLO_W)):
        return _say("hello", lang)

    _S["misses"] += 1
    return _say("sorry" if _S["misses"] == 1 else "sorry2", lang)


def _simple_action(action, say, lang):
    action["ok_say"] = say
    action["lang"] = lang
    action["fail_say"] = "I couldn't do that." if lang == "en" else "അത് ചെയ്യാൻ കഴിഞ്ഞില്ല."
    return _out("execute", say, lang, action=action)


def _scroll_dir(t):
    if has_any(t, NEXT_W) and len(t.split()) <= 3:
        return "down"
    if has_any(t, PREV_W) and len(t.split()) <= 3:
        return "up"
    if has_any(t, SCROLL_W) or has_any(t, DOWN_W + UP_W + LEFT_W + RIGHT_W) and len(t.split()) <= 3:
        for d, w in (("down", DOWN_W), ("up", UP_W), ("left", LEFT_W), ("right", RIGHT_W)):
            if has_any(t, w):
                return d
        if has_any(t, SCROLL_W):
            return "down"
    return None


# ---------------------------------------------------------------- parsers
def _parse_email(raw, t, lang):
    slots = {}
    m_body = re.search(r"(?:saying|that says|body|telling him|telling her|message is|message)\s+(.+)$", t)
    head = t
    if m_body:
        slots["body"] = _tail(raw, m_body.group(1))
        head = t[: m_body.start()]
    m_sub = re.search(r"subject\s+(.+)$", head)
    if m_sub:
        slots["subject"] = _tail(raw, m_sub.group(1), at_end=False)
        head = head[: m_sub.start()]
    if "body" in slots and "subject" not in slots:
        slots["subject"] = ""
    m_to = (re.search(r"(?<!\w)to\s+(.+)$", head)
            or re.search(r"(?<!\w)(?:email|e-mail|mail|gmail)\s+(.+)$", head))
    cand = m_to.group(1) if m_to else ""
    _S["intent"], _S["slots"], _S["lang"] = "email", slots, lang
    if cand:
        addr = spoken_to_email(cand)
        if addr:
            slots["to"] = addr
        else:
            name = _clean_name(cand, EMAIL_W + SEND_W)
            if name and _ctx["contacts"]:
                contact, resp = _resolve_person(name, lang, need="email", soft=True)
                if resp:
                    return resp
                if contact:
                    return _apply_contact(contact, lang)
    return _advance()


def _tail(raw, tail_norm, at_end=True):
    """Recover original-cased text (with punctuation) for a phrase found in normalised text."""
    idx = raw.lower().find(tail_norm.lower())
    if idx >= 0:
        return raw[idx: idx + len(tail_norm)].strip()
    words = tail_norm.split()
    raw_words = raw.split()
    if at_end and len(raw_words) >= len(words):
        return " ".join(raw_words[-len(words):]).strip()
    return tail_norm


def _parse_msg(app, raw, t, lang):
    slots = {}
    work = strip_words(t, WA_W + TG_W + ["send", "msg", "text", "sms"])
    m = re.search(r"(?:to|for)\s+(?P<name>.+?)\s+(?:saying|says|say|that says|that|message|:)\s+(?P<text>.+)$", t)
    if not m:
        m = re.search(r"^(?:message|text|msg)\s+(?P<name>\S+(?:\s\S+)?)\s+(?:saying|says|say|that|:)\s+(?P<text>.+)$",
                      strip_words(t, WA_W + TG_W + ["send"]))
    name = text = ""
    if m:
        name = _clean_name(m.group("name"), WA_W + TG_W + SEND_W)
        text = _tail(raw, m.group("text"))
    elif "എന്ന്" in t:
        before = strip_words(t.split("എന്ന്")[0], WA_W + TG_W + SEND_W + FILLER)
        toks = before.split()
        if len(toks) >= 2:
            name = _clean_name(toks[0])
            text = " ".join(toks[1:])
    else:
        name = _clean_name(work, SEND_W + ["to", "ലേക്ക്"])
        if len(name.split()) > 3:
            name = ""
    if name and _ctx["contacts"]:
        _S["intent"], _S["slots"], _S["lang"] = app, ({"text": text} if text else {}), lang
        contact, resp = _resolve_person(name, lang, need="phone")
        if resp:
            return resp
        return _apply_contact(contact, lang)
    if name:
        slots["name"] = name
    if text:
        slots["text"] = text
    return _begin(app, lang, **slots)


def _parse_call(raw, t, lang):
    digits = _spoken_digits(raw)
    if digits:
        _S["intent"], _S["slots"], _S["lang"] = "call", {"name": digits, "phone": digits}, lang
        return _advance()
    name = _clean_name(t, CALL_W + SEND_W)
    if name and _ctx["contacts"]:
        _S["intent"], _S["slots"], _S["lang"] = "call", {}, lang
        contact, resp = _resolve_person(name, lang, need="phone")
        if resp:
            return resp
        return _apply_contact(contact, lang)
    return _begin("call", lang)


# ---------------------------------------------------------------- screen
def _label(n):
    return (n.get("t") or n.get("d") or "").strip()


def _label_score(wanted, neg, label):
    lab = norm(label)
    if not lab:
        return 0.0
    for ng in neg:
        if has_word(lab, norm(ng)):
            return 0.0
    best = 0.0
    for w in wanted:
        wn = norm(w)
        if not wn:
            continue
        if lab == wn:
            s = 1.0
        elif has_word(lab, wn):
            s = 0.9 * (0.85 + 0.15 * min(1.0, len(wn) / max(1, len(lab))))
        else:
            sc = score(w, label)
            s = sc * 0.85 if sc >= 0.75 else 0.0
        best = max(best, s)
    return best


def handle_screen(op, target, nodes_json, app_label=""):
    lang = _S["lang"] if _S.get("intent") else ("ml" if is_ml(target) else "en")
    try:
        nodes = json.loads(nodes_json)
    except Exception:
        nodes = []
    if op == "read":
        return describe_screen(nodes, app_label, lang)
    if not nodes:
        reset()
        return _say("no_screen", lang)
    wanted, neg = [], []
    if op in OPS:
        wanted = list(OPS[op]["w"])
        neg = OPS[op]["neg"]
    if target:
        wanted.append(target)
    best, best_s = None, 0.0
    for n in nodes:
        lab = _label(n)
        s = _label_score(wanted, neg, lab)
        if s <= 0:
            continue
        if n.get("c"):
            s += 0.05
        if s > best_s:
            best, best_s = n, s
    if not best or best_s < 0.6:
        reset()
        return _say("no_target", lang, x=target or op)
    label = _label(best)
    act = {"kind": "ui_click", "label": label, "op": op,
           "ok_say": "Done." if lang == "en" else "ശരി, ചെയ്തു.",
           "fail_say": "I couldn't press it." if lang == "en" else "അത് അമർത്താൻ കഴിഞ്ഞില്ല.",
           "lang": lang}
    verb_en = {"like": "Like it", "share": "Share it", "subscribe": "Subscribe", "follow": "Follow"}.get(op, "Click")
    verb_ml = {"like": "ലൈക്ക് ചെയ്യട്ടെ", "share": "ഷെയർ ചെയ്യട്ടെ", "subscribe": "സബ്സ്ക്രൈബ് ചെയ്യട്ടെ",
               "follow": "ഫോളോ ചെയ്യട്ടെ"}.get(op)
    if _cfg.get("confirm_screen", True):
        if op == "click" or not verb_ml:
            en = "Click %s?" % label
            ml = "%s ക്ലിക്ക് ചെയ്യട്ടെ?" % label
        else:
            en = "%s? I found the button %s." % (verb_en, label)
            ml = "%s? %s ബട്ടൺ കണ്ടു." % (verb_ml, label)
        _S["lang"] = lang
        return _confirm(act, en, ml, lang)
    reset()
    return _out("execute", tr("going", lang), lang, action=act)


def describe_screen(nodes, app_label, lang):
    if not nodes:
        reset()
        return _say("no_screen", lang)
    texts, buttons, seen = [], [], set()
    for n in nodes:
        lab = _label(n)
        if not lab or len(lab) > 90:
            continue
        k = lab.lower()
        if k in seen:
            continue
        seen.add(k)
        if n.get("c") and not n.get("e"):
            buttons.append(lab)
        elif n.get("t"):
            texts.append(lab)
    texts = texts[:8]
    buttons = buttons[:8]
    app = app_label or ("this app" if lang == "en" else "ഈ ആപ്പ്")
    if lang == "ml":
        s = "നിങ്ങൾ %s ലാണ്. " % app
        if texts:
            s += "സ്ക്രീനിൽ കാണുന്നത്: " + ", ".join(texts) + ". "
        if buttons:
            s += "ടാപ്പ് ചെയ്യാവുന്നവ: " + ", ".join(buttons) + "."
    else:
        s = "You're in %s. " % app
        if texts:
            s += "I can see: " + ", ".join(texts) + ". "
        if buttons:
            s += "You can tap: " + ", ".join(buttons) + "."
    reset()
    return _out("say", s.strip(), lang)
