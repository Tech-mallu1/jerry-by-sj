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

import memory
import mind
import persona
import career
import cyber_tutor
import skills100
import skills200
import phones
import phonetools
import teach
import people
import shopapp
import shop
import gemini
import echo
import claude
import aimode
import qa
import ghpush
import library
import voicelock
import screenhash
import skillcard
import flowchart
import dork
import reminder
import phototools
import tvremote
import calc
import jyotish
import jobhunt
import modes
import psc
import tgbot
import gmailscan
import ops

from jerry_text import (has_any, has_word, is_ml, norm, phon, rank, score,
                        strip_words, translit)

# ---------------------------------------------------------------- state
_cfg = {"confirm_screen": True, "name": "Sai", "auto": False}
_ctx = {"contacts": [], "apps": []}
_S = {}


def reset():
    """End the current flow (typing mode survives; use reset_all for a new session)."""
    typing = _S.get("typing", False)
    typed = _S.get("typed", False) and typing
    auto = _S.get("autoscroll")
    _S.clear()
    _S.update(wait=None, intent=None, slots={}, pending=None, lang="en",
              misses=0, last_say="", cands=[], typing=typing, autoscroll=auto, typed=typed)
    return "ok"


def reset_all():
    _S.clear()
    reset()
    _S["typing"] = False
    _S["autoscroll"] = None
    try:
        gemini.reset()
        echo.reset()
    except NameError:
        pass
    return "ok"


reset_all()


def configure(cfg_json):
    try:
        _cfg.update(json.loads(cfg_json))
    except Exception:
        pass
    if _cfg.get("store"):
        memory.init(_cfg["store"])
    if _cfg.get("store"):
        try:
            psc.init(_cfg["store"] + ".psc.json")
            tgbot.init(_cfg["store"] + ".nums.json")
            jyotish.init(_cfg["store"] + ".jyotish.json")
            modes.init(_cfg["store"] + ".learning.json")
        except Exception:
            pass
    if _cfg.get("lib"):
        try:
            library.use(_cfg["lib"])
        except Exception:
            pass
    return "ok"


def set_state(pkg, media, battery):
    """Called by the app before each command: which app is in front, is media playing, battery level."""
    memory.set_state(mind.key_for_pkg(pkg or "") or "", media, battery)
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
    "play": dict(w=["play", "play video", "resume", "play button", "പ്ലേ"],
                 neg=["playlist", "playlists", "playing", "player", "play store", "play next", "play all",
                      "replay", "display"]),
    "pause": dict(w=["pause", "pause video", "pause button", "പോസ്"], neg=["paused"]),
}
for _op, _w in mind.OP_VOCAB.items():
    if _op not in OPS:
        OPS[_op] = dict(w=list(_w), neg=mind.OP_NEG.get(_op, []))
QUIET_OPS = {"play", "pause", "fullscreen", "captions", "forward", "rewind"}      # never need a confirmation
OP_WORDS = {
    "like": ["like", "ലൈക്ക്", "ലൈക്"],
    "share": ["share", "ഷെയർ"],
    "subscribe": ["subscribe", "സബ്സ്ക്രൈബ്", "സബ്സ്ക്രൈബ"],
    "follow": ["follow", "ഫോളോ"],
    "play": ["play", "resume", "പ്ലേ"],
    "pause": ["pause", "പോസ്"],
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



# ---------------------------------------------------------------- v0.2 vocabulary
TYPE_W = ["type", "write", "dictate", "enter text", "ടൈപ്പ്", "എഴുതൂ", "എഴുതുക", "എഴുത്"]
TYPING_ON = ["start typing", "typing mode", "dictation mode", "start dictation", "ടൈപ്പിംഗ് മോഡ്",
             "ടൈപ്പിംഗ് തുടങ്ങ"]
TYPING_OFF = ["stop typing", "done typing", "end typing", "stop dictation", "typing off", "typing mode off",
              "ടൈപ്പിംഗ് നിർത്ത"]
ENTER_W = ["press enter", "hit enter", "press search", "press go", "enter key", "submit it", "hit the enter", "press the enter",
           "hit return", "press return", "tap enter", "hit search", "search it", "hit go",
           "എന്റർ അമർത്ത"]
CLEAR_W = ["clear text", "clear the text", "delete all text", "erase text", "clear field",
           "ടെക്സ്റ്റ് മായ്ക്ക"]
ALARM_W = ["alarm", "alarms", "wake me", "wake up call", "അലാറം", "ഉണർത്ത", "വിളിച്ചുണർത്ത"]
TIMER_W = ["timer", "ടൈമർ"]
ALARM_LIST_W = ["what alarms", "list alarms", "my alarms", "show alarms", "alarms do i have",
                "how many alarms", "next alarm", "alarms set", "alarm timings", "alarm times", "alarms are set",
                "check alarm", "check my alarm", "any alarms", "alarms i have", "when is my alarm",
                "what time is my alarm", "alarm is set", "alarms are there",
                "അലാറങ്ങൾ ഏതൊക്കെ"]
ALARM_CLEAR_W = ["cancel alarm", "delete alarm", "remove alarm", "cancel all alarms",
                 "delete all alarms", "clear alarms", "cancel my alarm", "അലാറം റദ്ദാക്ക",
                 "അലാറം ഡിലീറ്റ്"]
INSTALL_W = ["install", "download app", "get the app", "ഇൻസ്റ്റാൾ", "ഡൗൺലോഡ് ചെയ്യ"]
SEARCH_W = ["google", "search for", "search", "look up", "ഗൂഗിൾ", "തിരയ", "സെർച്ച്"]
DOUBLE_W = ["double tap", "double click", "double-tap", "ഡബിൾ ടാപ്പ്"]
RECENTS_W = ["recent apps", "recents", "app switcher", "റീസെന്റ്"]
SWIPE_TR_W = ["swipe from top right", "swipe from the top right", "swipe top right", "swipe down from top right",
              "top right swipe", "pull down from top right", "control center", "control centre", "quick settings",
              "quick setting panel", "quick panel"]
SWIPE_TL_W = ["swipe from top left", "swipe from the top left", "swipe top left", "swipe down from top left",
              "top left swipe", "pull down from top left"]
EXPAND_QS_W = ["expanded quick settings", "expand quick settings", "full quick settings", "expanded control center",
               "expanded control centre", "expand control center", "expanded panel", "expand the panel",
               "fully expanded"]
NOTIF_PANEL_W = ["notification panel", "notification shade", "pull down notifications",
                 "open notifications", "show notifications"]
PHOTO_W = ["take a photo", "take photo", "take a picture", "take picture", "click a photo",
           "click photo", "click a picture", "click picture", "capture photo", "capture a photo",
           "ഫോട്ടോ എടുക്ക", "ഫോട്ടോ എടുത്ത", "ഫോട്ടോ", "ഫോട്ടോയെടുക്ക"]
SELFIE_W = ["selfie", "സെൽഫി"]
VIDEO_W = ["record video", "start recording", "record a video", "take a video", "video record",
           "വീഡിയോ എടുക്ക", "വീഡിയോ റെക്കോർഡ്"]
STOP_REC_W = ["stop recording", "stop video", "stop the recording", "റെക്കോർഡിംഗ് നിർത്ത"]
SWITCH_CAM_W = ["switch camera", "flip camera", "front camera", "back camera", "rear camera",
                "change camera", "ക്യാമറ മാറ്റ", "ഫ്രണ്ട് ക്യാമറ", "ബാക്ക് ക്യാമറ"]
CAM_MODES = [  # (spoken words, mode name as printed in the Mi Camera)
    (["slow motion", "slow-motion", "slo mo", "slow mo", "സ്ലോ മോഷൻ"], "Slow motion"),
    (["time lapse", "time-lapse", "timelapse", "ടൈം ലാപ്സ്"], "Time-lapse"),
    (["portrait", "പോർട്രെയ്റ്റ്"], "Portrait"),
    (["night mode", "night photo", "night shot", "night camera"], "Night"),
    (["documents mode", "scan document", "document scan", "scan a document"], "Documents"),
    (["panorama"], "Panorama"),
    (["64mp", "64 mp", "64 megapixel", "sixty four mp"], "64MP"),
    (["short video"], "Short video"),
    (["vlog"], "VLOG"),
    (["movie effects", "movie effect"], "Movie effects"),
    (["long exposure"], "Long exposure"),
    (["dual video"], "Dual video"),
    (["clone mode", "clone camera"], "Clone"),
    (["video mode"], "Video"),
    (["photo mode"], "Photo"),
]
CAM_SHOOT_W = ["take", "click", "capture", "record", "start", "shoot", "photo", "video", "picture", "എടുക്ക"]
ZOOM_W = ["zoom", "wide angle", "ultra wide", "ultrawide", "സൂം"]

VOLUME_W = ["volume", "വോളിയം"]
ON_W = ["turn on", "switch on", "enable", "on", "activate", "start", "open", "ഓൺ", "ഓണാക്ക", "ഓണാക്കൂ"]
OFF_W = ["turn off", "switch off", "disable", "off", "deactivate", "close", "ഓഫ്", "ഓഫാക്ക", "ഓഫാക്കൂ"]
FEATURES = [
    ("wifi", "Wi-Fi", ["wifi", "wi-fi", "wi fi", "വൈഫൈ", "വൈ ഫൈ"]),
    ("bluetooth", "Bluetooth", ["bluetooth", "bt", "ബ്ലൂടൂത്ത്", "ബ്ലൂട്ടൂത്ത്"]),
    ("airplane", "flight mode", ["flight mode", "airplane mode", "aeroplane mode", "airplane",
                                  "aeroplane", "flight", "ഫ്ലൈറ്റ് മോഡ്", "ഫ്ലൈറ്റ്", "എയർപ്ലെയിൻ"]),
    ("torch", "the torch", ["torch", "flashlight", "flash light", "ടോർച്ച്", "ഫ്ലാഷ്ലൈറ്റ്"]),
    ("hotspot", "hotspot", ["hotspot", "hot spot", "ഹോട്ട്സ്പോട്ട്"]),
    ("data", "mobile data", ["mobile data", "cellular data", "data", "മൊബൈൽ ഡാറ്റ", "ഡാറ്റ"]),
    ("dnd", "do not disturb", ["do not disturb", "dnd", "silent mode", "silent", "സൈലന്റ്"]),
    ("location", "location", ["location", "gps", "ലൊക്കേഷൻ"]),
    ("rotation", "auto rotate", ["auto rotate", "auto-rotate", "rotation", "റൊട്ടേഷൻ"]),
    ("battery_saver", "battery saver", ["battery saver", "power saving", "ബാറ്ററി സേവർ"]),
    ("nfc", "NFC", ["nfc"]),
    ("dark_mode", "dark mode", ["dark mode", "dark theme", "ഡാർക്ക് മോഡ്"]),
]
CONFIRM_FEATURES = {"wifi", "bluetooth", "airplane", "data", "hotspot", "location"}

for _op in mind.OP_VOCAB:
    if _op not in OP_WORDS:
        OP_WORDS[_op] = list(mind.OP_VOCAB[_op])

KNOWN_APPS = {
    "instagram": "com.instagram.android", "whatsapp": "com.whatsapp",
    "telegram": "org.telegram.messenger", "telegram x": "org.thunderdog.challegram",
    "facebook": "com.facebook.katana", "messenger": "com.facebook.orca",
    "youtube": "com.google.android.youtube", "spotify": "com.spotify.music",
    "snapchat": "com.snapchat.android", "twitter": "com.twitter.android",
    "chrome": "com.android.chrome", "gmail": "com.google.android.gm",
    "google maps": "com.google.android.apps.maps", "netflix": "com.netflix.mediaclient",
    "amazon": "com.amazon.mShop.android.shopping", "flipkart": "com.flipkart.android",
    "paytm": "net.one97.paytm", "phonepe": "com.phonepe.app",
    "google pay": "com.google.android.apps.nbu.paisa.user", "hotstar": "in.startv.hotstar",
    "prime video": "com.amazon.avod.thirdpartyclient", "mx player": "com.mxtech.videoplayer.ad",
    "vlc": "org.videolan.vlc", "truecaller": "com.truecaller", "linkedin": "com.linkedin.android",
    "reddit": "com.reddit.frontpage", "pinterest": "com.pinterest", "discord": "com.discord",
    "zoom": "us.zoom.videomeetings", "google meet": "com.google.android.apps.tachyon",
    "shazam": "com.shazam.android", "uber": "com.ubercab", "ola": "com.olacabs.customer",
    "swiggy": "in.swiggy.android", "zomato": "com.application.zomato",
}

EN_NUM = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
          "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15,
          "twenty": 20, "thirty": 30}
ML_NUM = {"ഒന്ന്": 1, "രണ്ട്": 2, "മൂന്ന്": 3, "നാല്": 4, "അഞ്ച്": 5, "ആറ്": 6, "ഏഴ്": 7, "എട്ട്": 8,
          "ഒമ്പത്": 9, "ഒൻപത്": 9, "പത്ത്": 10, "പതിനൊന്ന്": 11, "പന്ത്രണ്ട്": 12}
ML_HALF = {"ഒന്നര": 1, "രണ്ടര": 2, "മൂന്നര": 3, "നാലര": 4, "അഞ്ചര": 5, "ആറര": 6, "ഏഴര": 7,
           "എട്ടര": 8, "ഒമ്പതര": 9, "ഒൻപതര": 9, "പത്തര": 10, "പതിനൊന്നര": 11, "പന്ത്രണ്ടര": 12}
AM_W = ["am", "a m", "morning", "രാവിലെ", "പുലർച്ചെ", "പുലർച്ച", "കാലത്ത്"]
PM_W = ["pm", "p m", "evening", "night", "afternoon", "tonight", "വൈകുന്നേരം", "വൈകീട്ട്", "രാത്രി",
        "ഉച്ച"]
DAILY_W = ["every day", "everyday", "daily", "each day", "എല്ലാ ദിവസവും", "ദിവസവും"]

T.update({
    "typing_on": {"en": "Typing mode on. I'll type everything you say. Say stop typing to end.",
                  "ml": "ടൈപ്പിംഗ് മോഡ് ഓൺ. നിങ്ങൾ പറയുന്നതെല്ലാം ഞാൻ ടൈപ്പ് ചെയ്യാം. നിർത്താൻ ടൈപ്പിംഗ് നിർത്തൂ എന്ന് പറയൂ."},
    "typing_off": {"en": "Typing mode off.", "ml": "ടൈപ്പിംഗ് മോഡ് ഓഫ്."},
    "no_textbox": {"en": "I couldn't find a text box. Tap one first, then say it again.",
                   "ml": "ടെക്സ്റ്റ് ബോക്സ് കണ്ടില്ല. ആദ്യം ഒന്ന് ടാപ്പ് ചെയ്ത ശേഷം വീണ്ടും പറയൂ."},
    "ask_time": {"en": "What time should I set the alarm for?", "ml": "എത്ര മണിക്കാണ് അലാറം വേണ്ടത്?"},
    "ask_duration": {"en": "For how long? For example, ten minutes.", "ml": "എത്ര സമയത്തേക്ക്? ഉദാഹരണം, പത്ത് മിനിറ്റ്."},
    "ask_install": {"en": "Which app should I install?", "ml": "ഏത് ആപ്പ് ഇൻസ്റ്റാൾ ചെയ്യണം?"},
    "ask_search": {"en": "What should I search for?", "ml": "എന്താണ് തിരയേണ്ടത്?"},
    "vol_ask": {"en": "Say volume up, volume down, mute or max.", "ml": "വോളിയം കൂട്ടൂ, കുറയ്ക്കൂ, മ്യൂട്ട് അല്ലെങ്കിൽ മാക്സ് എന്ന് പറയൂ."},
    "already_installed": {"en": "{x} is already installed.", "ml": "{x} ഇതിനകം ഇൻസ്റ്റാൾ ചെയ്തിട്ടുണ്ട്."},
    "no_target2": {"en": "I couldn't find {x} on this screen. I can see: {see}.",
                   "ml": "ഈ സ്ക്രീനിൽ {x} കണ്ടില്ല. കാണുന്നത്: {see}."},
})


def _fmt_time(h, m):
    suffix = "AM" if h < 12 else "PM"
    h12 = h % 12 or 12
    return "%d:%02d %s" % (h12, m, suffix)


def _num_token(tok):
    if tok.isdigit():
        return int(tok)
    if tok in EN_NUM:
        return EN_NUM[tok]
    return ML_NUM.get(tok)


def _period(t):
    if has_any(t, AM_W):
        return "am"
    if has_any(t, PM_W):
        return "pm"
    return None


def _resolve_hour(h, m, period, t):
    """12h -> 24h. Without am/pm choose the soonest future occurrence."""
    if h > 23 or m > 59:
        return None
    if h > 12:
        return h, m
    if period == "am":
        if "night" in t and 1 <= h <= 5:
            return h, m
        return (0 if h == 12 else h), m
    if period == "pm":
        return (12 if h == 12 else h + 12), m
    now = time.localtime()
    cands = [((0 if h == 12 else h), m), ((12 if h == 12 else h + 12), m)]
    nowm = now.tm_hour * 60 + now.tm_min
    best = min(cands, key=lambda c: (c[0] * 60 + c[1] - nowm) % 1440 or 1440)
    return best


