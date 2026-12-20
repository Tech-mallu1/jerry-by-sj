"""Instagram on the PC: the same voice commands as the phone, done on instagram.com in Jerry's own Chrome window (the Playwright profile
that keeps your login). The steps come from instagram.py (shared with the phone); this file turns each one into page actions, and
bulk_core.py does follow all / like all / unfollow with the same safety rules as the phone.

Button names on the website differ a little from the app, and Instagram changes its page often, so a step that cannot find its button
says which one it looked for."""
import os
import re
import time
import urllib.parse

from . import bulk_core, config

HOME = "https://www.instagram.com/"
ALIAS = {   # phone button name -> names on the website
    "search and explore": ["Search", "Explore"], "messages": ["Messages"], "direct messages": ["Messages"], "message": ["Message", "Messages"],
    "create": ["New post", "Create"], "new post": ["New post", "Create"], "more": ["More options", "More"], "options": ["More options", "Settings"],
    "more options": ["More options"], "notifications": ["Notifications"], "activity": ["Notifications"], "comment": ["Comment", "Comments"],
    "comments": ["Comment"], "share": ["Share"], "send": ["Send"], "save": ["Save"], "add to saved": ["Save"], "like": ["Like"], "unlike": ["Unlike"],
    "link": ["Copy link"], "copy link": ["Copy link"], "audio is muted": ["Audio is muted", "Audio"], "audio is playing": ["Audio is playing", "Audio"],
    "mute": ["Mute", "Audio"], "unmute": ["Unmute", "Audio"], "sound": ["Audio"], "audio": ["Audio"], "instagram": ["Home"], "profile": ["Profile"],
    "voice message": ["Voice Clip", "Voice message"], "microphone": ["Voice Clip"], "not interested": ["Not interested"], "followers": ["followers"],
    "following": ["following", "Following"], "unseen": ["Story"], "your story": ["Your story"],
}


class PwPage:
    """bulk_core's page adapter on top of a Playwright page. All calls must come from the thread that owns the browser."""
    def __init__(self, page, cancel):
        self.p, self._cancel = page, cancel

    def cancelled(self): return self._cancel.is_set()

    def sleep(self, sec):
        end = time.time() + sec
        while time.time() < end:
            if self._cancel.is_set(): return False
            time.sleep(min(0.2, max(0.0, end - time.time())))
        return not self._cancel.is_set()

    def text(self):
        try: return self.p.inner_text("body").lower()
        except Exception: return ""

    def url(self):
        try: return self.p.url
        except Exception: return ""

    def back(self):
        try: self.p.go_back()
        except Exception: pass

    JS_BUTTONS = """(args) => {
      const labels = args.labels, aria = args.aria;
      document.querySelectorAll('[data-jerry-i]').forEach(e => e.removeAttribute('data-jerry-i'));
      const out = []; let n = 0;
      const cands = aria ? document.querySelectorAll('svg[aria-label]') : document.querySelectorAll('button, [role=button]');
      for (const el of cands) {
        let label, target = el;
        if (aria) { label = (el.getAttribute('aria-label') || '').trim().toLowerCase(); target = el.closest('button,[role=button],a') || el.parentElement; }
        else { label = (el.innerText || '').trim().toLowerCase(); }
        if (!labels.includes(label) || !target) continue;
        const r = target.getBoundingClientRect();
        if (r.width <= 0 || r.height <= 0 || r.bottom < 0 || r.top > innerHeight || r.left < 0 || r.right > innerWidth) continue;
        target.setAttribute('data-jerry-i', String(n));
        let name = '', p = target;
        for (let i = 0; i < 9 && p && !name; i++) {
          p = p.parentElement; if (!p) break;
          const a = p.querySelector('a[href^="/"]');
          if (a) { const parts = (a.getAttribute('href') || '').split('/').filter(Boolean);
                   if (parts.length && !['explore','reels','direct','accounts','p','reel','stories'].includes(parts[0])) name = parts[0]; }
        }
        out.push({i: n, label: label, name: name, x: r.left, y: r.top, row: ((p && p.innerText) || '').slice(0, 300)});
        n++;
      }
      out.sort((a, b) => (Math.floor(a.y / 40) - Math.floor(b.y / 40)) || (a.x - b.x));
      return out;
    }"""

    def buttons(self, labels, aria):
        try: rows = self.p.evaluate(self.JS_BUTTONS, {"labels": list(labels), "aria": bool(aria)})
        except Exception: return []
        return [bulk_core.Btn(r["i"], r["label"], r["name"], r["x"], r["y"], r["row"]) for r in rows]

    def click(self, b):
        try:
            self.p.locator('[data-jerry-i="%d"]' % b.ref).first.click(timeout=3000)
            return True
        except Exception:
            return False

    def confirm(self, labels):
        for l in labels:
            try:
                loc = self.p.get_by_role("button", name=re.compile(r"^\s*%s\s*$" % re.escape(l), re.I))
                if loc.count() and loc.first.is_visible():
                    loc.first.click(timeout=2500); return True
            except Exception:
                pass
        return False

    JS_SCROLL = """() => { const d = document.querySelector('div[role=dialog]'); let el = null;
      if (d) { for (const e of d.querySelectorAll('*')) { const s = getComputedStyle(e);
        if ((s.overflowY == 'auto' || s.overflowY == 'scroll') && e.scrollHeight > e.clientHeight + 20) { el = e; break; } } }
      const t = el || document.scrollingElement;
      t.scrollBy({top: (el ? el.clientHeight : innerHeight) * 0.35, behavior: 'smooth'}); return t.scrollTop; }"""

    def scroll(self):
        try: self.p.evaluate(self.JS_SCROLL)
        except Exception: pass

    def signature(self):
        try:
            return self.p.evaluate("""() => { const d = document.querySelector('div[role=dialog]') || document.body;
              return (d.innerText || '').slice(0, 2500) + '|' + Math.round(document.scrollingElement.scrollTop); }""")
        except Exception:
            return ""

    def settle(self):
        last = None
        for _ in range(6):
            if not self.sleep(0.35): return
            sig = self.signature()
            if sig == last: return
            last = sig

    def has_liked(self):
        try: return bool(self.p.evaluate("""() => [...document.querySelectorAll('svg[aria-label="Unlike"]')].some(e => { const r = e.getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight; })"""))
        except Exception: return False

    def row_names(self):
        try:
            return self.p.evaluate("""() => { const d = document.querySelector('div[role=dialog]') || document.body; const out = [];
              d.querySelectorAll('a[href^="/"]').forEach(a => { const p = (a.getAttribute('href') || '').split('/').filter(Boolean);
                if (p.length == 1 && !['explore','reels','direct','accounts'].includes(p[0])) out.push(p[0]); }); return out; }""")
        except Exception:
            return []


