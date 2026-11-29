"""Jerry's manner: different wordings, small talk, short openers. Pure Python, no network."""
import random
import time

_last = {}
_rng = random.Random()


def seed(n):
    _rng.seed(n)


def pick(key, options):
    """A random option, never the same one twice in a row for the same key."""
    if not options:
        return ""
    if len(options) == 1:
        return options[0]
    choices = [o for o in options if o != _last.get(key)] or options
    c = _rng.choice(choices)
    _last[key] = c
    return c


# ---- the same answer in different words (keyed by the base wording used elsewhere in brain.py)
VARIANTS = {
    "en": {
        "Okay.": ["Okay.", "Sure.", "Alright.", "Done.", "Got it."],
        "Okay, cancelled.": ["Okay, cancelled.", "No problem, I've cancelled it.", "Alright, forget that one.", "Cancelled."],
        "Sorry?": ["Sorry?", "Sorry, say that again?", "Hmm, could you repeat that?", "I missed that."],
        "Hi, I'm listening.": ["Hi, I'm listening.", "Hey! I'm here.", "Hi there, what can I do?", "Yes? I'm listening."],
        "Please say yes or no.": ["Please say yes or no.", "Just yes or no, please.", "Is that a yes or a no?"],
    },
    "ml": {
        "ശരി.": ["ശരി.", "ഓക്കേ.", "ശരി, ചെയ്യാം.", "ആയി."],
        "ശരി, റദ്ദാക്കി.": ["ശരി, റദ്ദാക്കി.", "സാരമില്ല, ഒഴിവാക്കി.", "ശരി, വേണ്ട."],
        "ക്ഷമിക്കണം?": ["ക്ഷമിക്കണം?", "ഒന്നുകൂടി പറയാമോ?", "മനസ്സിലായില്ല, ഒന്നുകൂടി പറയൂ."],
        "ഹായ്, ഞാൻ കേൾക്കുന്നുണ്ട്.": ["ഹായ്, ഞാൻ കേൾക്കുന്നുണ്ട്.", "ഹായ്! ഞാൻ ഇവിടെയുണ്ട്.", "പറയൂ, എന്ത് ചെയ്യണം?"],
        "അതെ അല്ലെങ്കിൽ വേണ്ട എന്ന് പറയൂ.": ["അതെ അല്ലെങ്കിൽ വേണ്ട എന്ന് പറയൂ.", "അതെ എന്നോ വേണ്ട എന്നോ പറഞ്ഞാൽ മതി."],
    },
}


def vary(text, lang):
    opts = VARIANTS.get(lang, {}).get(text)
    return pick("v:" + text, opts) if opts else text


# ---- a short spoken opener before Jerry does something (so it sounds like it heard you)
OPENERS = {
    "en": ["Sure.", "Okay.", "On it.", "Alright.", "One sec.", "Sure thing."],
    "ml": ["ശരി.", "ഓക്കേ.", "ഇതാ ചെയ്യുന്നു.", "ഒരു നിമിഷം."],
}
OPENER_KINDS = {"open_app", "plan", "play_video", "micam", "web_search", "toggle", "alarm", "timer",
                "install", "colors", "click_color", "tap_at", "airhand"}


def opener(kind, lang):
    """Sometimes (about half the time) an opener, else ''."""
    if kind not in OPENER_KINDS or _rng.random() > 0.5:
        return ""
    return pick("op", OPENERS.get(lang, OPENERS["en"]))


# ---- small talk
def _part_of_day():
    h = time.localtime().tm_hour
    return "morning" if h < 12 else "afternoon" if h < 17 else "evening" if h < 21 else "night"


JOKES_EN = [
    "Why did the phone go to the doctor? It lost its signal.",
    "I told my battery a joke. It said it wasn't charged up for that.",
    "Why was the computer cold? It left its Windows open.",
    "What do you call a phone that sings? A Cell-ine Dion.",
]
JOKES_ML = [
    "ഫോൺ എന്തിനാ ഡോക്ടറുടെ അടുത്ത് പോയത്? സിഗ്നൽ പോയതുകൊണ്ട്.",
    "ബാറ്ററിയോട് ഞാൻ ഒരു തമാശ പറഞ്ഞു. അത് പറഞ്ഞു, ചാർജ് ഇല്ല ചിരിക്കാൻ.",
]


def _has(t, words):
    return any(w in t for w in words)