def parse_time(t):
    """Spoken time -> (hour24, minute) or None. t is normalised text."""
    t = norm(t)
    period = _period(t)
    # ml halves: ആറര
    for w, h in ML_HALF.items():
        if w in t:
            return _resolve_hour(h, 30, period, t)
    m = re.search(r"(?<!\d)(\d{1,2})[ .:](\d{2})(?!\d)", t)
    if m:
        return _resolve_hour(int(m.group(1)), int(m.group(2)), period, t)
    m = re.search(r"half past (\w+)", t)
    if m and _num_token(m.group(1)) is not None:
        return _resolve_hour(_num_token(m.group(1)), 30, period, t)
    m = re.search(r"quarter past (\w+)", t)
    if m and _num_token(m.group(1)) is not None:
        return _resolve_hour(_num_token(m.group(1)), 15, period, t)
    m = re.search(r"quarter to (\w+)", t)
    if m and _num_token(m.group(1)) is not None:
        h = _num_token(m.group(1)) - 1 or 12
        return _resolve_hour(h, 45, period, t)
    m = re.search(r"(?<!\d)(\w+) (fifteen|thirty|twenty|ten|five)(?!\w)", t)
    if m and _num_token(m.group(1)) is not None and m.group(1) in EN_NUM:
        return _resolve_hour(_num_token(m.group(1)), EN_NUM[m.group(2)], period, t)
    m = re.search(r"(?<!\d)(\d{1,2})\s*(?:am|pm|a m|p m|o clock|oclock|മണി)", t)
    if m:
        return _resolve_hour(int(m.group(1)), 0, period, t)
    for tok in t.split():
        if tok in ML_NUM:
            return _resolve_hour(ML_NUM[tok], 0, period, t)
    m = re.search(r"(?:at|for|to)\s+(\w+)\s*(?:am|pm|a m|p m)?\s*$", t)
    if m and _num_token(m.group(1)) is not None and _num_token(m.group(1)) <= 24:
        return _resolve_hour(_num_token(m.group(1)), 0, period, t)
    m = re.search(r"(?<!\d)(\d{1,2})(?!\d)", t)
    if m and period:
        return _resolve_hour(int(m.group(1)), 0, period, t)
    return None


def parse_duration(t):
    """Seconds, or None."""
    t = norm(t)
    total = 0
    found = False
    if re.search(r"half an hour|അര മണിക്കൂർ", t):
        total += 1800
        found = True
    elif re.search(r"(?<!\w)an hour(?!\w)|ഒരു മണിക്കൂർ", t):
        total += 3600
        found = True
    for m in re.finditer(r"(\w+)\s*(hours?|hrs?|minutes?|mins?|seconds?|secs?|മണിക്കൂർ|മിനിറ്റ്|സെക്കൻഡ്)", t):
        n = _num_token(m.group(1))
        if n is None:
            continue
        unit = m.group(2)
        if unit.startswith(("hour", "hr")) or unit == "മണിക്കൂർ":
            total += n * 3600
        elif unit.startswith(("min", "മിനിറ്റ്")):
            total += n * 60
        else:
            total += n
        found = True
    return total if found and total > 0 else None


def _add_seconds_to_now(sec):
    tm = time.localtime(time.time() + sec)
    return tm.tm_hour, tm.tm_min



# ================================================================ v0.3
OPEN_STRICT = ["open", "launch", "തുറക്ക", "തുറ", "ഓപ്പൺ"]
WA_STATUS = ["status", "updates", "stories", "സ്റ്റാറ്റസ്"]
WA_CALLS_TAB = ["call history", "call log", "calls tab", "recent calls"]
VIDEO_CALL_W = ["video call", "video calling", "വീഡിയോ കോൾ"]
VOICE_CALL_W = ["voice call", "audio call", "voice", "call", "വോയ്സ് കോൾ", "കോൾ"]
CHAT_W = ["chat", "message", "text", "msg", "send", "ചാറ്റ്", "മെസ്സേജ്", "സന്ദേശം"]
CONT_W = ["continuous", "continuously", "keep scrolling", "keep going", "auto scroll", "autoscroll",
          "auto scrolling", "automatically", "non stop", "nonstop", "തുടർച്ചയായി", "നിർത്താതെ", "ഓട്ടോ"]
SLOW_W = ["slow", "slowly", "slower", "gently", "പതുക്കെ", "സ്ലോ"]
FAST_W = ["fast", "faster", "quickly", "quick", "വേഗത്തിൽ", "വേഗം", "ഫാസ്റ്റ്"]
MID_W = ["normal", "medium", "average", "moderate", "regular", "സാധാരണ", "ആവറേജ്"]
STOP_W = ["stop", "enough", "halt", "freeze", "നിർത്തൂ", "നിർത്തു", "നിർത്ത്", "മതി", "നിർത്തുക"]
COLOR_W = ["color", "colour", "colors", "colours", "നിറം", "നിറങ്ങൾ", "കളർ"]
BROWSE_W = ["show videos", "show me videos", "show me some videos", "suggest a video", "suggest videos",
            "browse videos", "browse", "highlight", "pick a video", "choose a video", "recommend a video",
            "which video", "what videos", "videos"]
BROWSE_PLAY = ["play", "play it", "play this", "watch", "watch it", "open it", "open this", "yes", "yeah", "ok",
               "okay", "sure", "go ahead", "അതെ", "ശരി", "പ്ലേ", "കാണിക്ക"]
BROWSE_NEXT = ["next", "move down", "down", "skip", "another", "not this", "no", "nope", "scroll", "later",
               "അടുത്തത്", "താഴേക്ക്", "വേണ്ട", "താഴെ", "ഇല്ല"]
BROWSE_END = ["stop", "cancel", "exit", "done", "enough", "never mind", "close", "മതി", "നിർത്തൂ", "റദ്ദാക്കൂ"]
PLAY_BARE = {"video", "this", "it", "this video", "the video", "that", "that video", "music", "song", "audio", "now"}
CAM_OPEN_W = ["camera", "കാമറ", "ക്യാമറ", "കാമെറ"]

_ML_COLORS = {
    "black": "കറുപ്പ്", "white": "വെള്ള", "gray": "ചാരനിറം", "light gray": "ഇളം ചാരനിറം",
    "dark gray": "കടും ചാരനിറം", "red": "ചുവപ്പ്", "orange": "ഓറഞ്ച്", "yellow": "മഞ്ഞ",
    "green": "പച്ച", "teal": "ടീൽ", "cyan": "സിയാൻ", "blue": "നീല", "purple": "വയലറ്റ്",
    "pink": "പിങ്ക്", "magenta": "മജന്ത", "brown": "തവിട്ട്",
}


def color_name(r, g, b, lang="en"):
    import colorsys
    h, sat, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    h *= 360.0
    mod = ""
    if v < 0.16:
        base = "black"
    elif sat < 0.14:
        base = "white" if v > 0.88 else ("light gray" if v > 0.62 else ("gray" if v > 0.35 else "dark gray"))
    else:
        if h < 12 or h >= 345:
            base = "red"
        elif h < 42:
            base = "orange"
        elif h < 70:
            base = "yellow"
        elif h < 150:
            base = "green"
        elif h < 175:
            base = "teal"
        elif h < 200:
            base = "cyan"
        elif h < 255:
            base = "blue"
        elif h < 290:
            base = "purple"
        elif h < 330:
            base = "magenta"
        else:
            base = "pink"
        if base in ("red", "orange") and v < 0.62 and sat > 0.3:
            base = "brown"
        elif base in ("red", "magenta") and sat < 0.5 and v > 0.7:
            base = "pink"
        elif v > 0.85 and sat < 0.45:
            mod = "light "
        elif v < 0.42 and base != "brown":
            mod = "dark "
    if lang == "ml":
        word = _ML_COLORS.get(base, base)
        if mod == "light ":
            word = "ഇളം " + word
        elif mod == "dark ":
            word = "കടും " + word
        return word
    return mod + base


def describe_colors(samples_json, lang="en"):
    """samples_json: {"grid": [[r,g,b],...], "center": [r,g,b]} -> {"say": ...}"""
    try:
        d = json.loads(samples_json)
        grid = d.get("grid") or []
        center = d.get("center")
    except Exception:
        grid, center = [], None
    if not grid and not center:
        return json.dumps({"say": tr("no_screen", lang)}, ensure_ascii=False)
    counts = {}
    for px in grid:
        n = color_name(px[0], px[1], px[2], lang)
        counts[n] = counts.get(n, 0) + 1
    top = [n for n, _ in sorted(counts.items(), key=lambda kv: -kv[1])][:3]
    parts = []
    cn = color_name(center[0], center[1], center[2], lang) if center else None
    if lang == "ml":
        if cn:
            parts.append("നടുവിൽ %s ആണ്." % cn)
        if top:
            parts.append("സ്ക്രീനിലെ പ്രധാന നിറങ്ങൾ: %s." % ", ".join(top))
    else:
        if cn:
            parts.append("The center is %s." % cn)
        if top:
            parts.append("Main colors on screen: %s." % (", ".join(top[:-1]) + " and " + top[-1] if len(top) > 1 else top[0]))
    return json.dumps({"say": " ".join(parts), "center": cn, "top": top}, ensure_ascii=False)


def _txt(lang, en, ml):
    return ml if lang == "ml" else en


def _app_key(pkg):
    if pkg.startswith("com.whatsapp"):
        return "whatsapp"
    if pkg.startswith("org.telegram") or pkg == "org.thunderdog.challegram":
        return "telegram"
    if pkg == "com.google.android.gm":
        return "gmail"
    if pkg == "com.google.android.youtube" or "meow" in pkg.lower():
        return "youtube"
    return ""


def _try_open(target, lang):
    """Open an app. For chat/mail apps, then ask what to do next. None if no app matches."""
    if not target:
        return None
    best = rank(target, _ctx["apps"], key=lambda a: a.get("label", ""))
    if not best or best[0][0] < 0.68:
        return None
    app = best[0][1]
    key = _app_key(app["pkg"])
    label = app["label"]
    if "meow" in label.lower():
        key = "youtube"
    follow = {
        "whatsapp": ("%s is open. What would you like to do? Chat, voice call, video call, or status?" % label,
                     "%s തുറന്നു. എന്താണ് ചെയ്യേണ്ടത്? ചാറ്റ്, വോയ്സ് കോൾ, വീഡിയോ കോൾ, അല്ലെങ്കിൽ സ്റ്റാറ്റസ്?" % label),
        "telegram": ("%s is open. Do you want to send a message?" % label,
                     "%s തുറന്നു. സന്ദേശം അയക്കണോ?" % label),
        "gmail": ("%s is open. Do you want to write an email?" % label,
                  "%s തുറന്നു. ഇമെയിൽ എഴുതണോ?" % label),
        "youtube": ("%s is open. Say play and a name, search for something, or show me videos." % label,
                    "%s തുറന്നു. പ്ലേ എന്നും പേരും പറയൂ, തിരയൂ, അല്ലെങ്കിൽ വീഡിയോകൾ കാണിക്കൂ എന്ന് പറയൂ." % label),
    }.get(key)
    act = {"kind": "open_app", "package": app["pkg"], "label": label,
           "ok_say": _txt(lang, follow[0], follow[1]) if (follow and _cfg.get("open_prompts", False)) else "",
           "fail_say": _txt(lang, "I couldn't open it.", "തുറക്കാൻ കഴിഞ്ഞില്ല.")}
    reset()
    if key in ("whatsapp", "telegram", "gmail") and _cfg.get("open_prompts", False):
        _S["wait"] = "app_task"
        _S["intent"] = "app_task"
        _S["slots"] = {"app": key}
        _S["lang"] = lang
    return _out("execute", _txt(lang, "Opening %s." % label, "%s തുറക്കുന്നു." % label), lang, action=act)


def _app_task(raw, t, lang):
    app = _S["slots"].get("app")
    reset()
    if app == "whatsapp":
        if has_any(t, WA_CALLS_TAB) or t.strip() == "calls":
            return _simple_action({"kind": "click_any", "labels": ["Calls"]}, _txt(lang, "Opening calls.", "കോളുകൾ തുറക്കുന്നു."), lang)
        if has_any(t, WA_STATUS):
            return _simple_action({"kind": "click_any", "labels": ["Updates", "Status"]},
                                  _txt(lang, "Opening status.", "സ്റ്റാറ്റസ് തുറക്കുന്നു."), lang)
        if has_any(t, VIDEO_CALL_W):
            return _start_wa_call(raw, t, lang, True)
        if has_any(t, VOICE_CALL_W):
            return _start_wa_call(raw, t, lang, False)
        if has_any(t, CHAT_W):
            return _parse_msg("whatsapp", "send whatsapp message", "send whatsapp message", lang)
    elif app == "telegram":
        if has_any(t, CHAT_W) or _is_yes(t):
            return _parse_msg("telegram", "send telegram message", "send telegram message", lang)
    elif app == "gmail":
        if has_any(t, CHAT_W + ["email", "mail", "compose", "write", "ഇമെയിൽ"]) or _is_yes(t):
            return _parse_email("send email", "send email", lang)
    return _route(raw, t, lang)


def _start_wa_call(raw, t, lang, video):
    _S["intent"], _S["slots"], _S["lang"] = "call", {"via": "whatsapp", "video": video}, lang
    name = _clean_name(t, CALL_W + WA_W + VIDEO_CALL_W + VOICE_CALL_W + SEND_W + ["on", "using", "via"])
    if name and _ctx["contacts"]:
        contact, resp = _resolve_person(name, lang, need="phone")
        if resp:
            return resp
        return _apply_contact(contact, lang)
    return _advance()


def _video_title(label):
    return (label or "").split(" - ")[0].strip()[:90]


def _browse_next(nodes, lang):
    """Highlight the next unseen video on screen, scroll when none are left."""
    seen = _S.setdefault("browse_seen", [])
    cands = []
    flagged = [n for n in nodes if n.get("v") and n.get("b")]
    screen_w = max([n["b"][2] for n in nodes if n.get("b")] or [1080])
    pool = flagged or nodes
    for n in pool:
        lab = (n.get("lb") or _label(n))
        b = n.get("b")
        if not lab or not b or n.get("e"):
            continue
        low = lab.lower()
        bw, bh = b[2] - b[0], b[3] - b[1]
        if "play short" in low or "shorts" in low or "short -" in low:
            continue
        if not flagged:
            # no help from Jerry's eyes: guess from size and shape (wide cards only)
            if bh <= 0 or bw / float(bh) < 1.15 or bw < screen_w * 0.5 or bh < 120:
                continue
            is_vid = "play video" in low or "watch video" in low or "go to channel" in low
            if not is_vid and not (n.get("c") and len(lab) >= 28):
                continue
        else:
            is_vid = True
        if low in seen:
            continue
        # a card that sits inside one already listed is the same video
        if any(c[2]["b"][0] <= b[0] and c[2]["b"][1] <= b[1] and c[2]["b"][2] >= b[2] and c[2]["b"][3] >= b[3]
               and c[2] is not n for c in cands):
            continue
        cands.append((0 if is_vid else 1, b[1], n))
    if cands:
        cands.sort(key=lambda c: (c[0], c[1]))
        n = cands[0][2]
        lab = n.get("lb") or _label(n)
        seen.append(lab.lower())
        _S["wait"] = "browse"
        _S["intent"] = "browse"
        _S["lang"] = lang
        _S["browse"] = {"b": n["b"], "label": lab}
        title = _video_title(lab)
        q = _txt(lang, "Play this video: %s? Say play, or move down." % title,
                 "ഈ വീഡിയോ പ്ലേ ചെയ്യട്ടെ: %s? പ്ലേ എന്നോ, താഴേക്ക് എന്നോ പറയൂ." % title)
        return _out("execute", "", lang, action={"kind": "highlight", "b": n["b"], "ok_say": q, "lang": lang,
                                                  "fail_say": q})
    _S["browse_scrolls"] = _S.get("browse_scrolls", 0) + 1
    if _S["browse_scrolls"] > 6:
        reset()
        return _out("execute", "", lang, action={"kind": "unhighlight", "lang": lang,
                    "ok_say": _txt(lang, "I couldn't find more videos.", "കൂടുതൽ വീഡിയോകൾ കണ്ടില്ല."),
                    "fail_say": ""})
    _S["wait"] = "browse"
    _S["intent"] = "browse"
    _S["lang"] = lang
    return _out("execute", "", lang, action={"kind": "scroll", "dir": "down", "then": "browse", "lang": lang,
                                             "ok_say": "", "fail_say": ""})


