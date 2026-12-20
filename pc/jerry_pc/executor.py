"""Does what Jerry's brain asks, on Windows.  Brain actions that only make sense on the phone (accessibility taps, TV remote, alarms) are answered politely."""
import json
import os
import re
import subprocess
import sys
import time
import threading
import urllib.parse
import webbrowser

import modes
import tgbot

from . import bulk_core, config, igweb, pc_ui, teach_pc

WIN = sys.platform.startswith("win")
PHONE_ONLY = {"tv", "tv_cast", "airhand", "photo_open", "photo_share", "gallery", "call", "wa_call", "tg_call", "relay_call", "alarm", "alarm_list", "alarm_clear",
              "timer", "reminder", "reminder_list", "reminder_cancel", "toggle", "location", "share_loc", "tap_at", "tap_rect", "click_any",
              "mark", "edge_swipe", "psc_run", "psc_code", "psc_forget", "gmail_job", "lock_on", "lock_off", "install",
              "access_on", "call_notes", "claude_limit", "claude_type", "click_color", "colors", "comments", "dm", "dump_screen", "email", "find_read", "forget",
              "gh_sync", "health", "hear_device", "import", "item", "job_log", "jy_ask", "jy_birth", "jy_match", "jy_panchang", "jy_read", "learn", "lib_job",
              "lib_pick", "micam", "open_self", "pc_sync", "phone_info", "phrase", "play_video", "post", "press_search", "priv", "relay_play", "resume",
              "resume_pick", "run", "send_typed", "shop_app", "teach_draw", "timeline_open", "update_check", "update_install", "vision_off", "vision_on",
              "voice_", "wake_term", "yt_pick", "plan", "flow", "export"}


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
                     ("File Explorer", "explorer.exe"), ("Brave", "brave.exe"), ("Chrome", "chrome.exe"), ("Edge", "msedge.exe"), ("Task Manager", "taskmgr.exe")):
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
        self.cancel = threading.Event()           # set by "stop instagram" / "stop"; the running job checks it
        self.job = None                           # the long job (Instagram, flowchart) running on its own thread
        self.ask = lambda prompt, secret: ""      # main.py sets this to a small dialog (captcha / OTP)
        self.open_flows = lambda: None            # main.py sets this to open the Flowcharts window
        self.ig_store = bulk_core.Store(config.home())

    # ------------------------------------------------------------------
    def perform(self, resp):
        """resp is Brain's JSON string. Speaks, then acts. Runs on a worker thread."""
        d = json.loads(resp) if isinstance(resp, str) else resp
        say = (d.get("say") or "").strip()
        if say: self.say(say)
        a = d.get("action")
        if d.get("type") == "screen" and not a:
            t = [x for x in pc_ui.texts_in_front() if x.strip()]
            self.say(("On the screen: " + ". ".join(t[:25])) if t else "I couldn't read anything on the screen."); return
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
            if k == "open_url": self._browse(a["url"]); return True, ""
            if k == "web_search":
                base = "https://www.youtube.com/results?search_query=" if a.get("site") == "youtube" else "https://www.google.com/search?q="
                self._browse(base + urllib.parse.quote(a["query"])); return True, ""
            if k == "navigate":
                m = {"w": "walking", "b": "bicycling", "l": "driving"}.get(a.get("mode", "d"), "driving")
                self._browse("https://www.google.com/maps/dir/?api=1&destination=%s&travelmode=%s" % (urllib.parse.quote(a["dest"]), m)); return True, ""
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
            # ---------- Instagram (instagram.com in Jerry's Chrome) and flowcharts
            if k == "insta": return self._job("Instagram", lambda: self._ig_run(a.get("steps") or []), a.get("done_say") or "Done.")
            if k == "ig_stop": return self.stop_job()
            if k == "ig_log": return True, self.ig_store.log_text()
            if k == "ig_clear": self.ig_store.clear(); return True, "Cleared the Instagram log and the list of who was already handled."
            if k == "ig_nonfollow":
                names, why = bulk_core.non_followers(config.home())
                if names is None: return True, why
                if not names: return True, "Everyone you follow follows you back."
                step = {"k": "ig_bulk", "mode": "unfollow", "only": names, "cap": a.get("cap") or 0, "dry": a.get("dry")}
                return self._job("Instagram", lambda: "%d people don't follow you back. %s" % (len(names), self._ig_run([step])), "Done.")
            if k == "teach":
                flow = a.get("flow") or {}
                return self._job("flowchart", lambda: self._flow_run(flow), "Done.")
            if k == "flow_step":
                nxt = a.get("next_say") or ""
                return self._job("step", lambda: self._flow_run({"steps": a.get("steps") or []}), nxt, fail_tail=" Say undo to remove that step.")
            if k == "flow_editor": self.open_flows(); return True, ""
            if k == "flow_record": return True, "Recording by watching works on the phone. On the PC say create a flowchart and I'll ask for each step."
            # ---------- typing and clicking in the window in front
            if k == "type":
                pc_ui.type_text(a.get("text", ""))
                if a.get("send"): pc_ui.key("enter")
                return True, ""
            if k == "ime_enter": pc_ui.key("enter"); return True, ""
            if k == "clear_text": pc_ui.key("ctrl", "a"); pc_ui.key("delete"); return True, ""
            if k == "double_tap": pc_ui.double_click(); return True, ""
            if k == "scroll": pc_ui.scroll(a.get("dir", "down")); return True, ""
            if k == "autoscroll":
                d = a.get("dir", "down"); delay = {"slow": 2.0, "fast": 0.4}.get(a.get("speed", "normal"), 1.0)
                return self._job("scrolling", lambda: self._autoscroll(d, delay), "")
            if k == "autoscroll_stop": return self.stop_job()
            if k in ("click_text", "ui_click"):
                t = a.get("text") or a.get("label") or ""
                return (True, "") if self._click_any_text(t) else (False, "I couldn't find %s on the screen." % t)
            if k == "scroll_click":
                t, d = a.get("text", ""), a.get("dir", "down")
                for _ in range(8):
                    if self._click_any_text(t, 0.0): return True, ""
                    pc_ui.scroll(d); time.sleep(0.7)
                return False, "I couldn't find %s." % t
            if k == "close_app" and re.search(r"(?i)^(this |the |current )?(tab|window|page)$", (a.get("label") or "").strip()):
                pc_ui.key("ctrl", "w") if re.search(r"(?i)tab|page", a.get("label", "")) else pc_ui.key("alt", "f4")
                return True, ""
            if k == "close_app": return (True, "") if pc_ui.close_window(a.get("label", "")) else (False, "I couldn't close it.")
            if k == "zoom_text":
                be = teach_pc.PcBackend(self._page, lambda l: False, self.cancel); be.mode = "web"
                return (True, "") if self.web.run(lambda: be.zoom(a.get("text", "")), 30) else (False, "Zooming to text works in the browser window only.")
            # ---------- small things that open a page
            if k == "news":
                u = a.get("open") or "https://news.google.com/search?q=" + urllib.parse.quote({"cyber": "cyber security", "forensics": "digital forensics", "tech": "technology"}.get(a.get("feed", "tech"), a.get("feed", "tech")))
                self._browse(u); return True, ""
            if k == "speedtest": self._browse("https://fast.com"); return True, "Opening the speed test."
            if k == "shop":
                urls = a.get("urls") or {}
                for u in list(urls.values())[:4]: self._browse(u)
                if not urls: self._browse("https://www.google.com/search?tbm=shop&q=" + urllib.parse.quote(a.get("query", "")))
                return True, ""
            if k == "set_flag": self.cfg[a.get("key", "")] = bool(a.get("value")); config.save(self.cfg); return True, ""
            if k == "guide_open":
                g = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "GUIDE.md")
                if os.path.exists(g) and WIN: os.startfile(os.path.abspath(g)); return True, ""
                return True, "The guide is in the Jerry folder, GUIDE.md."
            if k in ("cards_backup", "skill_export"):
                d = os.path.join(os.path.expanduser("~"), "Documents", "Jerry cards"); os.makedirs(d, exist_ok=True)
                name = (a.get("name") or "cards") + ".json"
                with open(os.path.join(d, name), "w", encoding="utf-8") as f: f.write(a.get("json") or modes_export())
                return True, "Saved in Documents, Jerry cards."
            return False, "I can't do that on the PC yet."
        except Exception as e:
            return False, "That failed: %s" % str(e)[:100]

    # ------------------------------------------------------------------ long jobs
    def _browse(self, url):
        exe = config.browser_exe(self.cfg)
        if exe:
            try: subprocess.Popen([exe, url]); return True
            except Exception: pass
        return webbrowser.open(url)

    def _page(self):
        return self.web.page()

    def _job(self, what, fn, done_say, fail_tail=""):
        """Run fn on its own thread so the mic and the window stay free, and so "stop" can reach it. Returns at once."""
        if self.job and self.job.is_alive():
            return False, "I'm still busy with the %s. Say stop first." % self.job_name
        self.cancel.clear(); self.job_name = what
        def go():
            try:
                msg = self.web.run(fn, 24 * 3600)
            except Exception as e:
                msg = "The %s stopped: %s" % (what, str(e)[:100])
            msg = msg or ""
            if msg == "Done.": msg = done_say or "Done."
            self.say((msg + fail_tail) if (fail_tail and not self._succeeded(msg)) else msg)
        self.job = threading.Thread(target=go, daemon=True); self.job.start()
        return True, ""

    @staticmethod
    def _succeeded(msg):
        return not re.search(r"(?i)couldn't|can't|failed|stopped:|stuck|no captcha|too long|^stopped", msg or "")

    def stop_job(self):
        if self.job and self.job.is_alive():
            self.cancel.set(); return True, "Stopping."
        return True, "Nothing is running."

    def _ig_run(self, steps):
        return igweb.IgWeb(self._page, self.cancel, self.cfg).run(steps)

    def _flow_run(self, flow):
        be = teach_pc.PcBackend(self._page, self._open_app_label, self.cancel)
        ok, msg = teach_pc.Runner(be, self.ask, self.cancel).run(flow)
        return msg

    def _open_app_label(self, label):
        return self._open_app({"package": "", "label": label})[0]

    def _autoscroll(self, d, delay):
        while not self.cancel.is_set():
            pc_ui.scroll(d)
            if not self._wait(delay): break
        return ""

    def _wait(self, sec):
        end = time.time() + sec
        while time.time() < end:
            if self.cancel.is_set(): return False
            time.sleep(0.1)
        return True

    def _click_any_text(self, text, wait=3.0):
        if not text: return False
        if pc_ui.click_text(text, wait): return True
        try:
            be = teach_pc.PcBackend(self._page, lambda l: False, self.cancel); be.mode = "web"
            return bool(self.web.run(lambda: be.click_text(text, 0.0), 30))
        except Exception:
            return False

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


def modes_export():
    try:
        import sync
        return json.dumps(sync.bundle(), ensure_ascii=False, indent=1)
    except Exception:
        return "{}"


def tgbot_clip():
    try:
        import tkinter
        r = tkinter.Tk(); r.withdraw(); t = r.clipboard_get(); r.destroy()
        return tgbot.digits(t) if len(tgbot.digits(t)) >= 7 else ""
    except Exception:
        return ""