class IgWeb:
    def __init__(self, get_page, cancel, cfg, say=None):
        self.get_page, self.cancel, self.cfg, self.say = get_page, cancel, cfg, say or (lambda t: None)
        self.folder = config.home()
        self.store = bulk_core.Store(self.folder)

    # ---- settings (same names as the phone's Instagram control card)
    def opts(self, st):
        c = self.cfg
        def num(k, d):
            try:
                v = float(c.get(k, ""))
                return v if v >= 0 else d
            except Exception: return d
        o = {"cap": st.get("cap") or int(num("ig_cap", 0)) or 200, "min_s": num("ig_min", 0), "max_s": num("ig_max", 0), "batch": int(num("ig_batch", 0)),
             "rest_min": num("ig_rest", 5) or 5, "dry": st.get("dry"), "kw": st.get("kw"), "only": st.get("only"), "scroll": st.get("scroll", True),
             "until_liked": st.get("until_liked")}
        return o

    # ---- run a list of steps (instagram.py output); returns what Jerry says
    def pick_page(self):
        """The tab to work in: an open Instagram tab if there is one, otherwise the current tab sent to Instagram."""
        page = self.get_page()
        try:
            for p in page.context.pages:
                if not p.is_closed() and "instagram.com" in (p.url or ""):
                    p.bring_to_front(); return p, True
        except Exception:
            pass
        return page, "instagram.com" in (page.url or "")

    def run(self, steps):
        page, on_ig = self.pick_page()
        first = steps[0].get("k") if steps else ""
        if not on_ig and any(s.get("k") in ("ig_bulk", "click_any", "screen_text", "ig_followcheck") for s in steps) and first != "open":
            try: page.goto("https://www.instagram.com/", wait_until="domcontentloaded")
            except Exception: pass
            return "I opened Instagram in my browser. Sign in there if needed, open the page with the people or posts, then say it again."
        pw = PwPage(page, self.cancel)
        msg = ""
        for st in steps:
            if self.cancel.is_set(): return msg or "Stopped."
            ok, m = self.step(page, pw, st)
            if m: msg = m
            if not ok and not st.get("optional"):
                return m or "I couldn't do that in Instagram."
        return msg or "Done."

    def step(self, page, pw, st):
        k = st.get("k")
        vw = page.viewport_size or {"width": 1200, "height": 850}
        try:
            if k == "open":
                if "instagram.com" not in page.url: page.goto(HOME, wait_until="domcontentloaded")
                pw.sleep(1.2); return True, ""
            if k == "wait": return pw.sleep(int(st.get("ms", 1000)) / 1000.0), ""
            if k == "click_any": return self.click_any(page, pw, st)
            if k == "type": page.keyboard.type(str(st.get("text", "")), delay=15); return True, ""
            if k == "enter": page.keyboard.press("Enter"); pw.sleep(1.5); return True, ""
            if k == "back": page.go_back(); pw.sleep(1.0); return True, ""
            if k == "scroll":
                d = st.get("dir", "down")
                page.mouse.wheel(0, {"down": 700, "up": -700}.get(d, 700)); pw.sleep(0.8); return True, ""
            if k == "dtap":
                x, y = self.media_center(page, vw)
                page.mouse.dblclick(x, y); pw.sleep(0.8); return True, ""
            if k == "tap_at":
                page.mouse.click(vw["width"] * float(st.get("x", .5)), vw["height"] * float(st.get("y", .5))); pw.sleep(0.7); return True, ""
            if k == "swipe_h":
                page.keyboard.press("ArrowLeft" if st.get("dir") == "right" else "ArrowRight"); pw.sleep(0.8); return True, ""
            if k == "hold": return True, ""                       # a long press has no use on the website
            if k == "pace": return pw.sleep(2.5), ""
            if k == "screen_text": return self.screen_text(page, st)
            if k == "save_clip":
                u = page.url
                with open(os.path.join(self.folder, "ig_links.txt"), "a", encoding="utf-8") as f: f.write(u + "\n")
                return True, "Saved the link to your Instagram links list."
            if k == "ig_followcheck": return self.followcheck(page, st)
            if k == "ig_bulk":
                if st.get("mode") == "collect":
                    return True, bulk_core.collect(pw, st.get("which", "followers"), self.folder)
                return True, bulk_core.run(pw, st.get("mode", "follow"), self.opts(st), self.store)
        except Exception as e:
            return False, "That failed in Instagram: %s" % str(e)[:80]
        return False, "I can't do the %s step on the PC." % k

    # ---- pieces
    def media_center(self, page, vw):
        try:
            r = page.evaluate("""() => { let best = null, bd = 1e9; const cy = innerHeight / 2;
              document.querySelectorAll('article img, article video, video').forEach(e => { const r = e.getBoundingClientRect();
                if (r.width < 100) return; const d = Math.abs((r.top + r.bottom) / 2 - cy); if (d < bd) { bd = d; best = r; } });
              return best ? [best.left + best.width / 2, best.top + best.height / 2] : null; }""")
            if r: return r[0], r[1]
        except Exception: pass
        return vw["width"] / 2, vw["height"] / 2

    def click_any(self, page, pw, st):
        labels = [str(x) for x in st.get("labels", [])]
        exact = bool(st.get("exact"))
        names = []
        for l in labels:
            names += ALIAS.get(l.lower(), []) + [l]
        seen, names = set(), [n for n in names if not (n.lower() in seen or seen.add(n.lower()))]
        for attempt in range(int(st.get("max", 6))):
            if pw.cancelled(): return False, "Stopped."
            for n in names:
                if self.try_click(page, n, exact):
                    pw.sleep(st.get("wait", 1400) / 1000.0); return True, ""
            pw.sleep(0.9)
            if st.get("optional") and attempt >= 1: return True, ""
        return False, "I couldn't find %s on Instagram's website. The button may have a different name." % (labels[0] if labels else "that")

    def try_click(self, page, name, exact):
        rx = re.compile(r"^\s*%s\s*$" % re.escape(name), re.I)
        tries = [lambda: page.get_by_role("link", name=rx), lambda: page.get_by_role("button", name=rx),
                 lambda: page.locator('svg[aria-label="%s"]' % name.replace('"', "")).locator("xpath=ancestor::*[self::button or self::a or @role='button' or @role='link'][1]")]
        if not exact:
            tries.append(lambda: page.get_by_text(re.compile(re.escape(name), re.I)))
        for t in tries:
            try:
                loc = t()
                for i in range(min(loc.count(), 6)):
                    el = loc.nth(i)
                    if el.is_visible():
                        el.click(timeout=2500); return True
            except Exception:
                continue
        return False

    def screen_text(self, page, st):
        n, kind = int(st.get("n", 4)), st.get("kind", "post")
        sel = {"post": "article", "comments": "div[role=dialog], article", "dm": "main"}.get(kind, "main")
        try: txt = page.locator(sel).first.inner_text(timeout=3000)
        except Exception: txt = ""
        skip = {"like", "comment", "share", "save", "more", "reply", "follow", "following", "send", "see translation", "view replies", "hide replies"}
        lines, seen = [], set()
        for ln in txt.splitlines():
            ln = ln.strip()
            if len(ln) < 3 or ln.lower() in skip or ln.replace(",", "").replace(".", "").isdigit() or ln in seen: continue
            seen.add(ln); lines.append(ln)
        if not lines: return False, "I couldn't read any text on this page."
        return True, ". ".join(lines[:n])

    def followcheck(self, page, st):
        who = st.get("name") or "them"
        try:
            texts = [t.strip().lower() for t in page.locator("header button, main button").all_inner_texts()]
        except Exception: texts = []
        if "following" in texts: return True, "You follow %s." % who
        if "requested" in texts: return True, "You asked to follow %s. They haven't accepted yet." % who
        if "follow back" in texts: return True, "You don't follow %s, but they follow you." % who
        if "follow" in texts: return True, "You don't follow %s." % who
        return False, "I can't see a follow button. Open their profile first."