def _browse_reply(raw, t, lang):
    br = _S.get("browse") or {}
    if has_any(t, BROWSE_END):
        reset()
        return _out("execute", "", lang, action={"kind": "unhighlight", "lang": lang, "ok_say":
                                                 _txt(lang, "Okay.", "ശരി."), "fail_say": ""})
    if has_any(t, BROWSE_PLAY) and not has_any(t, BROWSE_NEXT):
        reset()
        return _out("execute", "", lang, action={"kind": "tap_rect", "b": br.get("b"), "lang": lang,
                    "ok_say": _txt(lang, "Playing.", "പ്ലേ ചെയ്യുന്നു."), "fail_say":
                    _txt(lang, "I couldn't tap it.", "ടാപ്പ് ചെയ്യാൻ കഴിഞ്ഞില്ല.")})
    if has_any(t, BROWSE_NEXT):
        _S["wait"] = "browse"
        return _out("screen", "", lang, op="browse", target="")
    _S["wait"] = "browse"
    return _out("say", _txt(lang, "Say play, or move down.", "പ്ലേ എന്നോ, താഴേക്ക് എന്നോ പറയൂ."), lang, keep=True)


# ================================================================ v0.4
SEND_NOW = ["send", "send it", "send this", "send now", "send message", "send the message", "press send",
            "click send", "hit send", "tap send", "അയക്കൂ", "അയക്ക്", "അയക്കുക", "സെൻഡ്", "സെൻഡ് ചെയ്യൂ"]


def _is_send_now(t):
    return t in {norm(x) for x in SEND_NOW}


def _split_app(q):
    """'despacito on meow ultimate' -> ('despacito', pkg). Only apps in your phone count."""
    m = re.search(r"(?i)^(.*?)\s+(?:on|in|from|using)\s+(.+?)\s*$", q)
    if not m:
        return q, ""
    name = m.group(2)
    if re.fullmatch(r"(?i)you\s*tube", name.strip()):
        return m.group(1).strip(), "com.google.android.youtube"
    best = rank(name, _ctx["apps"], key=lambda a: a.get("label", ""))
    if best and best[0][0] >= 0.72:
        return m.group(1).strip(), best[0][1]["pkg"]
    return q, ""


def tr(key, lang, **kw):
    s = T[key][lang]
    return s.format(**kw) if kw else s


# ---------------------------------------------------------------- results
def _out(type_, say="", lang="en", **kw):
    if say and type_ == "say":
        say = persona.vary(say, lang)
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
    return re.sub(r"^((hey|ok|okay|eda|edi|eda da|എടാ|എടി|ഹേയ്) )?(jerry|ജെറി)\b[ ,]*", "", t).strip()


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
ALWAYS_ASK = {"email", "whatsapp", "telegram", "relay_call", "share_loc", "send_media", "phone_info", "shop"}      # sending to people is always confirmed


def _confirm(action, summary_en, summary_ml, lang):
    if _cfg.get("auto") and action.get("kind") not in ALWAYS_ASK:
        action["lang"] = lang
        reset()
        return _out("execute", "", lang, action=action)
    _S["pending"] = action
    _S["wait"] = "confirm"
    action["lang"] = lang
    return _out("confirm", summary_ml if lang == "ml" else summary_en, lang, action=action)



GREET_RE = re.compile(r"(?is)^\s*(good\s+(?:morning|afternoon|evening|day)|hello|hi|hey|dear)\b[ ,]*"
                      r"((?:sir|madam|ma'am|team|all|everyone|friends)\b)?[ ,.:;-]*(.*)$")


def _sentence(s):
    s = re.sub(r"\s+", " ", s).strip()
    if not s:
        return ""
    s = s[0].upper() + s[1:]
    return s if s[-1] in ".!?" else s + "."


def format_email(body, to_name="", sender=""):
    """Professional layout: greeting line, blank line, message, blank line, sign-off."""
    body = (body or "").strip()
    m = GREET_RE.match(body)
    if m:
        greet = re.sub(r"\s+", " ", m.group(1).strip()).capitalize()
        who = (m.group(2) or "").strip().capitalize()
        rest = m.group(3).strip()
        if greet == "Dear" and not who and rest:
            first, _, rest2 = rest.partition(" ")
            who, rest = first.strip(",."), rest2
        head = (greet + " " + who).strip() + ","
    else:
        rest = body
        head = ("Hello %s," % to_name) if to_name else "Hello,"
    msg = " ".join(_sentence(p) for p in re.split(r"(?<=[.!?])\s+", rest) if p.strip()) if rest else ""
    out = head + ("\n\n" + msg if msg else "")
    sign = sender or _cfg.get("name", "")
    out += "\n\nBest regards," + ("\n" + sign if sign else "")
    return out


def _finish_email(lang):
    s = _S["slots"]
    to, subj, body = s["to"], s.get("subject", ""), s["body"]
    sp = spoken_email(to)
    to_name = ""
    for c in _ctx["contacts"]:
        if (c.get("email") or "").lower() == to.lower():
            to_name = (c.get("name") or "").split(" ")[0]
    full_body = format_email(body, to_name) if _cfg.get("pro_mail", True) else body
    en = "Send an email to %s" % sp
    ml = "%s ലേക്ക് ഇമെയിൽ അയക്കട്ടെ" % sp
    if subj:
        en += ", subject %s" % subj
        ml += ", വിഷയം %s" % subj
    en += ", saying: %s. Shall I go ahead?" % body
    ml += ", സന്ദേശം: %s. ശരിയാണോ?" % body
    act = {"kind": "email", "to": to, "subject": subj, "body": full_body,
           "ok_say": "Email sent." if lang == "en" else "ഇമെയിൽ അയച്ചു.",
           "fail_say": "I opened Gmail but couldn't press send. Please tap send yourself."
           if lang == "en" else "ജിമെയിൽ തുറന്നു, പക്ഷേ സെൻഡ് അമർത്താൻ കഴിഞ്ഞില്ല. ദയവായി സെൻഡ് ടാപ്പ് ചെയ്യൂ."}
    return _confirm(act, en, ml, lang)


