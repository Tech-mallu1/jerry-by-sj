"""Runs a flowchart (the step lists the phone's flowchart maker makes) on the PC.

Steps that open a web address work in Jerry's own Chrome window (so clicking text, typing, scrolling and "for each" work on the page);
steps on apps (open Notepad, type, press keys) work on the window in front through UI Automation. Captcha and OTP steps ask you to type the
letters in a small box, because the phone's Photos + Lens route does not exist on a PC."""
import re
import time
import urllib.parse


class PcBackend:
    """Web steps through Playwright (get_page()) and app steps through pc_ui. The runner only uses these methods."""
    def __init__(self, get_page, open_app, cancel):
        self.get_page, self._open_app, self.cancel = get_page, open_app, cancel
        self.mode = "desktop"

    def sleep(self, sec):
        end = time.time() + sec
        while time.time() < end:
            if self.cancel.is_set(): return False
            time.sleep(min(0.2, max(0.0, end - time.time())))
        return not self.cancel.is_set()

    def _web(self): return self.get_page()

    def open_app(self, label):
        if re.search(r"(?i)\b(chrome|browser|edge|firefox)\b", label or ""):
            self.mode = "web"; self._web(); return True
        self.mode = "desktop"
        return bool(self._open_app(label))

    def open_url(self, url):
        self.mode = "web"
        self._web().goto(url, wait_until="domcontentloaded"); return True

    def close(self, label):
        if self.mode == "web" and (not label or re.search(r"(?i)chrome|browser", label)):
            try: self._web().close()
            except Exception: pass
            return True
        from . import pc_ui
        return pc_ui.close_window(label)

    def click_text(self, text, wait=0.0):
        if self.mode == "web":
            end = time.time() + wait
            rx = re.compile(re.escape(text), re.I)
            p = self._web()
            while True:
                for loc in (p.get_by_role("button", name=rx), p.get_by_role("link", name=rx), p.get_by_text(rx), p.get_by_label(rx), p.get_by_placeholder(rx)):
                    try:
                        for i in range(min(loc.count(), 5)):
                            el = loc.nth(i)
                            if el.is_visible(): el.click(timeout=2500); return True
                    except Exception:
                        continue
                if time.time() >= end or self.cancel.is_set(): return False
                time.sleep(0.5)
        from . import pc_ui
        return pc_ui.click_text(text, wait)

    def type_text(self, text):
        if self.mode == "web": self._web().keyboard.insert_text(text)
        else:
            from . import pc_ui; pc_ui.type_text(text)

    def enter(self):
        if self.mode == "web": self._web().keyboard.press("Enter")
        else:
            from . import pc_ui; pc_ui.key("enter")

    def scroll(self, d):
        if self.mode == "web":
            x, y = {"down": (0, 600), "up": (0, -600), "right": (600, 0), "left": (-600, 0)}.get(d, (0, 600))
            self._web().mouse.wheel(x, y)
        else:
            from . import pc_ui; pc_ui.scroll(d)

    def back(self):
        if self.mode == "web": self._web().go_back()
        else:
            from . import pc_ui; pc_ui.key("alt", "left")

    def home(self):
        if self.mode == "web": self._web().goto("about:blank")
        else:
            from . import pc_ui; pc_ui.key("win", "d")

    def zoom(self, text):
        if self.mode != "web": return False
        p = self._web()
        try:
            el = p.get_by_text(re.compile(re.escape(text), re.I)).first
            el.scroll_into_view_if_needed(timeout=3000); el.dblclick(timeout=3000); return True
        except Exception:
            return False

    def lines(self):
        if self.mode == "web":
            try: return [x.strip() for x in self._web().inner_text("body").splitlines() if x.strip()]
            except Exception: return []
        from . import pc_ui
        return pc_ui.texts_in_front()

    def has_text(self, text, wait=0.0):
        rx = re.compile(r"(?i)(?<![A-Za-z0-9])%s(?![A-Za-z0-9])" % re.escape(text))
        end = time.time() + wait
        while True:
            if any(rx.search(l) for l in self.lines()): return True
            if time.time() >= end or self.cancel.is_set(): return False
            time.sleep(0.5)

    def click_nth(self, text, n):
        """Click the n-th (0-based, top to bottom) visible thing whose text is [text]. False when there are fewer."""
        if self.mode == "web":
            p = self._web()
            try:
                loc = p.get_by_text(re.compile(r"^\s*%s\s*$" % re.escape(text), re.I))
                els = [loc.nth(i) for i in range(loc.count())]
                els = [e for e in els if e.is_visible()]
                els.sort(key=lambda e: (e.bounding_box() or {"y": 0})["y"])
                if n < len(els):
                    els[n].click(timeout=3000); return True
            except Exception:
                pass
            return False
        from . import pc_ui
        try:
            win = pc_ui._desk().window(active_only=True)
            hits = [c for c in win.descendants() if (c.window_text() or "").strip().lower() == text.strip().lower()]
            hits.sort(key=lambda c: (c.rectangle().top, c.rectangle().left))
            if n < len(hits): hits[n].click_input(); return True
        except Exception:
            pass
        return False