def smalltalk(t, lang, name="Sai", top_app=""):
    """Returns (reply, offer_command_or_None) or None when t is not small talk. t is already lower-cased."""
    n = name or "Sai"
    en = lang != "ml"
    t = squeeze(t)
    w = t.split()

    if _has(t, ["how are you", "how r u", "how do you do", "how's it going", "hows it going", "how are u", "സുഖമാണോ", "സുഖമല്ലേ"]):
        return (pick("how", ["I'm doing great, thanks for asking. How about you, %s?" % n, "All good here! What's up?",
                             "Pretty good. Ready when you are."]) if en else
                pick("how_ml", ["സുഖമാണ്, നന്ദി. നിങ്ങൾക്കോ, %s?" % n, "ഇവിടെ എല്ലാം ഓക്കേ! എന്താ വിശേഷം?"]), None)
    if _has(t, ["thank you", "thanks", "thank u", "thx", "നന്ദി"]):
        return (pick("thx", ["You're welcome!", "Anytime, %s." % n, "Happy to help.", "No problem at all."]) if en else
                pick("thx_ml", ["സ്വാഗതം!", "ഒരു പ്രശ്നവുമില്ല, %s." % n, "സന്തോഷം."]), None)
    for key, word in [("morning", "good morning"), ("afternoon", "good afternoon"), ("evening", "good evening")]:
        if word in t and len(w) <= 4:
            part = _part_of_day()
            extra = {"morning": " Hope you slept well.", "afternoon": " How's your day going?", "evening": " How was your day?",
                     "night": " It's quite late."}[part]
            return ((word.title() + ", %s!" % n) + extra if en else "ഗുഡ് %s, %s!" % (
                {"morning": "മോർണിംഗ്", "afternoon": "ആഫ്റ്റർനൂൺ", "evening": "ഈവനിംഗ്"}[key], n), None)
    if "good night" in t or "ഗുഡ് നൈറ്റ്" in t:
        return ("Good night, %s. Sleep well." % n if en else "ഗുഡ് നൈറ്റ്, %s. സുഖമായി ഉറങ്ങൂ." % n, None)
    if _has(t, ["what's up", "whats up", "sup", "എന്താ വിശേഷം", "എന്തുണ്ട് വിശേഷം"]):
        return ("Not much, just here for you. What do you need?" if en else "വിശേഷം ഒന്നുമില്ല, നിങ്ങളെ സഹായിക്കാൻ ഇവിടെയുണ്ട്. എന്താ വേണ്ടത്?", None)
    if _has(t, ["who are you", "what are you", "your name", "what's your name", "നിന്റെ പേര്", "നിങ്ങളുടെ പേര്", "ആരാണ് നീ"]):
        return ("I'm Jerry, your voice assistant. I live on your phone and do things for you." if en else
                "ഞാൻ ജെറി, നിങ്ങളുടെ വോയ്സ് അസിസ്റ്റന്റ്. നിങ്ങളുടെ ഫോണിൽ തന്നെയാണ് എന്റെ വീട്.", None)
    if _has(t, ["who made you", "who created you", "who built you", "who is your creator", "ആരാണ് ഉണ്ടാക്കിയത്"]):
        return ("%s and Tech Mallu put me together, with a lot of testing." % n if en else "%s ഉം ടെക് മല്ലുവും ചേർന്നാണ് എന്നെ ഉണ്ടാക്കിയത്." % n, None)
    if _has(t, ["are you there", "you there", "can you hear me", "ഉണ്ടോ ജെറി", "കേൾക്കുന്നുണ്ടോ"]):
        return ("Yes, I'm right here." if en else "ഉണ്ട്, ഞാൻ ഇവിടെയുണ്ട്.", None)
    if _has(t, ["joke", "make me laugh", "funny", "തമാശ"]):
        return (pick("joke", JOKES_EN) if en else pick("joke_ml", JOKES_ML), None)
    if _has(t, ["i'm bored", "im bored", "i am bored", "bored", "ബോറടിക്കുന്നു"]):
        offer = "open youtube" if not top_app else "open " + top_app
        shown = top_app or "YouTube"
        return ("Let's fix that. Want me to open %s?" % shown if en else "നമുക്ക് ശരിയാക്കാം. %s തുറക്കണോ?" % shown, offer)
    if _has(t, ["i'm tired", "im tired", "i am tired", "sleepy", "ക്ഷീണം", "ഉറക്കം വരുന്നു"]):
        return ("Sounds like you need a break, %s. Want me to set an alarm so you can rest?" % n if en else
                "ഒരു വിശ്രമം വേണ്ടതുപോലുണ്ട്, %s. വിശ്രമിക്കാൻ ഒരു അലാറം വെക്കണോ?" % n, "set alarm")
    if _has(t, ["i'm sad", "im sad", "i feel sad", "i am sad", "feeling low", "i'm upset", "വിഷമം", "സങ്കടം"]):
        return ("I'm sorry you're feeling that way, %s. I'm here to listen. Talking to someone you trust can really help too." % n if en else
                "അത് കേട്ടതിൽ വിഷമമുണ്ട്, %s. ഞാൻ കേൾക്കാൻ ഇവിടെയുണ്ട്. വിശ്വസ്തനായ ആരോടെങ്കിലും സംസാരിക്കുന്നതും സഹായിക്കും." % n, None)
    if _has(t, ["i love you", "love you jerry"]):
        return ("That's kind of you, %s. I'm glad to be useful." % n if en else "നന്ദി, %s. സഹായിക്കാൻ കഴിയുന്നതിൽ സന്തോഷം." % n, None)
    if _has(t, ["you're great", "youre great", "good job", "well done", "you are smart", "nice work", "super jerry", "അടിപൊളി"]):
        return (pick("praise", ["Thanks, %s! That made my day." % n, "Glad that worked for you.", "Thank you, I try my best."]) if en else
                "നന്ദി, %s! സന്തോഷം." % n, None)
    if _has(t, ["i'm sorry", "im sorry", "my bad", "sorry jerry"]):
        return ("No worries at all." if en else "സാരമില്ല.", None)
    if _has(t, ["flip a coin", "toss a coin", "heads or tails", "നാണയം"]):
        return (("It's %s." % _rng.choice(["heads", "tails"])) if en else ("%s വന്നു." % _rng.choice(["തല", "വാൽ"])), None)
    if _has(t, ["roll a dice", "roll a die", "roll the dice", "ഡൈസ്"]):
        return (("You rolled a %d." % _rng.randint(1, 6)) if en else ("%d വന്നു." % _rng.randint(1, 6)), None)
    if _has(t, ["how old are you"]):
        return ("I'm brand new, so still learning every day." if en else "ഞാൻ പുതിയതാണ്, ഓരോ ദിവസവും പഠിക്കുന്നു.", None)
    if _has(t, ["where are you from", "where do you live"]):
        return ("I live inside your phone, so wherever you are." if en else "ഞാൻ നിങ്ങളുടെ ഫോണിനുള്ളിലാണ്, അതായത് നിങ്ങൾ എവിടെയാണോ അവിടെ.", None)
    if _has(t, ["can you sing", "sing a song", "sing for me"]):
        return ("I can't sing, but I can play a song for you. Tell me which one." if en else "എനിക്ക് പാടാൻ അറിയില്ല, പക്ഷേ പാട്ട് വെക്കാം. ഏത് പാട്ട് വേണം?", None)
    return None


