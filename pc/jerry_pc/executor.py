"""Does what Jerry's brain asks, on Windows.  Brain actions that only make sense on the phone (accessibility taps, TV remote, alarms) are answered politely."""
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import webbrowser

import modes
import tgbot

WIN = sys.platform.startswith("win")
PHONE_ONLY = {"tv", "tv_cast", "airhand", "photo_open", "photo_share", "gallery", "call", "wa_call", "tg_call", "relay_call", "alarm", "alarm_list", "alarm_clear",
              "timer", "reminder", "reminder_list", "reminder_cancel", "toggle", "location", "share_loc", "scroll", "tap_at", "tap_rect", "click_any", "ui_click",
              "mark", "autoscroll", "edge_swipe", "psc_run", "psc_code", "psc_forget", "gmail_job", "lock_on", "lock_off", "install"}


def window_with(label):
    """Is there a visible window whose title contains label?  (Windows only.)"""
    if not WIN or not label: return False
    import ctypes
    from ctypes import wintypes
    found = []
    u = ctypes.windll.user32
    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(h, _):
        if u.IsWindowVisible(h):
            n = u.GetWindowTextLengthW(h)
            if n:
                b = ctypes.create_unicode_buffer(n + 1); u.GetWindowTextW(h, b, n + 1)
                if label.lower() in b.value.lower(): found.append(b.value)
        return True
    u.EnumWindows(cb, 0)
    return bool(found)