class Runner:
    def __init__(self, be, ask=None, cancel=None):
        self.be, self.ask, self.cancel = be, ask or (lambda prompt, secret: ""), cancel
        self.captcha = ""

    def _sub(self, s, vars_):
        return s.replace("{captcha}", self.captcha).replace("{keyword}", vars_.get("keyword", ""))

    def run(self, flow):
        """flow: {"steps": [...], "vars": {...}}. Returns (ok, message)."""
        steps = flow.get("steps") or []
        vars_ = flow.get("vars") or {}
        be = self.be
        i, loop_at, loop_n, skipped, carried, summary = 0, -1, 0, 0, 0, ""
        collected = []

        def end_of_loop(frm):
            for k in range(frm, len(steps)):
                if steps[k].get("k") == "endloop": return k
            return -1

        guard = 0
        while i < len(steps):
            guard += 1
            if guard > 5000: return False, "That flowchart ran too long, so I stopped it."
            if self.cancel is not None and self.cancel.is_set(): return False, "Stopped."
            st = steps[i]; k = st.get("k")
            ok = True
            if k == "open":
                label = st.get("l") or st.get("label") or ""
                ok = be.open_app(label) if label else True
                if ok: be.sleep(2.0)
                elif label: return False, "I couldn't open %s." % label
            elif k == "close": be.close(st.get("l") or "")
            elif k == "wait": be.sleep(int(st.get("ms", 1000)) / 1000.0)
            elif k == "type":
                t = self._sub(str(st.get("text", "")), vars_) or self.captcha
                if t: be.type_text(t)
            elif k == "search": be.enter(); be.sleep(1.0)
            elif k == "scroll": be.scroll(st.get("dir", "down")); be.sleep(0.6)
            elif k == "back": be.back(); be.sleep(0.8)
            elif k == "home": be.home(); be.sleep(0.8)
            elif k == "url":
                u = self._sub(str(st.get("url", "")), vars_)
                if "{keyword}" in str(st.get("url", "")): u = str(st.get("url")).replace("{keyword}", urllib.parse.quote(vars_.get("keyword", "")))
                be.open_url(u); be.sleep(2.0)
            elif k in ("click", "click_text", "pick"):
                txt = self._sub(str(st.get("text") or st.get("l") or ""), vars_)
                if k == "pick" and not txt: txt = vars_.get("keyword", "")
                if not be.click_text(txt, 6.0):
                    return False, "I couldn't find %s on the screen." % (txt or "that")
                be.sleep(0.9)
            elif k == "zoom":
                if not be.zoom(self._sub(str(st.get("text", "")), vars_)): return False, "I couldn't zoom to %s. That step works in the web page only." % st.get("text", "")
            elif k == "read":
                for _ in range(int(st.get("scrolls", 0)) + 1):
                    collected += [l for l in be.lines() if l not in collected]
                    be.scroll("down"); be.sleep(0.7)
            elif k == "report":
                if collected: summary = "I read this: " + ". ".join(collected[:14])[:700]
            elif k in ("captcha", "captcha_photo"):
                self.captcha = self.ask("Type the captcha letters you can see on the page, then press OK.", False).strip()
                if not self.captcha: return False, "No captcha typed, so I stopped."
            elif k == "paste_captcha":
                if not self.captcha: return False, "There is no captcha to type yet."
                be.type_text(self.captcha)
            elif k == "otp_screen":
                self.captcha = self.ask("Type the OTP you received, then press OK.", False).strip()
                if not self.captcha: return False, "No OTP typed, so I stopped."
            elif k == "gallery":
                return False, "The gallery step is for the phone."
            elif k == "loop":
                if loop_at != i: loop_at, loop_n, skipped, carried = i, 0, 0, 0
                txt = str(st.get("text", "")); mx = int(st.get("max", 40) or 40)
                got = False
                for attempt in range(3):
                    if loop_n < mx and be.click_nth(txt, loop_n): got = True; break
                    be.scroll("down"); be.sleep(0.8)
                if not got:
                    summary = "Went through %d.%s%s" % (loop_n, (" %d skipped," % skipped) if skipped else "", (" %d carried on." % carried) if carried else "")
                    summary = summary.rstrip(",")
                    e = end_of_loop(i)
                    if e < 0: return True, summary
                    loop_at = -1; i = e + 1; continue
                loop_n += 1
                be.sleep(1.0)
            elif k == "endloop":
                if loop_at >= 0: i = loop_at; continue
            elif k == "if_text":
                txt = str(st.get("text", ""))
                if be.has_text(txt, float(st.get("wait", 6) or 6)):
                    do = st.get("do", "back_next")
                    if do == "stop": return True, summary or "Done."
                    skipped += 1
                    if do == "back_next": be.back(); be.sleep(1.0)
                    e = end_of_loop(i)
                    if e >= 0 and loop_at >= 0: i = loop_at; continue
                    if e >= 0: i = e + 1; continue
                else:
                    carried += 1
            elif k in ("mark", "tap_at"):
                pass
            else:
                return False, "I can't do the %s step on the PC." % k
            i += 1
        return True, summary or "Done."