# ---- the larger set of chat pairs (chat_data.py)
import re as _re

_NORM_DROP = _re.compile(r"\b(hey|hi)?\s*jerry\b|\bplease\b|\bcan you\b")


def squeeze(t):
    """Lower-case, drop punctuation and glue contractions: "i'm" and "i m" both become "im"."""
    t = (t or "").lower().replace("\u2019", "'")
    t = _re.sub(r"(\w)'(\w)", r"\1\2", t)
    t = _re.sub(r"[^\w\s\u0D00-\u0D7F]", " ", t)
    t = _re.sub(r"\b(\w+) (s|m|re|ll|ve|d|t)\b", r"\1\2", t)
    return _re.sub(r"\s+", " ", t).strip()


def _norm(t):
    return _re.sub(r"\s+", " ", _NORM_DROP.sub(" ", squeeze(t))).strip()


_INDEX = None


def dataset_reply(t):
    """A reply for a phrase in chat_data.PAIRS (exact match after tidying), or None."""
    global _INDEX
    if _INDEX is None:
        try:
            import chat_data
            _INDEX = {}
            for k, v in chat_data.PAIRS.items():
                _INDEX.setdefault(_norm(k), []).extend(v)
        except Exception:
            _INDEX = {}
    opts = _INDEX.get(_norm(t))
    return pick("ds:" + _norm(t), opts) if opts else None