def start_menu_apps():
    """[{label, pkg}] for the brain's app list: the Start Menu shortcuts."""
    out, seen = [], set()
    roots = [os.path.join(os.environ.get("ProgramData", ""), "Microsoft", "Windows", "Start Menu", "Programs"),
             os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs")]
    for r in roots:
        for dp, _, fs in os.walk(r) if r and os.path.isdir(r) else []:
            for f in fs:
                if f.lower().endswith(".lnk"):
                    lab = f[:-4]
                    if lab.lower() not in seen and not re.search(r"uninstall|readme|help", lab, re.I):
                        seen.add(lab.lower()); out.append({"label": lab, "pkg": os.path.join(dp, f)})
    for lab, exe in (("Notepad", "notepad.exe"), ("Calculator", "calc.exe"), ("Paint", "mspaint.exe"), ("Command Prompt", "cmd.exe"),
                     ("File Explorer", "explorer.exe"), ("Chrome", "chrome.exe"), ("Edge", "msedge.exe"), ("Task Manager", "taskmgr.exe")):
        if lab.lower() not in seen: out.append({"label": lab, "pkg": exe})
    return out


def _m_startfile(target): os.startfile(target); return True
def _m_shell(target): return subprocess.run('start "" "%s"' % target, shell=True).returncode == 0
def _m_powershell(target): return subprocess.run(["powershell", "-NoProfile", "-Command", "Start-Process -FilePath '%s'" % target.replace("'", "''")]).returncode == 0
OPEN_METHODS = {"startfile": _m_startfile, "cmd start": _m_shell, "powershell": _m_powershell}


class Executor:
    def __init__(self, cfg, bandit, tg, web, say, show):
        self.cfg, self.bandit, self.tg, self.web = cfg, bandit, tg, web
        self.say, self.show = say, show           # say(text) speaks and prints; show(text) only prints

    # ------------------------------------------------------------------
    def perform(self, resp):
        """resp is Brain's JSON string. Speaks, then acts. Runs on a worker thread."""
        d = json.loads(resp) if isinstance(resp, str) else resp
        say = (d.get("say") or "").strip()
        if say: self.say(say)
        a = d.get("action")
        if not a:
            return
        k = a.get("kind", "")
        ok, msg = self._do(k, a)
        if ok and a.get("ok_say"): self.say(a["ok_say"])
        elif not ok:
            m = msg or a.get("fail_say") or "I couldn't do that."
            self.say(m)
            if k not in PHONE_ONLY:
                modes.save("[pc failed] " + k + " " + json.dumps({x: a[x] for x in a if x in ("label", "query", "name", "dest", "question", "number")}, ensure_ascii=False), "en", "failed")
        elif msg: self.say(msg)

    def _do(self, k, a):
        try:
            if k in PHONE_ONLY:
                return False, "That one needs the phone. I'll leave it to Jerry on your phone."
            if k == "open_app": return self._open_app(a)
            if k == "open_url": webbrowser.open(a["url"]); return True, ""
            if k == "web_search":
                base = "https://www.youtube.com/results?search_query=" if a.get("site") == "youtube" else "https://www.google.com/search?q="
                webbrowser.open(base + urllib.parse.quote(a["query"])); return True, ""
            if k == "navigate":
                m = {"w": "walking", "b": "bicycling", "l": "driving"}.get(a.get("mode", "d"), "driving")
                webbrowser.open("https://www.google.com/maps/dir/?api=1&destination=%s&travelmode=%s" % (urllib.parse.quote(a["dest"]), m)); return True, ""
            if k in ("nav_stop", "nav_voice"): return True, ""
            if k == "ai_mode":
                ans = self.web.ask_ai(a["question"])
                self.say(ans); return True, ""
            if k == "chat_show":
                self.show(a.get("show", "")); 
                if a.get("speak"): self.say(a["speak"])
                return True, ""
            if k == "job_hunt":
                n = int(self.cfg.get("jobs_per_site", 8))
                self.say(self.web.job_hunt(a.get("site", "both"), a.get("apply", True), self.cfg.get("resume_path", ""), n, self.say)); return True, ""
            if k == "tg_lookup":
                num = a.get("number") or tgbot_clip()
                if not num: return False, "Tell me the number, for example: whose number is 9 8 7 6 5 4 3 2 1 0."
                self.say(self.tg.lookup(num)); return True, ""
            if k == "tg_movie":
                kind, text = self.tg.movie(a["name"]); self.say(text); return True, ""
            if k == "tg_choice":
                self.say(self.tg.pick(a.get("idx", 0))); return True, ""
            if k == "volume": return self._volume(a.get("dir", "up"))
            if k in ("back", "home", "global", "say_only", "none", "chat_close", "chat_history", "highlight", "unhighlight"): return True, ""
            if k in ("save_note",): self.show(a.get("text", "")); return True, ""
            return False, "I can't do that on the PC yet."
        except Exception as e:
            return False, "That failed: %s" % str(e)[:100]

    # ------------------------------------------------------------------
    def _open_app(self, a):
        target, label = a.get("package", ""), a.get("label", "")
        methods = list(OPEN_METHODS)
        task = "open_app:" + (label or target).lower()
        first = self.bandit.choose(task, methods)
        order = [first] + [m for m in methods if m != first]
        for m in order:
            self.bandit.last = (task, m)
            try:
                good = OPEN_METHODS[m](target)
            except Exception:
                good = False
            if good:
                time.sleep(2.5)
                good = (window_with(label) if (WIN and label) else True)
            self.bandit.reward(1 if good else -1, task, m)
            if good: return True, ""
        return False, "I couldn't open %s." % (label or "it")

    def _volume(self, d):
        if not WIN: return False, "Volume keys work on Windows only."
        import ctypes
        vk = {"up": 0xAF, "down": 0xAE, "mute": 0xAD}.get(d, 0xAF)
        for _ in range(5 if d in ("up", "down") else 1):
            ctypes.windll.user32.keybd_event(vk, 0, 0, 0); ctypes.windll.user32.keybd_event(vk, 0, 2, 0)
        return True, ""


def tgbot_clip():
    try:
        import tkinter
        r = tkinter.Tk(); r.withdraw(); t = r.clipboard_get(); r.destroy()
        return tgbot.digits(t) if len(tgbot.digits(t)) >= 7 else ""
    except Exception:
        return ""