def _finish_msg(lang):
    s = _S["slots"]
    app = _S["intent"]  # whatsapp | telegram
    name, text = s["name"], s["text"]
    label = "WhatsApp" if app == "whatsapp" else "Telegram"
    memory.link("contact:" + name.lower(), "app:" + app)
    memory.count_use("app:" + app)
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
    if s.get("via") == "whatsapp":
        video = bool(s.get("video"))
        kind_en = "video call" if video else "voice call"
        kind_ml = "വീഡിയോ കോൾ" if video else "വോയ്സ് കോൾ"
        act = {"kind": "wa_call", "name": name, "phone": s["phone"], "video": video,
               "ok_say": _txt(lang, "Calling %s on WhatsApp." % name, "%s നെ വാട്സ്ആപ്പിൽ വിളിക്കുന്നു." % name),
               "fail_say": _txt(lang, "I couldn't start the WhatsApp call.", "വാട്സ്ആപ്പ് കോൾ തുടങ്ങാൻ കഴിഞ്ഞില്ല.")}
        return _confirm(act, "Start a WhatsApp %s with %s?" % (kind_en, name),
                        "%s നെ വാട്സ്ആപ്പ് %s ചെയ്യട്ടെ?" % (name, kind_ml), lang)
    _co = _S.get("call_opts") or {}
    act = {"kind": "call", "name": name, "phone": s["phone"], "speaker": bool(_co.get("speaker")), "record": bool(_co.get("record")),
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
    if intent == "alarm":
        if "hour" not in s:
            _S["wait"] = "alarm_time"
            return _say("ask_time", lang)
        return _finish_alarm(lang)
    if intent == "timer":
        if not s.get("seconds"):
            _S["wait"] = "timer_len"
            return _say("ask_duration", lang)
        return _finish_timer(lang)
    if intent == "install":
        if not s.get("name"):
            _S["wait"] = "install_name"
            return _say("ask_install", lang)
        return _finish_install(lang)
    if intent == "search":
        if not s.get("query"):
            _S["wait"] = "search_q"
            return _say("ask_search", lang)
        return _finish_search(lang)
    reset()
    return _say("ok", lang)


def _finish_alarm(lang):
    s = _S["slots"]
    h, m = s["hour"], s["minute"]
    when = _fmt_time(h, m)
    daily = s.get("repeat", False)
    en = "Set an alarm for %s%s? I'll wake you up, greet you, and read your weather, messages and notifications." % (
        when, " every day" if daily else "")
    ml = "%s%s അലാറം സെറ്റ് ചെയ്യട്ടെ? ഞാൻ വിളിച്ചുണർത്തി കാലാവസ്ഥയും സന്ദേശങ്ങളും നോട്ടിഫിക്കേഷനുകളും പറയാം." % (
        when, " എല്ലാ ദിവസവും" if daily else "")
    act = {"kind": "alarm", "hour": h, "minute": m, "repeat": daily, "label": s.get("label", ""),
           "ok_say": ("Alarm set for %s." % when) if lang == "en" else ("%s ന് അലാറം സെറ്റ് ചെയ്തു." % when),
           "fail_say": "I couldn't set the alarm." if lang == "en" else "അലാറം സെറ്റ് ചെയ്യാൻ കഴിഞ്ഞില്ല."}
    return _confirm(act, en, ml, lang)


def _finish_timer(lang):
    sec = _S["slots"]["seconds"]
    mins, secs = divmod(sec, 60)
    hrs, mins = divmod(mins, 60)
    parts = []
    if hrs:
        parts.append("%d hour%s" % (hrs, "" if hrs == 1 else "s"))
    if mins:
        parts.append("%d minute%s" % (mins, "" if mins == 1 else "s"))
    if secs:
        parts.append("%d second%s" % (secs, "" if secs == 1 else "s"))
    label = " ".join(parts)
    act = {"kind": "timer", "seconds": sec,
           "ok_say": "Timer started." if lang == "en" else "ടൈമർ തുടങ്ങി.",
           "fail_say": "I couldn't start the timer." if lang == "en" else "ടൈമർ തുടങ്ങാൻ കഴിഞ്ഞില്ല."}
    return _confirm(act, "Start a timer for %s?" % label, "%s ടൈമർ തുടങ്ങട്ടെ?" % label, lang)


def _finish_install(lang):
    name = _S["slots"]["name"]
    q = translit(name) if is_ml(name) else name
    # already installed?
    inst = rank(q, _ctx["apps"], key=lambda a: a.get("label", ""))
    if inst and inst[0][0] >= 0.93:
        label = inst[0][1]["label"]
        reset()
        return _say("already_installed", lang, x=label)
    known = rank(q, list(KNOWN_APPS.items()), key=lambda kv: kv[0])
    pkg, display = "", q.strip()
    if known and known[0][0] >= 0.8:
        display, pkg = known[0][1][0].title(), known[0][1][1]
    act = {"kind": "install", "name": display, "package": pkg,
           "ok_say": ("I pressed Install for %s on the Play Store." % display) if lang == "en"
           else ("പ്ലേ സ്റ്റോറിൽ %s ഇൻസ്റ്റാൾ അമർത്തി." % display),
           "fail_say": "I couldn't find the Install button. Please check the Play Store."
           if lang == "en" else "ഇൻസ്റ്റാൾ ബട്ടൺ കണ്ടില്ല. പ്ലേ സ്റ്റോർ പരിശോധിക്കൂ."}
    return _confirm(act, "Install %s from the Play Store?" % display,
                    "പ്ലേ സ്റ്റോറിൽ നിന്ന് %s ഇൻസ്റ്റാൾ ചെയ്യട്ടെ?" % display, lang)


def _finish_search(lang):
    q = _S["slots"]["query"]
    site = _S["slots"].get("site", "google")
    act = {"kind": "web_search", "query": q, "site": site,
           "ok_say": ("Searching %s for %s." % ("YouTube" if site == "youtube" else "Google", q)) if lang == "en"
           else ("%s തിരയുന്നു." % q),
           "fail_say": "I couldn't open the browser." if lang == "en" else "ബ്രൗസർ തുറക്കാൻ കഴിഞ്ഞില്ല.",
           "lang": lang}
    reset()
    return _out("execute", act["ok_say"], lang, action=act)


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


def _close_app(ca, lang):
    """close <app>: find the installed app by its name (the same matching as open) and close it."""
    label = ca.get("label", "")
    act = dict(ca)
    if label and re.fullmatch(r"jerry(?: (?:app|assistant))?", label):
        act["package"] = "self"; act["label"] = "Jerry"
    elif label:
        best = rank(label, _ctx["apps"], key=lambda a: a.get("label", ""))
        if not best or best[0][0] < 0.68:
            return _say("no_app", lang, x=label)
        act["package"] = best[0][1]["pkg"]; act["label"] = best[0][1]["label"]
    return _simple_action(act, _txt(lang, "Closing %s." % (act["label"] or "this app"), "%s അടയ്ക്കുന്നു." % (act["label"] or "ഈ ആപ്പ്")), lang, ok="",
                          fail=_txt(lang, "I couldn't close it.", "അടയ്ക്കാൻ കഴിഞ്ഞില്ല."))


def _flow_build(raw, lang):
    """One spoken step of "create a flowchart": add it and ask for the next, or finish and ask for a name."""
    r = flowchart.parse_step(raw)
    n = len(flowchart.guided_blocks())
    if r is None:
        _S["wait"] = "flow_build"; _S["lang"] = lang
        return _out("say", _txt(lang, "I didn't get that step. Say it again, like open chrome, or say done.", "ആ സ്റ്റെപ്പ് മനസ്സിലായില്ല. വീണ്ടും പറയൂ, അല്ലെങ്കിൽ ഡൺ എന്ന് പറയൂ."), lang)
    cmd = r.get("cmd")
    if cmd == "cancel":
        flowchart.guided_cancel(); reset()
        return _out("say", _txt(lang, "Okay, I threw it away.", "ശരി, ഉപേക്ഷിച്ചു."), lang)
    if cmd == "undo":
        n = flowchart.guided_undo()
        _S["wait"] = "flow_build"; _S["lang"] = lang
        return _out("say", _txt(lang, "Removed. Step %d?" % (n + 1), "ഒഴിവാക്കി. സ്റ്റെപ്പ് %d?" % (n + 1)), lang)
    if cmd == "done":
        if not n:
            flowchart.guided_cancel(); reset()
            return _out("say", _txt(lang, "There were no steps, so nothing is saved.", "സ്റ്റെപ്പുകൾ ഇല്ലാത്തതിനാൽ സേവ് ചെയ്തില്ല."), lang)
        _S["wait"] = "flow_name"; _S["lang"] = lang
        return _out("say", _txt(lang, "What should I call it?", "ഇതിന് എന്ത് പേര് ഇടണം?"), lang)
    blocks = r["blocks"]
    for b in blocks:                                                  # app names: the same matching as "open <app>"
        if b.get("t") in ("open", "close") and b.get("label"):
            best = rank(b["label"], _ctx["apps"], key=lambda a: a.get("label", "")) if _ctx.get("apps") else None
            if best and best[0][0] >= 0.68:
                b["pkg"] = best[0][1]["pkg"]; b["label"] = best[0][1]["label"]
            elif b["t"] == "open":
                _S["wait"] = "flow_build"; _S["lang"] = lang
                return _say("no_app", lang, x=b["label"])
    n = flowchart.guided_add(blocks)
    _S["wait"] = "flow_build"; _S["lang"] = lang
    steps, _miss = flowchart.compile_blocks(blocks)
    nxt = _txt(lang, "Step %d?" % (n + 1), "സ്റ്റെപ്പ് %d?" % (n + 1))
    if not steps:
        return _out("say", _txt(lang, "%s. %s" % (flowchart.blocks_text(blocks[0]), nxt), "%s. %s" % (flowchart.blocks_text(blocks[0]), nxt)), lang)
    # the step is done for real first; the next step is asked only after it has run
    act = {"kind": "flow_step", "steps": steps, "next_say": nxt}
    return _simple_action(act, flowchart.blocks_text(blocks[0]) + ".", lang, ok=nxt,
                          fail=_txt(lang, "That step didn't work. Say undo to remove it, or say the step again.", "ആ സ്റ്റെപ്പ് നടന്നില്ല. ഒഴിവാക്കാൻ അൺഡു എന്ന് പറയൂ, അല്ലെങ്കിൽ വീണ്ടും പറയൂ."))


# ---------------------------------------------------------------- main entry
def handle(text):
    return modes.gate(_handle(text))


def early_ok(text):
    return modes.early_ok(text)


def set_modes(js):
    return modes.set_modes(js)


def _handle(text):
    raw = text or ""
    t = _strip_wake(norm(raw))
    if not t:
        if re.search(r"(?i)\bjerry\b|ജെറി", raw):
            name = _cfg.get("name") or "Sai"
            lang0 = "ml" if is_ml(raw) else "en"
            return _out("say", "പറയൂ, %s." % name if lang0 == "ml" else "Tell, %s." % name, lang0)
        return _out("noop")
    ml_now = is_ml(raw)
    lang = "ml" if ml_now else "en"
    wait = _S["wait"]
    if wait:
        lang = _S["lang"]

    # --- the movie bot sent quality options and Jerry is waiting for your pick
    if tgbot.choice_waiting():
        idx = tgbot.parse_choice(raw)
        if idx == -2:
            tgbot.clear_choice()
            return _simple_action({"kind": "tg_choice", "idx": -2}, " ", lang, ok=_txt(lang, "Okay, cancelled.", "ശരി, ക്യാൻസൽ ചെയ്തു."))
        if idx >= 0:
            tgbot.clear_choice()
            return _simple_action({"kind": "tg_choice", "idx": idx}, " ", lang, ok=_txt(lang, "Okay.", "ശരി."))
        return _out("say", _txt(lang, "Which one? Say the quality, like 720 or 1080, or smallest or biggest.", "ഏതാണ്? 720 അല്ലെങ്കിൽ 1080 എന്ന് പറയൂ."), lang)

    # --- Thulasi login is waiting for the spoken access code
    if psc.waiting_code():
        if re.search(r"\b(?:cancel|never ?mind|forget it|stop)\b", t):
            psc.need_code(False)
            return _out("say", _txt(lang, "Okay, cancelled.", "ശരി, ക്യാൻസൽ ചെയ്തു."), lang)
        code = psc.parse_code(raw)
        if code:
            psc.need_code(False)
            return _simple_action({"kind": "psc_code", "code": code}, " ", lang, ok="")
        return _out("say", "Say the letters one by one, like capital Y, three, capital M, three, nine, five.", "en")

    # --- building a flowchart step by step by voice
    if wait == "flow_name":
        nm = re.sub(r"(?i)^(?:call it|name it|its name is|it is|it's|save it as|save as|name)\s+", "", raw.strip()).strip(" .")
        if re.fullmatch(r"(?i)cancel|never ?mind|discard", nm):
            flowchart.guided_cancel(); reset()
            return _out("say", _txt(lang, "Okay, I threw it away.", "ശരി, ഉപേക്ഷിച്ചു."), lang)
        msg = flowchart.guided_save(nm)
        if msg.startswith("Saved"):
            reset()
        return _out("say", msg if msg.startswith("Saved") else msg + " " + _txt(lang, "Say the name again.", "പേര് വീണ്ടും പറയൂ."), lang)
    if wait == "flow_build":
        return _flow_build(raw, lang)

    # --- global: end the listening session
    if _is_end(t) and not (_S.get("autoscroll") and t in {norm(x) for x in STOP_W}):
        reset()
        return _out("end", tr("bye", "ml" if ml_now else lang), "ml" if ml_now else lang)

    # --- typing (dictation) mode: everything you say is typed into the focused text box
    if _S.get("typing") and not wait:
        if _is_send_now(t):
            return _simple_action({"kind": "send_typed"}, "", lang,
                                  fail=_txt(lang, "I couldn't find the send button.", "സെൻഡ് ബട്ടൺ കണ്ടില്ല."))
        if has_any(t, TYPING_OFF):
            _S["typing"] = False
            return _say("typing_off", lang)
        if has_any(t, ENTER_W):
            return _simple_action({"kind": "ime_enter"}, "", lang)
        if has_any(t, CLEAR_W):
            return _simple_action({"kind": "clear_text"}, "", lang)
        _S["typed"] = True
        return _simple_action({"kind": "type", "text": raw.strip()}, "", lang, fail=tr("no_textbox", lang))

    # --- after typing went quiet: "Can I hit enter?"
    if wait == "enter_ok":
        reset()
        if _is_yes(t) or has_any(t, ENTER_W) or t in ("enter", "search", "go", "hit it", "do it"):
            return _simple_action({"kind": "ime_enter"}, "", lang)
        return _out("say", _txt(lang, "Okay, I won't.", "ശരി, അമർത്തുന്നില്ല."), lang)

    # --- skills pack drill in progress
    if wait == "drill":
        r = skills100.drill_answer(raw, t)
        if r.get("done"):
            reset()
        return _tutor_out(r["say"], not r.get("done"), "drill")

    # --- cyber tutor quiz in progress
    if wait == "tutor_quiz":
        r = cyber_tutor.answer(raw, t)
        if r["done"]:
            reset()
        return _tutor_out(r["say"], not r["done"])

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

    if wait == "browse":
        return _browse_reply(raw, t, lang)
    if wait == "app_task":
        return _app_task(raw, t, lang)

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
        if wait == "offer":
            cmd = s.get("command", "")
            reset()
            if _is_yes(t) and cmd:
                return handle(cmd)
            return _out("say", _txt(lang, "Okay, no problem.", "ശരി, സാരമില്ല."), lang)
        if wait == "curious":
            phrase = s.get("phrase", "")
            if _is_no(t) or has_any(t, ["never mind", "forget it", "skip", "cancel", "വേണ്ട"]):
                reset()
                return _out("say", _txt(lang, "Okay, I won't learn that.", "ശരി, അത് പഠിക്കുന്നില്ല."), lang)
            _S["wait"], _S["intent"], _S["slots"] = None, None, {}
            _S["_depth"] = 1
            try:
                r = _route(raw, t, lang)
            finally:
                _S["_depth"] = 0
            if r and json.loads(r).get("type") in ("execute", "confirm", "screen"):
                memory.learn_phrase(phrase, raw)
                return r
            reset()
            return _out("say", _txt(lang, "I still don't understand, so I'll skip it.",
                                    "എനിക്ക് ഇപ്പോഴും മനസ്സിലായില്ല, അതിനാൽ ഒഴിവാക്കുന്നു."), lang)
        if wait == "alarm_time":
            hm = parse_time(t)
            if hm is None:
                _S["wait"] = "alarm_time"
                return _say("ask_time", lang)
            s["hour"], s["minute"] = hm
            return _advance()
        if wait == "timer_len":
            sec = parse_duration(t)
            if sec is None:
                _S["wait"] = "timer_len"
                return _say("ask_duration", lang)
            s["seconds"] = sec
            return _advance()
        if wait == "install_name":
            s["name"] = _clean_name(t, INSTALL_W)
            return _advance()
        if wait == "search_q":
            s["query"] = raw.strip()
            return _advance()
        if wait == "click_target":
            s["target"] = _clean_name(t, CLICK_W)
            return _advance()
        if wait == "app_name":
            s["target"] = _clean_name(t, OPEN_W)
            return _advance()

    # --- fresh command
    return _route(raw, t, lang)


def _ask_ai(question, lang, fresh=False):
    """The question is asked to Google's AI Mode in the Google app (GoogleAi.kt does it on screen); anything secret-looking stays on the phone.
    A question already answered in the saved notes is answered from them (fresh=True asks again)."""
    if not fresh:
        lib = library.answer(question)                                   # the books on the phone come before Google
        if lib:
            return _simple_action({"kind": "chat_show", "question": question, "show": lib["show"], "speak": lib["say"]},
                                  " ", lang, fail="I couldn't show that.")
    if gemini.is_private(question):
        return _out("say", _txt(lang, "That looks private, so I won't ask Google about it.",
                                "അത് സ്വകാര്യമായി തോന്നുന്നു, അതിനാൽ ഗൂഗിളിനോട് ചോദിക്കുന്നില്ല."), lang)
    if not _cfg.get("ai"):
        return _out("say", _txt(lang, "Google AI Mode is switched off. Turn it on in Jerry's settings.",
                                "ഗൂഗിൾ AI മോഡ് ഓഫാണ്. ക്രമീകരണത്തിൽ ഓണാക്കൂ."), lang)
    if not fresh:
        hit = qa.find(question)
        if hit:
            act = {"kind": "chat_show", "question": question, "show": hit["a"], "speak": "From my notes. " + hit.get("s", ""),
                   "fail_say": "I couldn't show that."}
            return _simple_action(act, " ", lang, fail="I couldn't show that.")
    act = {"kind": "ai_mode", "question": question, "fail_say": "I couldn't ask Google AI Mode."}
    return _simple_action(act, " ", lang, fail="I couldn't ask Google AI Mode.")          # silent: the chat window shows it is working


def _route(raw, t, lang):
    rawc = re.sub(r"(?i)^((?:hey|ok|okay|eda|edi) )?(jerry|ജെറി)\b[ ,]*", "", raw).strip()
    # --- the answer to "which colour / storage?" while a shopping app is open
    if shopapp.pending():
        sc = shopapp.choose(raw)
        if sc:
            if "action" in sc:
                return _simple_action(sc["action"], sc["say"], "en", fail=sc["action"]["fail_say"])
            return _out("say", sc["say"], "en")

    # --- "dump screen": copies what Jerry sees on the screen, to paste to the developer when a button can't be found
    if shopapp.dump_parse(raw):
        return _simple_action({"kind": "dump_screen"}, " ", "en", fail="I couldn't read the screen.")

    # --- "checkout realme p4x 5g in flipkart": opens the shopping app and looks at the product there
    sa = shopapp.parse(raw, t)
    if sa:
        return _simple_action(sa["action"], sa["say"], "en", fail=sa["action"]["fail_say"])

    # --- the Claude app / GitHub loop: "type in claude ...", "push the zip to github", "update jerry from claude"
    cl = claude.parse(raw, t)
    if cl:
        return _simple_action(cl["action"], cl["say"], "en", fail=cl["action"]["fail_say"])

    # --- voice lock: "learn my voice", "only listen to me", "listen to everyone", "forget my voice"
    vl = voicelock.parse(raw)
    if vl:
        if vl.get("kind"):
            return _simple_action({"kind": "voice_" + vl["kind"]}, vl["say"], "en", fail="I couldn't change the voice lock.")
        return _out("say", vl["say"], "en")

    # --- skill cards: run a saved card by its voice pattern, "export skill <name>", "import skill"
    sk = skillcard.parse(raw)
    if sk:
        if sk.get("kind") == "run":
            pl = sk["plan"]
            return _simple_action(pl, " ", "en", fail=pl.get("fail_say"), ok=pl.get("ok_say", "Done."))
        if sk.get("kind") == "import":
            return _simple_action({"kind": "skill_import"}, sk["say"], "en", fail="I couldn't open the file picker.")
        if sk.get("kind") == "export":
            return _simple_action({"kind": "skill_export", "name": sk["name"], "json": sk["json"]}, sk["say"], "en", fail="I couldn't save the skill card.")
        return _out("say", sk["say"], "en")

    # --- the library: "meaning of serendipity", "dog in hindi", "search my books for coroutines", "download hindi dictionary"
    lb = library.parse(raw)
    if lb:
        if lb.get("job"):
            return _simple_action({"kind": "lib_job", "job": lb["job"]}, lb["say"], "en", fail="I couldn't start that download.")
        if lb.get("pick"):
            return _simple_action({"kind": "lib_pick"}, lb["say"], "en", fail="I couldn't open the file picker.")
        if lb.get("show"):
            return _simple_action({"kind": "chat_show", "question": lb.get("question", ""), "show": lb["show"], "speak": lb["say"]},
                                  " ", "en", fail="I couldn't show that.")
        return _out("say", lb["say"], "en")

    # --- the Gmail address scan: "scan my gmail", "how many email addresses", "email address of ..."
    gm = gmailscan.parse(raw)
    if gm:
        if gm.get("job"):
            return _simple_action({"kind": "gmail_job", "job": gm["job"]}, gm["say"], "en", fail="I couldn't start the scan.")
        if gm.get("show"):
            return _simple_action({"kind": "chat_show", "question": gm.get("question", ""), "show": gm["show"], "speak": gm["say"]},
                                  " ", "en", fail="I couldn't show that.")
        return _out("say", gm["say"], "en")

    # --- "ask gemini what is a firewall": straight to Gemini
    gq = gemini.explicit(raw)
    if gq:
        return _ask_ai(gq, lang, fresh=True)

    # --- the chat window: "close chat", "new chat", "what did you tell me about burp suite", "what did I ask"
    qc = qa.parse(raw)
    if qc:
        if qc.get("reset"):
            gemini.reset()
        if "action" in qc:
            return _simple_action(qc["action"], qc["say"], "en", fail=qc["action"]["fail_say"])
        return _out("say", qc["say"], "en")

    # --- reminders: "remind me to drink water at 3 pm" / "... after 5 minutes"
    if re.search(r"(?i)\bsync\b.*\b(?:pc|computer|laptop|windows)\b", raw):
        return _simple_action({"kind": "pc_sync"}, " ", "en", ok="", fail="I couldn't sync with the PC.")
    _lv = raw.lower()
    if re.search(r"\b(?:start|turn on|begin)\b.*\b(?:live (?:screen|view|eyes)|watching (?:the )?screen)\b", _lv):
        return _simple_action({"kind": "vision_on"}, "Starting the live screen. Please accept Android's screen capture question.", "en", ok="", fail="I couldn't start the live screen.")
    if re.search(r"\b(?:stop|turn off|end)\b.*\b(?:live (?:screen|view|eyes)|watching (?:the )?screen)\b", _lv):
        return _simple_action({"kind": "vision_off"}, " ", "en", ok="The live screen is off.", fail="")
    if re.search(r"\b(?:what(?:'s| is) (?:being )?(?:playing|said)|hear (?:what|the) (?:is )?playing|transcribe (?:this|the video|the audio)|caption this)\b", _lv):
        return _simple_action({"kind": "hear_device"}, "Listening to what is playing.", "en", ok="", fail="I couldn't hear it. The live screen must be on, and some apps block this.")
    _ml = modes.handle(raw)
    if _ml:
        return _out("say", _ml, "en")
    _jh = jobhunt.parse(raw)
    if _jh:
        return _simple_action(_jh, jobhunt.say(_jh), "en", ok="", fail="I couldn't run the job hunt.")
    _jy = jyotish.handle(raw)
    if _jy:
        return _out("say", _jy, "en")
    _cs = calc.say(raw, bool(is_ml(raw)))
    if _cs:
        return _out("say", _cs, lang)
    if reminder.is_reminder(raw):
        if reminder.CANCEL_RE.search(raw):
            return _simple_action({"kind": "reminder_cancel", "query": reminder.cancel_query(raw)}, " ", lang, ok="")
        info = reminder.parse(raw)
        if info:
            ml_txt = is_ml(raw)
            act = {"kind": "reminder", "text": info["text"], "at_ms": info["at_ms"], "abs": info["abs"],
                   "h": info["h"], "m": info["m"], "ml": ml_txt}
            return _simple_action(act, " ", lang, ok=reminder.confirm(info, "ml" if ml_txt else "en"),
                                  fail=_txt(lang, "I couldn't set that reminder.", "റിമൈൻഡർ സെറ്റ് ചെയ്യാൻ കഴിഞ്ഞില്ല."))
        if reminder.LIST_RE.search(raw):
            return _simple_action({"kind": "reminder_list"}, " ", lang, ok="")
        return _out("say", _txt(lang, "When should I remind you? For example: remind me to drink water at 3 pm, or after 5 minutes.",
                                "എപ്പോൾ ഓർമ്മിപ്പിക്കണം? ഉദാഹരണത്തിന്: 3 മണിക്ക് വെള്ളം കുടിക്കാൻ ഓർമ്മിപ്പിക്കൂ."), lang)
    if reminder.LIST_RE.search(raw) and re.search(r"\breminders?\b", raw, re.I):
        return _simple_action({"kind": "reminder_list"}, " ", lang, ok="")

    # --- the TV, through the phone's remote app
    _tc = tvremote.parse_cast(raw)
    if _tc:
        return _simple_action(_tc, _txt(lang, "Playing %s on the TV." % _tc["q"], "%s ടിവിയിൽ പ്ലേ ചെയ്യുന്നു." % _tc["q"]), lang, ok="",
                              fail=_txt(lang, "I couldn't cast that to the TV.", "ടിവിയിലേക്ക് കാസ്റ്റ് ചെയ്യാൻ കഴിഞ്ഞില്ല."))
    _tv = tvremote.parse(raw)
    if _tv:
        return _simple_action(_tv, " ", lang, ok="", fail=_txt(lang, "I couldn't reach the TV remote app.", "ടിവി റിമോട്ട് ആപ്പ് തുറക്കാൻ കഴിഞ്ഞില്ല."))

    # --- numbered photos in Jerry's gallery, and Google Maps navigation
    _tc = phototools.parse_teach(raw)
    if _tc:
        return _simple_action(_tc, " ", lang, ok="", fail=_txt(lang, "I couldn't open the teaching screen.", "പഠിപ്പിക്കൽ സ്ക്രീൻ തുറക്കാൻ കഴിഞ്ഞില്ല."))
    _wt = phototools.parse_wake_term(raw)
    if _wt:
        return _simple_action(_wt, " ", lang, ok="", fail=_txt(lang, "I couldn't change the wake words.", "വേക്ക് വേഡ് മാറ്റാൻ കഴിഞ്ഞില്ല."))
    _cb = phototools.parse_backup(raw)
    if _cb:
        return _simple_action(_cb, _txt(lang, "Saving your cards.", "കാർഡുകൾ സേവ് ചെയ്യുന്നു."), lang, ok=_cb["ok_say"], fail=_cb["fail_say"])
    for _fn, _say_ in ((phototools.parse_job_log, ""), (phototools.parse_find_read, ""), (phototools.parse_call_notes, "")):
        _x = _fn(raw)
        if _x:
            return _simple_action(_x, " ", lang, ok="", fail=_txt(lang, "I couldn't do that.", "അത് ചെയ്യാൻ കഴിഞ്ഞില്ല."))
    if flowchart.guided_start(raw):
        flowchart.guided_begin()
        _S["wait"] = "flow_build"; _S["lang"] = lang
        return _out("say", _txt(lang, "Okay. Step 1?", "ശരി. സ്റ്റെപ്പ് 1?"), lang)
    _zm = phototools.parse_zoom_text(raw)
    if _zm:
        return _simple_action(_zm, " ", lang, ok="", fail=_txt(lang, "I couldn't find %s on the screen." % _zm["text"], "%s സ്ക്രീനിൽ കണ്ടില്ല." % _zm["text"]))
    _rc = phototools.parse_record(raw)
    if _rc:
        if _rc.get("op") == "start":
            best = rank(_rc["label"], _ctx["apps"], key=lambda a: a.get("label", "")) if _ctx.get("apps") else None
            if best and best[0][0] >= 0.68:
                _rc["package"] = best[0][1]["pkg"]; _rc["label"] = best[0][1]["label"]; _rc["name"] = best[0][1]["label"]
            else:
                _rc["package"] = ""
        return _simple_action(_rc, " ", lang, ok="", fail=_txt(lang, "I couldn't start recording.", "റെക്കോർഡ് തുടങ്ങാൻ കഴിഞ്ഞില്ല."))
    _en = phototools.parse_enter(raw)
    if _en:
        return _simple_action(_en, "", lang, ok="", fail=_txt(lang, "I couldn't press enter. Tap the text box first.", "എന്റർ അമർത്താൻ കഴിഞ്ഞില്ല. ടെക്സ്റ്റ് ബോക്സ് തൊടുക."))
    _os = phototools.parse_open_self(raw)
    if _os:
        return _simple_action(_os, _txt(lang, "Opening Jerry.", "ജെറി തുറക്കുന്നു."), lang, ok="", fail=_txt(lang, "I couldn't open Jerry.", "ജെറി തുറക്കാൻ കഴിഞ്ഞില്ല."))
    _sc = phototools.parse_scroll_click(raw)
    if _sc:
        return _simple_action(_sc, " ", lang, ok="", fail=_txt(lang, "I couldn't find %s on the screen." % _sc["text"], "%s സ്ക്രീനിൽ കണ്ടില്ല." % _sc["text"]))
    _ca = phototools.parse_close_app(raw)
    if _ca:
        return _close_app(_ca, lang)
    _gd = phototools.parse_guide(raw)
    if _gd:
        return _simple_action(_gd, " ", lang, ok="", fail=_txt(lang, "I couldn't open the guide.", "ഗൈഡ് തുറക്കാൻ കഴിഞ്ഞില്ല."))
    _dk = dork.parse(raw)
    if _dk:
        return _simple_action(_dk["action"], _dk["say"], "en", ok="", fail=_dk["action"]["fail_say"])
    _ps = phototools.parse_press_search(raw)
    if _ps:
        return _simple_action(_ps, " ", lang, ok="", fail=_txt(lang, "I couldn't find a search button.", "സെർച്ച് ബട്ടൺ കണ്ടില്ല."))
    _ad = phototools.parse_adskip(raw)
    if _ad:
        return _simple_action(_ad, _txt(lang, "Ad skipping is on." if _ad["value"] else "Ad skipping is off.",
                                        "പരസ്യം സ്കിപ്പ് ഓണാണ്." if _ad["value"] else "പരസ്യം സ്കിപ്പ് ഓഫാണ്."), lang, ok="", fail=" ")
    _tl = phototools.parse_timeline(raw)
    if _tl:
        return _simple_action(_tl, _txt(lang, "Opening your timeline.", "നിങ്ങളുടെ ടൈംലൈൻ തുറക്കുന്നു."), lang, ok="", fail=_txt(lang, "I couldn't open the timeline.", "ടൈംലൈൻ തുറക്കാൻ കഴിഞ്ഞില്ല."))
    _yp = phototools.parse_yt(raw) or phototools.parse_yt_label(raw)
    if _yp:
        return _simple_action(_yp, " ", lang, ok="", fail=_txt(lang, "I couldn't pick that video.", "ആ വീഡിയോ തിരഞ്ഞെടുക്കാൻ കഴിഞ്ഞില്ല."))
    _pt = phototools.parse_photo(raw)
    if _pt:
        return _simple_action(_pt, " ", lang, ok="", fail=_txt(lang, "I couldn't do that with the photo. Say show me my photos first.", "ഫോട്ടോ ചെയ്യാൻ കഴിഞ്ഞില്ല. ആദ്യം ഫോട്ടോകൾ കാണിക്കാൻ പറയൂ."))
    _nv = phototools.parse_nav(raw)
    if _nv:
        if _nv["kind"] == "navigate":
            return _simple_action(_nv, _txt(lang, "Starting navigation to %s." % _nv["dest"], "%s ലേക്ക് നാവിഗേഷൻ തുടങ്ങുന്നു." % _nv["dest"]), lang, ok="",
                                  fail=_txt(lang, "I couldn't start navigation.", "നാവിഗേഷൻ തുടങ്ങാൻ കഴിഞ്ഞില്ല."))
        return _simple_action(_nv, " ", lang, ok="")

    # --- Telegram: who is this number (Truecaller chat) / download a movie (movie bot chat)
    tg = tgbot.parse(raw)
    if tg:
        if tg["mode"] == "movie":
            if not tg["name"]:
                return _out("say", _txt(lang, "Which movie should I download?", "ഏത് സിനിമയാണ് ഡൗൺലോഡ് ചെയ്യേണ്ടത്?"), lang)
            return _simple_action({"kind": "tg_movie", "name": tg["name"]},
                                  _txt(lang, "Asking Telegram for %s." % tg["name"], "ടെലിഗ്രാമിൽ ചോദിക്കുന്നു."), lang,
                                  fail=_txt(lang, "I couldn't start that in Telegram.", "ടെലിഗ്രാമിൽ തുടങ്ങാൻ കഴിഞ്ഞില്ല."))
        if tg["number"] and not tg.get("again"):
            ks = tgbot.known_say(tg["number"])
            if ks:
                return _out("say", ks, "en")
        return _simple_action({"kind": "tg_lookup", "number": tg["number"], "source": tg["source"]},
                              _txt(lang, "Asking the Truecaller chat.", "ട്രൂകോളർ ചാറ്റിൽ ചോദിക്കുന്നു."), lang,
                              fail=_txt(lang, "I couldn't start that in Telegram.", "ടെലിഗ്രാമിൽ തുടങ്ങാൻ കഴിഞ്ഞില്ല."))

    # --- KPSC Thulasi: log in, read the notifications, check eligibility
    pc = psc.parse(raw)
    if pc:
        if pc["mode"] == "last":
            return _out("say", psc.last_summary(), "en")
        if pc["mode"] == "forget":
            return _simple_action({"kind": "psc_forget"}, " ", lang, ok=_txt(lang, "I forgot your Thulasi login.", "തുളസി ലോഗിൻ മറന്നു."))
        say = {"check": "Checking the Thulasi notifications. This takes a few minutes.", "login": "Logging in to Thulasi.",
               "apply": "Opening that post in Thulasi."}[pc["mode"]]
        return _simple_action({"kind": "psc_run", "mode": pc["mode"], "arg": pc["arg"]}, say, lang,
                              fail=_txt(lang, "I couldn't start the Thulasi check.", "തുളസി ചെക്ക് തുടങ്ങാൻ കഴിഞ്ഞില്ല."))

    # --- camera by your own marks: open the camera, then press the marked shutter / video / mode spots
    mc = _mark_cam(t, lang)
    if mc:
        return mc

    # --- mark commands first: a taught name (or "click <name>") beats every other command
    if not teach.mark_pending():
        ov = teach.override_target(raw)
        if ov:
            return _out("screen", "", lang, op="click", target=ov)

    # --- a phrase taught as "when I say X, click Y"
    al = teach.resolve_alias(raw)
    if al:
        return _out("screen", "", lang, op="click", target=al)

    # --- teach mode: "let's learn", "that's the shutter button", "run workflow X"
    fc = flowchart.parse_analyze(raw)
    if fc is None:
        fc = flowchart.parse(raw)
    if fc:
        if fc.get("action"):
            a = fc["action"]
            return _simple_action(a, fc["say"], "en", fail=a.get("fail_say", "I couldn't do that."))
        return _out("say", fc["say"], "en")
    tc = teach.parse(raw, t)
    if tc:
        if "action" in tc:
            return _simple_action(tc["action"], tc["say"], "en", fail=tc["action"].get("fail_say", "I couldn't do that."))
        return _out("say", tc["say"], "en")

    # --- photos of a named person, through Google Photos' People & pets
    pp = people.parse(rawc, t)
    if pp:
        return _simple_action(pp, _txt(lang, pp["say_en"], pp["say_ml"]), lang,
                              fail=_txt(lang, pp["fail_en"], pp["fail_ml"]), ok=_txt(lang, pp["ok_en"], pp["ok_ml"]))

    # --- speed test, location, gallery (phonetools.py)
    pt = phonetools.parse(raw, t)
    if pt:
        if pt.get("contact"):
            found = _find_contacts(pt["contact"], need="phone")
            if not found:
                return _say("no_contact", lang, x=pt["contact"])
            c = found[0][1]
            if pt["make"] == "share_loc":
                act = {"kind": "share_loc", "name": c["name"], "phone": c["phone"],
                       "ok_say": "Sent your location to %s." % c["name"], "fail_say": "I couldn't send your location."}
                return _confirm(act, "Send your current location to %s on WhatsApp?" % c["name"],
                                "നിങ്ങളുടെ ലൊക്കേഷൻ %s ന് അയക്കട്ടെ?" % c["name"], lang)
            act = dict(pt["make"], name=c["name"], phone=c["phone"], fail_say="I couldn't send that.")
            return _confirm(act, "Send your %s to %s on WhatsApp?" % ({"video": "videos", "image": "photos", "both": "photos and videos"}[act["media"]], c["name"]),
                            "%s ന് അയക്കട്ടെ?" % c["name"], lang)
        if "action" in pt:
            return _simple_action(pt["action"], pt["say"], "en", fail=_txt(lang, "I couldn't do that.", "അത് ചെയ്യാൻ കഴിഞ്ഞില്ല."))
        return _tutor_out(pt["say"], True, "drill") if False else _out("say", pt["say"], "en")

    # --- shopping: best price across shops, and phone specs (one feature only if you ask for one)
    raw_p = raw.replace("+", " plus ")
    for mod in (shop, phones):
        pr = mod.parse(raw_p, norm(raw_p))
        if pr:
            if "action" in pr:
                act = pr["action"]
                # always check what was heard before searching
                if act["kind"] == "phone_info":
                    q = act["query"]; f = phones.NAMES.get(act.get("feature") or "", "")
                    en = ("I heard %s. Show its %s? Say yes or no." % (q, f.lower()) if f else "I heard %s. Is that the phone? Say yes or no." % q)
                    ml = "%s തന്നെയാണോ?" % q
                else:
                    q = act["query"]
                    en = "I heard %s. Compare prices for that? Say yes or no." % q
                    ml = "%s ന്റെ വില നോക്കട്ടെ?" % q
                act["fail_say"] = _txt(lang, "I couldn't do that.", "അത് ചെയ്യാൻ കഴിഞ്ഞില്ല.")
                return _confirm(act, en, ml, lang)
            return _out("say", pr["say"], "en")

    # --- Facebook Lite -> Marketplace: open the app, then tap its Marketplace tab (via the chain)
    if re.search(r"\b(fb|facebook)\b.*\bmarket ?place\b|\bmarket ?place\b.*\b(fb|facebook)\b", t):
        res = _simple_action({"kind": "open_app", "package": "com.facebook.lite", "label": "Facebook Lite",
                              "ok_say": "Opening Facebook Lite, then Marketplace.", "fail_say": "I couldn't open Facebook Lite."},
                             "Opening Facebook Lite, then Marketplace.", "en",
                             fail=_txt(lang, "I couldn't open Facebook Lite.", "ഫേസ്ബുക്ക് ലൈറ്റ് തുറക്കാൻ കഴിഞ്ഞില്ല."))
        d = json.loads(res)
        d["chain"] = ["click marketplace"]
        return json.dumps(d, ensure_ascii=False)

    # --- skills pack 1: drills, lookups, security tools, job pipeline (skills100.py)
    sk = skills200.parse(raw, t) or skills100.parse(raw, t)
    if sk:
        if "action" in sk:
            return _simple_action(sk["action"], sk.get("say", ""), "en",
                                  fail=_txt(lang, "I couldn't do that. It may need Device Owner.", "അത് ചെയ്യാൻ കഴിഞ്ഞില്ല."))
        return _tutor_out(sk["say"], sk.get("ask", False), "drill")

    # --- cyber tutor: lessons and quizzes (cyber_tutor.py)
    tu = cyber_tutor.parse(raw, t)
    if tu:
        return _tutor_out(tu["say"], tu["ask"])

    # --- scheduled voice-relay call: "call Amma at 7 pm and tell her happy birthday"
    rl = ops.parse_sched(raw)
    if rl:
        return _relay_plan(rl, lang)

    # --- updates, Device Owner and root controls (ops.py)
    po = ops.parse(raw, t)
    if po:
        act = dict(po["action"])
        if po["confirm"]:
            return _confirm(act, po["en"], po["ml"], lang)
        return _simple_action(act, _txt(lang, po["en"], po["ml"]), lang,
                              fail=_txt(lang, "I couldn't do that. It may need Device Owner or root access.",
                                        "അത് ചെയ്യാൻ കഴിഞ്ഞില്ല. ഡിവൈസ് ഓണർ അല്ലെങ്കിൽ റൂട്ട് വേണ്ടി വരും."))

    # --- a whole phrase from the chat set ("cheer me up", "are you a robot"), before word-spotting can misread it
    if _cfg.get("human", True) and not _S.get("wait") and not _S.get("_depth"):
        ds = persona.dataset_reply(t)
        if ds and persona.smalltalk(t, lang, _cfg.get("name") or "Sai", "") is None:
            return _out("say", ds, lang)
    # --- a learned skill: run what it stands for, if its rules/conditions hold right now
    if not _S.get("wait") and not _S.get("_depth"):
        sk = memory.match_skill(t)
        if sk and sk.get("commands"):
            okr, why = memory.check_rules(sk)
            if not okr:
                return _out("say", _txt(lang, "Not now: %s." % why, "ഇപ്പോൾ പറ്റില്ല: %s." % why), lang)
            first = sk["commands"][0]
            if norm(first) != t:
                _S["_depth"] = 1
                try:
                    res = _route(first, norm(first), lang)
                finally:
                    _S["_depth"] = 0
                if len(sk["commands"]) > 1 and res:
                    d = json.loads(res)
                    d["chain"] = sk["commands"][1:]
                    return json.dumps(d, ensure_ascii=False)
                return res
    # --- what Jerry has learned / forgetting a taught phrase
    if has_any(t, ["what have you learned", "what did you learn", "what you learned", "what do you know about me"]):
        return _out("say", memory.summary(lang), lang)
    mf = re.match(r"(?is)^\s*(?:forget|unlearn)\s+(?:the\s+)?(?:phrase\s+)?(.+?)\s*$", rawc)
    if mf and has_any(t, ["forget", "unlearn"]):
        ok = memory.forget_phrase(mf.group(1))
        return _out("say", _txt(lang, "Forgotten." if ok else "I hadn't learned that.",
                                "മറന്നു." if ok else "അത് ഞാൻ പഠിച്ചിട്ടില്ല."), lang)
    # --- continuous scrolling and its stop word
    asd = _S.get("autoscroll")
    if (asd or has_any(t, ["scrolling", "scroll"])) and has_any(t, STOP_W) and len(t.split()) <= 4:
        _S["autoscroll"] = None
        return _simple_action({"kind": "autoscroll_stop"}, _txt(lang, "Stopped.", "നിർത്തി."), lang)
    speed = "slow" if has_any(t, SLOW_W) else ("fast" if has_any(t, FAST_W) else ("normal" if has_any(t, MID_W) else None))
    scrollish = has_any(t, SCROLL_W + ["scrolling"])
    dirw = _scroll_dir(t) if (scrollish or has_any(t, DOWN_W + UP_W)) else None
    if (has_any(t, CONT_W) and (scrollish or dirw)) or (speed and (scrollish or asd) and len(t.split()) <= 6) \
            or (asd and dirw and len(t.split()) <= 4):
        d = dirw or (asd or {}).get("dir") or "down"
        sp = speed or (asd or {}).get("speed") or "normal"
        _S["autoscroll"] = {"dir": d, "speed": sp}
        names = {"slow": ("slowly", "പതുക്കെ"), "normal": ("at normal speed", "സാധാരണ വേഗത്തിൽ"),
                 "fast": ("fast", "വേഗത്തിൽ")}[sp]
        dn = {"down": ("down", "താഴേക്ക്"), "up": ("up", "മുകളിലേക്ക്"), "left": ("left", "ഇടത്തേക്ക്"),
              "right": ("right", "വലത്തേക്ക്")}[d]
        return _simple_action({"kind": "autoscroll", "dir": d, "speed": sp},
                              _txt(lang, "Scrolling %s %s. Say stop to stop." % (dn[0], names[0]),
                                   "%s %s സ്ക്രോൾ ചെയ്യുന്നു. നിർത്താൻ സ്റ്റോപ്പ് എന്ന് പറയൂ." % (dn[1], names[1])), lang)

    # --- app goals (search inside an app, tabs, websites, "where am I")
    if not _S.get("wait"):
        pl = mind.plan_for(rawc, t, lang, _ctx["apps"])
        if isinstance(pl, dict) and pl.get("kind") == "plan":
            _learned_labels(pl)
        if isinstance(pl, tuple):
            return _out("screen", "", lang, op=pl[1], target=pl[2])
        if pl and pl.get("kind") == "say_only":
            return _out("say", _txt(lang, pl["say_en"], pl["say_ml"]), lang)
        if pl:
            return _simple_action(pl, _txt(lang, pl["say_en"], pl["say_ml"]), lang,
                                  fail=_txt(lang, pl["fail_en"], pl["fail_ml"]),
                                  ok=_txt(lang, pl["ok_en"], pl["ok_ml"]))

    # --- "type hello and send"
    mt = re.match(r"(?is)^\s*(?:please\s+)?(?:type|dictate)\s+(.+?)\s*$", rawc)
    if mt and not _S.get("wait"):
        text, send_after = mt.group(1).strip(), False
        ms = re.search(r"(?is)^(.*?)[\s,]+(?:and|then)\s+(?:send|press send|send it)\s*$", text)
        if ms:
            text, send_after = ms.group(1).strip(), True
        if text:
            return _simple_action({"kind": "type", "text": text, "send": send_after}, "", lang,
                                  fail=tr("no_textbox", lang))
    # --- "send" after typing
    if _is_send_now(t):
        return _simple_action({"kind": "send_typed"}, "", lang,
                              fail=_txt(lang, "I couldn't find the send button.", "സെൻഡ് ബട്ടൺ കണ്ടില്ല."))
    # confirmations/cancels with nothing pending
    if t in ("yes", "ok", "okay", "അതെ", "ശരി") or (_is_no(t) and len(t.split()) <= 2 and not has_any(t, STOP_REC_W)):
        return _say("ok", lang)

    if has_any(t, REPEAT_W):
        return _out("say", _S["last_say"] or tr("ok", lang), lang)
    if has_any(t, HELP_W):
        return _say("help", lang)
    if has_any(t, TYPING_ON):
        _S["typing"] = True
        return _say("typing_on", lang)
    if has_any(t, TYPING_OFF):
        _S["typing"] = False
        return _say("typing_off", lang)

    is_email = has_any(t, EMAIL_W)
    is_call = has_any(t, CALL_W)
    is_send = has_any(t, SEND_W)
    is_wa = has_any(t, WA_W)
    is_tg = has_any(t, TG_W)
    is_alarm = has_any(t, ALARM_W)
    is_timer = has_any(t, TIMER_W)

    # --- install from the Play Store
    if has_any(t, INSTALL_W):
        name = _clean_name(strip_words(t, ["from play store", "from the play store", "from google play",
                                           "play store", "playstore", "app", "application", "ആപ്പ്",
                                           "പ്ലേ സ്റ്റോർ", "പ്ലേസ്റ്റോർ"]), INSTALL_W)
        return _begin("install", lang, **({"name": name} if name else {}))

    # --- colours on screen
    if has_any(t, COLOR_W) and (has_any(t, ["what", "which", "identify", "detect", "tell", "name", "find", "this",
                                            "screen", "here", "എന്ത്", "ഏത്"]) or len(t.split()) <= 3):
        return _simple_action({"kind": "colors"}, "", lang)

    # --- "show me videos": circle one and ask
    if has_any(t, BROWSE_W) and len(t.split()) <= 6 and not has_any(t, SEARCH_W):
        _S["browse_seen"] = []
        _S["browse_scrolls"] = 0
        return _out("screen", "", lang, op="browse", target="")

    # --- open the Mi Camera
    if has_any(t, OPEN_STRICT) and has_any(t, CAM_OPEN_W) and not has_any(t, ["permission"]):
        return _simple_action({"kind": "micam", "cmd": "open"}, (_txt(
            lang, "Camera is open. Say take photo, selfie, switch camera, portrait, slow motion or record video.",
            "ക്യാമറ തുറന്നു. ഫോട്ടോ എടുക്കൂ, സെൽഫി, ക്യാമറ മാറ്റൂ, പോർട്രെയ്റ്റ്, സ്ലോ മോഷൻ, അല്ലെങ്കിൽ വീഡിയോ എടുക്കൂ എന്ന് പറയൂ.") if _cfg.get("open_prompts", False) else " "),
            lang, fail=_txt(lang, "I couldn't open the camera.", "ക്യാമറ തുറക്കാൻ കഴിഞ്ഞില്ല."))

    # --- "open whatsapp" just opens it, then asks what to do
    if has_any(t, OPEN_STRICT) and not has_any(t, SEND_W) and not is_alarm and not is_timer:
        target = _clean_name(t, OPEN_STRICT)
        res = _try_open(target, lang) if target else None
        if res:
            return res

    # --- play a video on YouTube
    mplay = re.match(r"(?is)^\s*(?:please\s+)?(?:play|put on)\s+(.+?)\s*$", rawc)
    yt_ml = has_any(t, ["play", "പ്ലേ"]) and has_any(t, ["youtube", "യൂട്യൂബ്", "യൂട്യൂബിൽ"])
    if (mplay or yt_ml) and not _S.get("typing"):
        q = mplay.group(1) if mplay else strip_words(rawc, ["play", "പ്ലേ", "youtube", "യൂട്യൂബ്", "യൂട്യൂബിൽ",
                                                          "on", "in", "ചെയ്യൂ", "ചെയ്യ്"] + FILLER)
        q, pkg = _split_app(q)
        q = re.sub(r"(?i)\s*\b(?:on|in|from|at)\s+(?:you\s*tube)\b.*$", "", q).strip()
        if q and norm(q) not in PLAY_BARE and not (mplay and not yt_ml and norm(q) in ("pause",)):
            return _simple_action({"kind": "play_video", "query": q, "pkg": pkg or "com.google.android.youtube",
                                   "autoplay": True},
                                  _txt(lang, "Playing %s." % q, "%s പ്ലേ ചെയ്യുന്നു." % q), lang,
                                  fail=_txt(lang, "I couldn't find the video.", "വീഡിയോ കണ്ടില്ല."))

    # --- voice / video call on WhatsApp by name
    if is_wa and (has_any(t, VIDEO_CALL_W) or (is_call and not is_send)):
        return _start_wa_call(raw, t, lang, has_any(t, VIDEO_CALL_W))

    if is_email:
        return _parse_email(raw, t, lang)
    if is_alarm and has_any(t, ALARM_LIST_W):
        return _simple_action({"kind": "alarm_list", "lang": lang}, "", lang)
    if is_alarm and has_any(t, ALARM_CLEAR_W):
        act = {"kind": "alarm_clear", "lang": lang,
               "ok_say": "All alarms cancelled." if lang == "en" else "എല്ലാ അലാറങ്ങളും റദ്ദാക്കി.",
               "fail_say": "I couldn't cancel them." if lang == "en" else "റദ്ദാക്കാൻ കഴിഞ്ഞില്ല."}
        return _confirm(act, "Cancel all Jerry alarms?", "ജെറിയുടെ എല്ലാ അലാറങ്ങളും റദ്ദാക്കട്ടെ?", lang)
    if is_timer and not is_send:
        return _begin("timer", lang, **({"seconds": parse_duration(t)} if parse_duration(t) else {}))
    if is_alarm and not is_send:
        slots = {}
        hm = parse_time(t)
        if hm is None:
            sec = parse_duration(t)
            if sec:
                hm = _add_seconds_to_now(sec)
        if hm is not None:
            slots["hour"], slots["minute"] = hm
        if has_any(t, DAILY_W):
            slots["repeat"] = True
        return _begin("alarm", lang, **slots)
    if is_call and not is_send and not is_wa and not is_tg:
        return _parse_call(raw, t, lang)
    # "click telegram" / "tap 256GB" is a tap on the screen, not "message someone on Telegram"
    if re.match(r"(?i)^(?:please\s+|jerry\s+)?(?:double\s+)?(?:click|tap|press|touch|select|choose)\s+(?!send\b)\S", t) \
            and not re.search(r"\b(?:message|msg|text|mail|email|call|dial|ring)\b", t) and not _click_color(t) and not _tap_position(t):
        return _begin("click", lang, target=_clean_name(t, CLICK_W))
    if is_wa or is_tg or (is_send and not is_call and not has_any(t, OPEN_W)):
        return _parse_msg("telegram" if is_tg and not is_wa else (_usual_chat_app(t) if not is_wa else "whatsapp"), raw, t, lang)
    if is_call:
        return _parse_call(raw, t, lang)

    # --- toggles and volume
    feat = None
    for key, disp, words in FEATURES:
        if has_any(t, words):
            feat = (key, disp)
            break
    wants_state = has_any(t, ON_W + OFF_W) or has_any(t, ["toggle", "switch"])
    if feat and wants_state and len(t.split()) <= 8:
        state = "off" if has_any(t, OFF_W) else ("on" if has_any(t, ON_W) else "toggle")
        key, disp = feat
        act = {"kind": "toggle", "feature": key, "state": state, "name": disp, "lang": lang,
               "ok_say": "Done." if lang == "en" else "ശരി.",
               "fail_say": "I couldn't change %s." % disp if lang == "en" else "%s മാറ്റാൻ കഴിഞ്ഞില്ല." % disp}
        if key in CONFIRM_FEATURES:
            word = {"on": "on", "off": "off", "toggle": "toggle"}[state]
            return _confirm(act, "Turn %s %s?" % (disp, word) if state != "toggle" else "Toggle %s?" % disp,
                            "%s %s ചെയ്യട്ടെ?" % (disp, {"on": "ഓൺ", "off": "ഓഫ്", "toggle": "മാറ്റം"}[state]), lang)
        return _out("execute", "", lang, action=act)
    if has_any(t, VOLUME_W):
        if has_any(t, ["unmute", "അൺമ്യൂട്ട്"]):
            d = "unmute"
        elif has_any(t, ["mute", "silent", "മ്യൂട്ട്"]):
            d = "mute"
        elif has_any(t, ["max", "maximum", "full", "മാക്സ്"]):
            d = "max"
        elif has_any(t, ["down", "lower", "decrease", "reduce", "കുറയ്ക്ക", "കുറക്ക", "കുറ"]):
            d = "down"
        elif has_any(t, ["up", "increase", "raise", "louder", "കൂട്ട"]):
            d = "up"
        else:
            return _say("vol_ask", lang)
        return _simple_action({"kind": "volume", "dir": d}, "", lang)

    # --- career: resume, job search, job filter, news (career.py)
    cr = career.parse(raw, t)
    if cr:
        if cr.get("screen"):
            return _out("screen", "", lang, op="jobs", target="")
        act = dict(cr["action"])
        k = act["kind"]
        if k == "open_url":
            return _simple_action(act, _txt(lang, "Opening %s jobs for %s." % (act["site"], act["keyword"]),
                                            "%s ജോലികൾ തുറക്കുന്നു." % act["site"]), lang,
                                  ok=_txt(lang, "Say filter jobs once the page has loaded.", "പേജ് ലോഡ് ആയാൽ ഫിൽറ്റർ ജോബ്സ് എന്ന് പറയൂ."),
                                  fail=_txt(lang, "I couldn't open that link.", "ആ ലിങ്ക് തുറക്കാൻ കഴിഞ്ഞില്ല."))
        if k == "news":
            return _simple_action(act, _txt(lang, "Let me get the headlines.", "തലക്കെട്ടുകൾ എടുക്കട്ടെ."), lang,
                                  fail=_txt(lang, "I couldn't get the news. Check your internet.", "വാർത്ത എടുക്കാൻ കഴിഞ്ഞില്ല. ഇന്റർനെറ്റ് നോക്കൂ."))
        return _simple_action(act, "", lang, fail=_txt(lang, "I couldn't do that to your resume.", "റെസ്യൂമെയിൽ അത് ചെയ്യാൻ കഴിഞ്ഞില്ല."))

    # --- click by colour (optionally inside an area): "click red", "click the red button at the bottom right"
    col = _click_color(t)
    if col:
        reg, rname = _region(t)
        act = {"kind": "click_color", "color": col}
        if reg:
            act["region"] = reg
        where = (" at the " + rname) if rname else ""
        return _simple_action(act, "", lang,
                              ok=_txt(lang, "Clicked the %s area%s." % (col, where), "%s ഭാഗത്ത് ക്ലിക്ക് ചെയ്തു." % col),
                              fail=_txt(lang, "I can't see anything %s%s on the screen." % (col, where), "സ്ക്രീനിൽ %s കാണുന്നില്ല." % col))

    # --- click by position: "click top right corner"
    pos = _tap_position(t)
    if pos:
        x, y, name = pos
        return _simple_action({"kind": "tap_at", "x": x, "y": y}, "", lang,
                              ok=_txt(lang, "Clicked the %s." % name, "ക്ലിക്ക് ചെയ്തു."),
                              fail=_txt(lang, "I couldn't tap there.", "അവിടെ ടാപ്പ് ചെയ്യാൻ കഴിഞ്ഞില്ല."))

    # --- air hand mode: a cursor fixed in the middle, clicked with a hand gesture (front camera)
    if has_any(t, ["air hand", "airhand", "air-hand", "hand mode", "hand cursor", "എയർ ഹാൻഡ്"]):
        if has_any(t, ["stop", "off", "exit", "close", "end", "disable", "turn off", "നിർത്ത"]):
            return _simple_action({"kind": "airhand", "on": False}, " ", lang)
        return _simple_action({"kind": "airhand", "on": True}, " ",
            lang, fail=_txt(lang, "I couldn't start air hand mode. Check camera permission and the hand model.",
                            "എയർ ഹാൻഡ് മോഡ് തുടങ്ങാൻ കഴിഞ്ഞില്ല."))

    # --- pull down the top-right (quick settings / control center) or top-left (notifications) panel
    if has_any(t, EXPAND_QS_W):
        return _simple_action({"kind": "edge_swipe", "corner": "right", "expanded": True},
                              _txt(lang, "Expanded quick settings.", "എക്സ്പാൻഡഡ് ക്വിക്ക് സെറ്റിംഗ്സ്."), lang)
    if has_any(t, SWIPE_TR_W) and not has_any(t, ["turn on", "turn off", "switch on", "switch off", "enable", "disable"]):
        return _simple_action({"kind": "edge_swipe", "corner": "right", "expanded": False},
                              _txt(lang, "Quick settings.", "ക്വിക്ക് സെറ്റിംഗ്സ്."), lang)
    if has_any(t, SWIPE_TL_W):
        return _simple_action({"kind": "edge_swipe", "corner": "left", "expanded": False},
                              _txt(lang, "Notifications.", "നോട്ടിഫിക്കേഷൻ."), lang)

    # --- camera by the marks you made in mark mode (photo, video, selfie, portrait ...)
    cam = _mark_cam(t, lang)
    if cam:
        return cam

    # --- camera commands (Mi Camera)
    cam = _micam(t, lang, raw)
    if cam:
        return cam

    # --- pictures / videos on the screen
    if has_any(t, ["pictures on screen", "images on screen", "videos on screen", "what pictures", "what images",
                   "find images", "find pictures", "find the video", "any video here", "any pictures here",
                   "images here", "pictures here", "ചിത്രങ്ങൾ", "ഫോട്ടോകൾ കാണിക്കൂ"]):
        return _out("screen", "", lang, op="media", target="")

    # --- screen reading and taps
    if has_any(t, READ_W):
        return _out("screen", "", lang, op="read", target="")
    if has_any(t, DOUBLE_W):
        return _simple_action({"kind": "double_tap"}, "", lang)
    for op, words in OP_WORDS.items():
        if has_any(t, words) and len(t.split()) <= 7:
            return _begin(op, lang, target=_clean_name(strip_words(t, words)))

    # --- typing / keyboard
    if has_any(t, ENTER_W):
        return _simple_action({"kind": "ime_enter"}, "", lang)
    if has_any(t, CLEAR_W):
        return _simple_action({"kind": "clear_text"}, "", lang)
    if has_any(t, TYPE_W) and not has_any(t, CLICK_W):
        m = re.match(r"(?is)^\s*(?:please\s+)?(?:type|write|dictate|enter text)\s+(.+?)\s*$", rawc)
        text = m.group(1) if m else strip_words(rawc, TYPE_W + FILLER)
        send_after = False
        ms = re.search(r"(?is)^(.*?)[\s,]+(?:and|then)\s+(?:send|press send|send it)\s*$", text or "")
        if ms:
            text, send_after = ms.group(1).strip(), True
        if text:
            return _simple_action({"kind": "type", "text": text, "send": send_after}, "", lang,
                                  fail=tr("no_textbox", lang))
        _S["typing"] = True
        return _say("typing_on", lang)

    if has_any(t, CLICK_W):
        return _begin("click", lang, target=_clean_name(t, CLICK_W))

    if has_any(t, RECENTS_W):
        return _simple_action({"kind": "global", "op": "recents"}, "", lang)
    if has_any(t, NOTIF_PANEL_W):
        return _simple_action({"kind": "global", "op": "notifications"}, "", lang)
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

    # --- Google / YouTube search
    if has_any(t, SEARCH_W):
        q0 = strip_words(rawc, SEARCH_W + ["for", "please", "jerry"] + FILLER)
        q1, pkg1 = _split_app(re.sub(r"\s+", " ", q0).strip())
        if pkg1 and pkg1 != "com.google.android.youtube" and q1:
            return _simple_action({"kind": "play_video", "query": q1, "pkg": pkg1, "autoplay": False},
                                  _txt(lang, "Searching for %s." % q1, "%s തിരയുന്നു." % q1), lang,
                                  fail=_txt(lang, "I couldn't search there.", "അവിടെ തിരയാൻ കഴിഞ്ഞില്ല."))
        site = "youtube" if has_any(t, ["youtube", "യൂട്യൂബ്"]) else "google"
        q = re.sub(r"(?i)\b(on|in)\s+(google|youtube)\b", " ", rawc)
        q = strip_words(q, SEARCH_W + ["youtube", "യൂട്യൂബ്", "for", "about", "please", "jerry"] + FILLER)
        q = re.sub(r"\s+", " ", q).strip()
        return _begin("search", lang, site=site, **({"query": q} if q else {}))

    if has_any(t, WEATHER_W):
        return _out("weather", "", lang)
    if has_any(t, TIME_W):
        return _out("say", time.strftime("It's %I:%M %p." if lang == "en" else "സമയം %I:%M %p ആണ്."), lang)
    if has_any(t, DATE_W):
        return _out("say", time.strftime("Today is %A, %d %B." if lang == "en" else "ഇന്ന് %d %B, %A ആണ്."), lang)

    if t in {norm(x) for x in HELLO_W} or (len(t.split()) <= 2 and has_any(t, HELLO_W)):
        return _say("hello", lang)

    if _cfg.get("human", True):
        st = persona.smalltalk(t, lang, _cfg.get("name") or "Sai", _usual_chat_top())
        if st:
            reply, offer = st
            if offer:
                _S["wait"], _S["intent"], _S["lang"] = "offer", "offer", lang
                _S["slots"] = {"command": offer}
            return _out("say", reply, lang)
        ds = persona.dataset_reply(t)
        if ds:
            return _out("say", ds, lang)

    # --- nothing matched: it is saved in My learning (numbered) for later training; an open question then goes to Google AI Mode
    _lern = modes.save(raw, lang, "question" if gemini.worth_asking(raw) else "unknown") if not _S.get("_depth") else 0
    if not _S.get("_depth") and gemini.worth_asking(raw):
        if _cfg.get("ai") and modes.enabled("google_ai"):
            return _ask_ai(rawc or raw, lang)
        lib = library.answer(rawc or raw)                                # AI Mode is off, but the books can still answer
        if lib:
            return _simple_action({"kind": "chat_show", "question": rawc or raw, "show": lib["show"], "speak": lib["say"]},
                                  " ", lang, fail="I couldn't show that.")

    _S["misses"] += 1
    if _S["misses"] == 1 and 2 <= len(t.split()) <= 8 and not _S.get("_depth"):
        # curiosity: ask what it means, then remember the answer
        _S["wait"], _S["intent"], _S["lang"] = "curious", "curious", lang
        _S["slots"] = {"phrase": t}
        return _out("say", _txt(
            lang, "I don't know \"%s\" yet%s. What should I do when you say that? For example, open an app or search for it." % (raw.strip(), (" (saved as item %d in My learning)" % _lern) if _lern else ""),
            "\"%s\" എനിക്ക് അറിയില്ല. ഇത് പറയുമ്പോൾ ഞാൻ എന്ത് ചെയ്യണം? ഉദാഹരണത്തിന് ഒരു ആപ്പ് തുറക്കുക, അല്ലെങ്കിൽ തിരയുക." % raw.strip()), lang)
    if _S["misses"] >= 2:
        return _out("say", _txt(lang, "I don't know that yet%s. Try saying help." % ((" (saved as item %d)" % _lern) if _lern else ""),
                                "അത് എനിക്ക് അറിയില്ല. സഹായം എന്ന് പറഞ്ഞു നോക്കൂ."), lang)
    return _say("sorry", lang)




def _usual_chat_top():
    """The app you use most (a name Jerry can open), or ''."""
    try:
        top = memory.most_used("app:")
        return top.split(":", 1)[1] if top else ""
    except Exception:
        return ""


CAM_MARK_SHOT = ["photo", "take photo", "click photo", "shutter", "capture", "shutter button"]
CAM_MARK_VIDEO = ["video", "record", "record video", "start recording", "video record"]
CAM_MARK_STOP = ["stop recording", "stop video", "stop", "video stop"]
CAM_MARK_VMODE = ["video mode", "video tab"]
CAM_MARK_FLIP = ["selfie", "flip", "flip camera", "switch camera", "front camera"]


def _mk(labels):
    """The first of these names Sai has marked: {'label','pkg','x','y','sw','sh'} or None."""
    have = {m["label"]: m for m in teach.marks()}
    for lb in labels:
        k = teach.norm_label(lb)
        if k in have:
            return have[k]
    return None


def _mark_step(m):
    return {"op": "mark", "x": m["x"], "y": m["y"], "sw": m.get("sw", 0), "sh": m.get("sh", 0), "labels": [m["label"]]}


def _mark_cam(t, lang):
    """Photo / video / selfie / portrait / other modes, done by pressing the spots marked in mark mode. None if not marked."""
    if not (has_any(t, PHOTO_W + VIDEO_W + STOP_REC_W + SELFIE_W) or any(has_any(t, w) for w, _ in CAM_MODES)):
        return None
    shot = _mk(CAM_MARK_SHOT)
    vid = _mk(CAM_MARK_VIDEO)
    pkg = (shot or vid or {}).get("pkg") or "com.android.camera"
    if has_any(t, STOP_REC_W):
        st = _mk(CAM_MARK_STOP) or vid
        if not st:
            return None
        return _plan_cam([_mark_step(st)], st["pkg"], lang, _txt(lang, "Video saved.", "വീഡിയോ സേവ് ചെയ്തു."), reopen=False)
    steps = []
    selfie = has_any(t, SELFIE_W)
    video = has_any(t, VIDEO_W) or bool(re.search(r"\bvideo\b", t))
    mode_mark = None
    mode_name = ""
    for words, mode in CAM_MODES:
        if has_any(t, words):
            mode_name = mode
            mode_mark = _mk([mode + " mode", mode])
            break
    if mode_name and not mode_mark:
        return None                                   # that mode has no mark: the old Mi Camera route handles it
    if selfie:
        sf = _mk(["selfie video"] if video else ["selfie photo"]) or _mk(CAM_MARK_FLIP)
        if not sf:
            return None
        steps.append(_mark_step(sf))
    if video:
        vm = _mk(CAM_MARK_VMODE)
        if vm:
            steps.append(_mark_step(vm))
        if not vid:
            return None
        steps.append({"op": "wait", "ms": 600})
        steps.append(_mark_step(vid))
        say = _txt(lang, "Recording. Say stop recording when done.", "റെക്കോർഡ് ചെയ്യുന്നു. കഴിഞ്ഞാൽ സ്റ്റോപ്പ് റെക്കോർഡിംഗ് എന്ന് പറയൂ.")
        return _plan_cam(steps, pkg, lang, say)
    if mode_mark:
        steps.append(_mark_step(mode_mark))
        steps.append({"op": "wait", "ms": 700})
    if not shot:
        return None
    steps.append(_mark_step(shot))
    return _plan_cam(steps, pkg, lang, _txt(lang, "Photo taken.", "ഫോട്ടോ എടുത്തു."))


def _plan_cam(steps, pkg, lang, ok, reopen=True):
    out = []
    if reopen:
        out = [{"op": "open", "pkg": pkg}, {"op": "wait", "ms": 1500}]
    return _simple_action({"kind": "plan", "pkg": "", "steps": out + steps, "deadline_ms": 30000}, "", lang, ok=ok,
                          fail=_txt(lang, "I couldn't use the camera marks.", "ക്യാമറ മാർക്കുകൾ ഉപയോഗിക്കാൻ കഴിഞ്ഞില്ല."))


def _micam(t, lang, raw=""):
    """Commands for the Mi Camera app (com.android.camera). Returns an action or None."""
    def act(cmd, say="", ok="", fail="", **kw):
        d = {"kind": "micam", "cmd": cmd}
        d.update(kw)
        return _simple_action(d, say, lang, fail=fail or _txt(lang, "I couldn't do that in the camera.",
                                                              "ക്യാമറയിൽ അത് ചെയ്യാൻ കഴിഞ്ഞില്ല."), ok=ok)
    if has_any(t, STOP_REC_W):
        return act("video_stop", ok=_txt(lang, "Video saved.", "വീഡിയോ സേവ് ചെയ്തു."))
    for words, mode in CAM_MODES:
        if has_any(t, words):
            shoot = has_any(t, CAM_SHOOT_W) and mode not in ("Panorama", "Documents", "Clone")
            return act("mode", mode=mode, shoot=shoot,
                       say=_txt(lang, "%s." % mode, "%s." % mode),
                       ok=_txt(lang, "Done." if shoot else "%s is on." % mode, "ശരി."))
    if has_any(t, ZOOM_W) or re.search(r"\b(0\.6|1|2)\s*x\b", t):
        z = "2" if (re.search(r"\b2\s*x\b", t) or "zoom in" in t or "two" in t) else \
            ("0.6" if (has_any(t, ["wide", "zoom out"]) or re.search(r"\b0\.6\b", t)) else "1X")
        return act("zoom", zoom=z, ok=_txt(lang, "Zoom %s." % z.lower(), "സൂം %s." % z.lower()))
    if has_any(t, VIDEO_W):
        return act("video_start", ok=_txt(lang, "Recording. Say stop recording when done.",
                                         "റെക്കോർഡ് ചെയ്യുന്നു. കഴിഞ്ഞാൽ സ്റ്റോപ്പ് റെക്കോർഡിംഗ് എന്ന് പറയൂ."),
                   fail=_txt(lang, "I couldn't start recording.", "റെക്കോർഡിംഗ് തുടങ്ങാൻ കഴിഞ്ഞില്ല."))
    if has_any(t, SWITCH_CAM_W):
        return act("switch", fail=_txt(lang, "I couldn't switch the camera.", "ക്യാമറ മാറ്റാൻ കഴിഞ്ഞില്ല."))
    if has_any(t, SELFIE_W):
        return act("selfie", ok=_txt(lang, "Selfie taken.", "സെൽഫി എടുത്തു."),
                   fail=_txt(lang, "I couldn't take the selfie.", "സെൽഫി എടുക്കാൻ കഴിഞ്ഞില്ല."))
    if has_any(t, PHOTO_W):
        return act("photo", ok=_txt(lang, "Photo taken.", "ഫോട്ടോ എടുത്തു."),
                   fail=_txt(lang, "I couldn't take the photo.", "ഫോട്ടോ എടുക്കാൻ കഴിഞ്ഞില്ല."))
    if has_any(t, ["camera flash", "flash in camera", "camera hdr"]) or t in ("hdr", "turn on hdr", "turn off hdr"):
        return act("hdr" if "hdr" in t else "flash")
    if has_any(t, ["last photo", "open gallery", "show my photos", "gallery"]) and not has_any(t, OPEN_STRICT + ["open"]) or \
            has_any(t, ["last photo", "open gallery"]):
        return act("gallery")
    return None


def _usual_chat_app(t):
    """No app named: use the app you usually message this person on, else the chat app you use most, else WhatsApp."""
    for c in _ctx["contacts"]:
        nm = (c.get("name") or "").lower()
        if nm and nm in t:
            hit = memory.best_link("contact:" + nm, "app:")
            if hit in ("app:telegram", "app:whatsapp"):
                return hit.split(":", 1)[1]
    top = memory.most_used("app:")
    return top.split(":", 1)[1] if top in ("app:telegram", "app:whatsapp") else "whatsapp"


def _learned_labels(plan):
    """Put the button names that worked before in front of the planned ones, and count the app as used."""
    key = plan.get("key")
    if not key:
        return plan
    memory.count_use("app:" + key)
    for st in plan.get("steps", []):
        if st.get("op") == "click":
            extra = [x for x in memory.aliases(key, st.get("labels", [])) if x not in st["labels"]]
            st["labels"] = extra + list(st["labels"])
    return plan



CLICK_W = ["click", "tap", "press", "touch", "ക്ലിക്ക്", "ടാപ്പ്"]
COLOR_CLICK = {"red": ["red", "ചുവപ്പ്", "ചുവന്ന"], "orange": ["orange", "ഓറഞ്ച്"], "yellow": ["yellow", "മഞ്ഞ"],
               "green": ["green", "പച്ച"], "teal": ["teal"], "cyan": ["cyan"], "blue": ["blue", "നീല"],
               "purple": ["purple", "violet", "വയലറ്റ്"], "magenta": ["magenta"], "pink": ["pink", "പിങ്ക്"],
               "black": ["black", "കറുപ്പ്", "കറുത്ത"], "white": ["white", "വെള്ള"], "gray": ["gray", "grey", "ചാര"]}


def _tap_position(t):
    """'click top right corner' -> (x, y, 'top right corner') as fractions of the screen, else None."""
    if not has_any(t, CLICK_W):
        return None
    w = t.split()
    top = any(x in w for x in ["top", "upper"])
    bottom = any(x in w for x in ["bottom", "lower"])
    left = "left" in w
    right = "right" in w
    centre = any(x in w for x in ["center", "centre", "middle"])
    corner = "corner" in w or "corners" in w
    if not (top or bottom or left or right or centre):
        return None
    # "click the left button" / "click right" alone are not screen positions
    if not (corner or centre or ((top or bottom) and (left or right or centre))):
        return None
    x = 0.06 if left else (0.94 if right else 0.5)
    y = 0.08 if top else (0.90 if bottom else 0.5)
    name = " ".join(p for p in [("top" if top else "bottom" if bottom else ""),
                                ("left" if left else "right" if right else ""),
                                ("center" if centre and not (left or right or top or bottom) else "")] if p)
    return x, y, (name + (" corner" if corner else "")).strip() or "middle"


def _region(t):
    """Words like top / bottom / middle / left / right -> ([x0, y0, x1, y1] fractions of the screen, name), else (None, "")."""
    w = t.split()
    top = any(x in w for x in ["top", "upper"])
    bottom = any(x in w for x in ["bottom", "lower"])
    left = "left" in w
    right = "right" in w
    mid = any(x in w for x in ["center", "centre", "middle"])
    if not (top or bottom or left or right or mid):
        return None, ""
    y0, y1 = (0.0, 0.35) if top else ((0.65, 1.0) if bottom else ((0.3, 0.7) if mid else (0.0, 1.0)))
    x0, x1 = (0.0, 0.4) if left else ((0.6, 1.0) if right else ((0.3, 0.7) if (mid and not (top or bottom)) else (0.0, 1.0)))
    name = " ".join(p for p in [("top" if top else "bottom" if bottom else ""), ("left" if left else "right" if right else ""),
                                ("middle" if mid else "")] if p)
    return [x0, y0, x1, y1], name


def _click_color(t):
    """'click red', 'tap the blue button' -> 'red' / 'blue', else None."""
    if not (has_any(t, CLICK_W) or re.search(r"\b(shutter|capture button|record button)\b", t)):
        return None
    for name, words in COLOR_CLICK.items():
        if has_any(t, words):
            return name
    return None


def _tutor_out(text, ask, wait="tutor_quiz"):
    """Tutor speech goes out verbatim (no persona variants). While a quiz runs Jerry keeps listening."""
    if ask:
        _S["wait"] = wait
        _S["lang"] = "en"
    _S["last_say"] = text
    return json.dumps({"type": "say", "say": text, "lang": "en"}, ensure_ascii=False)


def _fmt12(h, m):
    return "%d:%02d %s" % (h % 12 or 12, m, "AM" if h < 12 else "PM")


def _relay_plan(rl, lang):
    name, when, msg, via, video = rl
    h = m = None
    if when:
        tm = parse_time(norm(when))
        if not tm:
            return _say(_txt(lang, "I didn't catch the time for that call.", "കോൾ ചെയ്യേണ്ട സമയം മനസ്സിലായില്ല."), lang)
        h, m = tm
    found = _find_contacts(name, need="phone")
    if not found:
        return _say("no_contact", lang, x=name)
    c = found[0][1]
    kind_en = "video call" if video else "voice call"
    if via == "phone":
        act = {"kind": "relay_call", "via": "phone", "name": c["name"], "phone": c["phone"], "hour": h, "minute": m, "message": msg}
        if msg:
            en = ("At %s I will call %s, say: %s, and record the reply. Jerry will tell them the call is recorded. Go ahead?"
                  % (_fmt12(h, m), c["name"], msg))
        else:
            en = "At %s I will phone %s. Go ahead?" % (_fmt12(h, m), c["name"])
        ml = "%s ന് %s നെ വിളിക്കട്ടെ?" % (_fmt12(h, m), c["name"])
        return _confirm(act, en, ml, lang)
    app = "Telegram X" if via == "telegram" else "WhatsApp"
    if when is None:
        act = {"kind": "tg_call", "name": c["name"], "phone": c["phone"], "video": video,
               "ok_say": "Calling %s on Telegram." % c["name"], "fail_say": "I couldn't start the Telegram call."}
        return _confirm(act, "Start a Telegram %s with %s?" % (kind_en, c["name"]),
                        "%s നെ ടെലിഗ്രാമിൽ വിളിക്കട്ടെ?" % c["name"], lang)
    act = {"kind": "relay_call", "via": via, "name": c["name"], "phone": c["phone"], "hour": h, "minute": m,
           "video": video, "message": ""}
    en = "At %s I will start a %s %s with %s. The phone must be unlocked then." % (_fmt12(h, m), app, kind_en, c["name"])
    if msg:
        en += " I can't speak a message on %s calls, so I will only ring." % app
    return _confirm(act, en + " Go ahead?", "%s ന് %s നെ %s വിളിക്കട്ടെ?" % (_fmt12(h, m), c["name"], app), lang)


def _simple_action(action, say, lang, fail=None, ok=""):
    if action.get("kind") not in ("autoscroll", "autoscroll_stop"):
        _S["autoscroll"] = None     # any other action stops the auto-scroll (Kotlin does the same)
    action["ok_say"] = ok        # "say" is spoken before the action; "ok" after it succeeded
    action["lang"] = lang
    action["fail_say"] = fail or ("I couldn't do that." if lang == "en" else "അത് ചെയ്യാൻ കഴിഞ്ഞില്ല.")
    if not say and _cfg.get("human", True) and not _S.get("_depth"):
        say = persona.opener(action.get("kind", ""), lang)        # "Sure." before it acts, now and then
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
    sp, rc, _ = phototools.call_opts(raw)
    if sp or rc:
        _S["call_opts"] = {"speaker": sp, "record": rc}
        raw = phototools.call_opts(raw)[2]
        t = phototools.call_opts(t)[2]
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


def _idwords(n):
    """'row_feed_button_like' -> 'row feed button like' (used when a node has no text)."""
    return (n.get("r") or "").replace("_", " ").replace("-", " ").strip()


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


def handle_screen(op, target, nodes_json, app_label="", screen_ctx="", pkg=""):
    if target:
        target = re.sub(r"(?i)(\d)\s+(gb|mb|tb|kb|mp|fps|k|p)\b", r"\1\2", target)
    lang = _S["lang"] if _S.get("intent") else ("ml" if is_ml(target) else "en")
    try:
        nodes = json.loads(nodes_json)
    except Exception:
        nodes = []
    _S["autoscroll"] = None
    app_key = mind.key_for_pkg(pkg, app_label)
    memory.observe(app_key, nodes)
    if op == "where":
        reset()
        return _out("say", mind.where_am_i(nodes, pkg, app_label, screen_ctx, lang)[1 if lang == "ml" else 0], lang)
    if op == "media":
        reset()
        return _out("say", describe_media(nodes, lang), lang)
    if op == "tab":
        act = mind.tab_action_for_screen(app_key, pkg, target, lang) if app_key else None
        if act:
            _learned_labels(act)
            act["lang"] = lang
            act["ok_say"] = ""
            act["fail_say"] = _txt(lang, act["fail_en"], act["fail_ml"])
            reset()
            return _out("execute", "", lang, action=act)
        op = "click"
    if op == "jobs":
        reset()
        jobs = career.analyze_jobs(nodes)
        if not jobs:
            return _out("say", _txt(lang, "I can't see any matching entry-level cybersecurity roles yet. Scroll down and ask me again.",
                                    "ചേരുന്ന ജോലികൾ കാണുന്നില്ല. സ്ക്രോൾ ചെയ്ത് വീണ്ടും ചോദിക്കൂ."), lang)
        parts = ["Match %d: %s." % (i + 1, j[0]) for i, j in enumerate(jobs[:3])]
        return _out("say", "Found %d matching roles. %s" % (len(jobs), " ".join(parts)) if lang == "en"
                    else "%d ജോലികൾ കണ്ടു. %s" % (len(jobs), " ".join(parts)), lang)
    if op == "read":
        return describe_screen(nodes, app_label, lang)
    if op == "browse":
        if _S.get("intent") != "browse":
            _S["browse_seen"] = []
            _S["browse_scrolls"] = 0
        if screen_ctx == "shorts" and _S.get("browse_backs", 0) < 2:
            # Shorts is a vertical player, not a list: go back to the feed first
            _S["browse_backs"] = _S.get("browse_backs", 0) + 1
            _S["wait"], _S["intent"], _S["lang"] = "browse", "browse", lang
            return _out("execute", "", lang, action={"kind": "back", "then": "browse", "lang": lang,
                                                     "ok_say": "", "fail_say": ""})
        if not nodes:
            reset()
            return _say("no_screen", lang)
        return _browse_next(nodes, lang)
    if op == "click" and target and teach.known(target):
        tl = teach.find(target, nodes, pkg)          # something Sai taught beats a text guess, even on a sparse screen
        if tl:
            reset()
            return _out("execute", "", lang, action={"kind": "tap_rect", "b": tl["b"], "lang": lang,
                                                     "ok_say": ("Tapped %s." % teach.norm_label(target)) if lang == "en" else "ശരി, ചെയ്തു.", "fail_say": "I couldn't press it."})
    if op == "click" and target and teach.norm_label(target) in ("shutter", "capture", "take photo", "camera") \
            and "camera" in (pkg or "").lower():
        reset()
        return _out("execute", "", lang, action={"kind": "micam", "cmd": "photo", "ok_say": "Photo taken.", "lang": lang,
                                                 "fail_say": "I couldn't take the photo."})
    if not nodes:
        reset()
        return _say("no_screen", lang)
    if op == "click" and target:
        plain = re.sub(r"(?i)\b(?:the|button|icon|option|key|symbol)\b", " ", target)
        plain = re.sub(r"\s+", " ", plain).strip()
        if plain:
            target = plain                         # "shutter button" must not match any other "button"
    wanted, neg = [], []
    if op in OPS:
        base = mind.labels_for(app_key, op)
        wanted = [x for x in memory.aliases(app_key, base) + base if not x.startswith("id:")] + list(OPS[op]["w"])
        neg = OPS[op]["neg"]
    if target:
        wanted.append(target)
    best, best_s, via_id = None, 0.0, False
    for n in nodes:
        lab = _label(n)
        sc = _label_score(wanted, neg, lab) if lab else 0.0
        by_id = False
        iw = _idwords(n)
        if iw:
            sid = _label_score(wanted, neg, iw) * 0.85
            if sid > sc:
                sc, by_id = sid, True
        if sc <= 0:
            continue
        if n.get("c"):
            sc += 0.05
        if sc > best_s:
            best, best_s, via_id = n, sc, by_id
    if (not best or best_s < 0.6) and op == "click" and target:
        tl = teach.find(target, nodes, pkg, seeds=True)
        if tl:
            reset()
            return _out("execute", "", lang, action={"kind": "tap_rect", "b": tl["b"], "lang": lang,
                                                     "ok_say": "Done." if lang == "en" else "ശരി, ചെയ്തു.", "fail_say": "I couldn't press it."})
        reset()
        return _out("execute", "", lang, action={"kind": "click_text", "text": target, "lang": lang, "ok_say": "Done." if lang == "en" else "ശരി, ചെയ്തു.",
                                                 "fail_say": teach.ask(target)})
    if not best or best_s < 0.6:
        seen, see = set(), []
        for n in nodes:
            lab = _label(n)
            if lab and n.get("c") and lab.lower() not in seen and len(lab) <= 40:
                seen.add(lab.lower())
                see.append(lab)
            if len(see) >= 6:
                break
        reset()
        if see:
            return _say("no_target2", lang, x=target or op, see=", ".join(see))
        return _say("no_target", lang, x=target or op)
    label = _label(best)
    if not label or via_id:
        label = label or ""
    act = {"kind": "ui_click", "label": label or ("id:" + (best.get("r") or "")), "rid": best.get("r") or "",
           "op": op,
           "verify": (mind.PROFILES.get(app_key or "", {}).get("verify", {}) or {}).get(op, []),
           "ok_say": "Done." if lang == "en" else "ശരി, ചെയ്തു.",
           "fail_say": "I couldn't press it." if lang == "en" else "അത് അമർത്താൻ കഴിഞ്ഞില്ല.",
           "lang": lang}
    verb_en = {"like": "Like it", "share": "Share it", "subscribe": "Subscribe", "follow": "Follow"}.get(op, "Click")
    verb_ml = {"like": "ലൈക്ക് ചെയ്യട്ടെ", "share": "ഷെയർ ചെയ്യട്ടെ", "subscribe": "സബ്സ്ക്രൈബ് ചെയ്യട്ടെ",
               "follow": "ഫോളോ ചെയ്യട്ടെ"}.get(op)
    risky = re.search(r"(?i)\b(?:send|pay|buy|order|delete|remove|uninstall|install|purchase|confirm|submit|transfer|sign out|log ?out)\b", label or "")
    spoken = op == "click" and target and best_s >= 0.8 and not risky          # you said the words you can see: just click it
    if _cfg.get("confirm_screen", True) and op not in QUIET_OPS and not spoken:
        shown = label or _idwords(best) or target or op
        if op == "click" or not verb_ml:
            en = "Click %s?" % shown
            ml = "%s ക്ലിക്ക് ചെയ്യട്ടെ?" % shown
        else:
            en = "%s? I found the button %s." % (verb_en, shown)
            ml = "%s? %s ബട്ടൺ കണ്ടു." % (verb_ml, shown)
        _S["lang"] = lang
        return _confirm(act, en, ml, lang)
    reset()
    return _out("execute", tr("going", lang), lang, action=act)


def describe_media(nodes, lang):
    """Pictures and videos on the screen, found from the app's own picture/video views (not pixel analysis)."""
    pics, vids = [], []
    sw = max([n["b"][2] for n in nodes if n.get("b")] or [1080])
    sh = max([n["b"][3] for n in nodes if n.get("b")] or [2400])
    for n in nodes:
        if not n.get("m") or not n.get("b"):
            continue
        b = n["b"]
        w, h = b[2] - b[0], b[3] - b[1]
        if w < sw * 0.2 or h < sh * 0.05:
            continue
        pos = "top" if (b[1] + b[3]) / 2 < sh / 3 else ("bottom" if (b[1] + b[3]) / 2 > sh * 2 / 3 else "middle")
        shape = "wide" if w / float(max(h, 1)) >= 1.15 else ("tall" if h / float(max(w, 1)) >= 1.15 else "square")
        (vids if n.get("m") == "video" else pics).append((pos, shape))
    if not pics and not vids:
        return _txt(lang, "I can't see any pictures or videos here.", "ഇവിടെ ചിത്രങ്ങളോ വീഡിയോകളോ കാണുന്നില്ല.")
    parts = []
    if vids:
        parts.append("%d video%s (%s)" % (len(vids), "" if len(vids) == 1 else "s", ", ".join("%s %s" % (s, p) for p, s in vids[:3])))
    if pics:
        parts.append("%d picture%s (%s)" % (len(pics), "" if len(pics) == 1 else "s", ", ".join("%s %s" % (s, p) for p, s in pics[:4])))
    en = "I can see " + " and ".join(parts) + "."
    return en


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


# ---- Google AI Mode bridge (called from GoogleAi.kt) and the echo filter (called from JerryService.kt)
def aimode_extract(nodes_json, question="", screen_h=0):
    return aimode.extract(nodes_json, question, screen_h)


def aimode_merge(acc_json, lines_json):
    return aimode.merge_json(acc_json, lines_json)


def aimode_page(page_json, question=""):
    return aimode.page_lines(page_json, question)


def aimode_prompt(question, turns_json="[]"):
    return aimode.build_prompt(question, turns_json)


def qa_list(limit=40):
    return qa.list_json(int(limit))


def aimode_finish(question, lines_json):
    return aimode.finish(question, lines_json)


def echo_said(text):
    echo.said(text)
    return "ok"


def echo_strip(heard):
    return echo.strip_echo(heard)


# ---- GitHub / Claude bridges (called from GitHubSync.kt and ClaudeApp.kt)
def gh_push(zip_path, repo, branch, token):
    return ghpush.push(zip_path, repo, branch, token)


def gh_run(repo, token, sha):
    return ghpush.run_for(repo, token, sha)


def gh_failure(repo, token, run_id, number=""):
    return ghpush.failure(repo, token, str(run_id), str(number))


def gh_update_json(repo, branch, token):
    return ghpush.update_json(repo, branch, token)


def claude_limit_seconds(nodes_json, secs_of_day=0):
    return int(claude.limit_seconds(nodes_json, int(secs_of_day)))


def claude_send_bounds(nodes_json):
    return claude.send_bounds(nodes_json)


# ---- library and Gmail address bridges (called from Library.kt / Actions.kt)
def lib_download(key):
    return library.download(key)


def psc_scan(nodes_json):
    return psc.scan(nodes_json)


def psc_finish(results_json, lang="en"):
    return psc.finish(results_json, lang)


def psc_need_code(on):
    return psc.need_code(bool(on))


def tg_find_number(nodes_json):
    return tgbot.find_number(nodes_json)


def tg_reply(nodes_json, marker):
    return json.dumps({"text": tgbot.reply_after(nodes_json, marker), "state": tgbot.reply_state(tgbot.reply_after(nodes_json, marker))})


def tg_finish_lookup(number, reply):
    return tgbot.finish_lookup(number, reply)


def tg_options(nodes_json):
    return json.dumps(tgbot.parse_options(nodes_json))


def tg_ask(opts_json):
    return tgbot.need_choice(opts_json)


def tg_default(opts_json):
    return tgbot.default_index(opts_json)


def tg_known_say(number):
    return tgbot.known_say(number)


def tg_clear_choice():
    tgbot.clear_choice()
    return "ok"


def psc_find(no):
    return json.dumps(psc.find_result(no) or {})


def lib_status():
    return library.status_json()


def lib_add_file(name, path):
    try:
        with open(path, "rb") as f:
            title, n = library.import_file(name, f.read())
        return "Added %s to my library, %d parts." % (title, n)
    except ValueError as e:
        return str(e)
    except Exception as e:
        return "I couldn't add that file: %s" % str(e)[:80]


def gmail_scan(user, app_password, limit=0):
    return gmailscan.scan(user, app_password, int(limit))


def gmail_state():
    return gmailscan.state_json()


# ---- screen hash / state diff / popup blockers / skill cards (called from PlanRunner.kt and the settings screen)
def screen_hash(snap_json, pkg=""):
    return screenhash.hash64(snap_json, pkg)


def screen_diff(a_json, b_json):
    return screenhash.diff(a_json, b_json)


def screen_blocker(snap_json, pkg, expected_pkg="", labels_json="[]"):
    try:
        labels = json.loads(labels_json)
    except Exception:
        labels = []
    return screenhash.blocker(snap_json, pkg, expected_pkg, labels)


def typing_active():
    """True when typing mode is on and something has already been typed in it (Jerry may ask about Enter after a quiet moment)."""
    return bool(_S.get("typing") and _S.get("typed"))


def typing_idle():
    """Two seconds of quiet in typing mode: leave typing mode and ask whether to hit Enter."""
    if not typing_active():
        return json.dumps({"type": "none", "say": "", "lang": "en"})
    lang = _S.get("lang") or "en"
    _S["typing"] = False; _S["typed"] = False
    _S["wait"] = "enter_ok"
    return _out("say", _txt(lang, "Can I hit enter?", "എന്റർ അമർത്തട്ടെ?"), lang)


def captcha_from(lines_json):
    return flowchart.captcha_from(lines_json)


def analyze_report(lines_json, keyword=""):
    return flowchart.report(lines_json, keyword)


def chart_lists():
    return flowchart.lists()


def chart_save(name, blocks_json):
    return flowchart.save(name, blocks_json)


def chart_delete(name):
    return "Deleted." if flowchart.delete(name) else "There is no such flowchart."


def skill_export(name):
    return skillcard.export_json(name)


def skill_import(text):
    return skillcard.import_json(text)
