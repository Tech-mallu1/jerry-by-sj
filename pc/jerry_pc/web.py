"""Chrome automation (Playwright, using your installed Chrome and its own Jerry profile so your logins stay): Google AI Mode answers and the
Naukri / LinkedIn job hunt.  Everything runs on one worker thread because Playwright needs that."""
import concurrent.futures
import re
import urllib.parse

from . import config


class Web:
    def __init__(self, cfg):
        self.cfg = cfg
        self.ex = concurrent.futures.ThreadPoolExecutor(1)
        self.pw = None
        self.ctx = None

    def run(self, fn, timeout=900):
        return self.ex.submit(fn).result(timeout)

    def _context(self):
        if self.ctx:
            try:
                self.ctx.pages; return self.ctx
            except Exception:
                self.ctx = None
        from playwright.sync_api import sync_playwright
        if not self.pw:
            self.pw = sync_playwright().start()
        exe = config.browser_exe(self.cfg)
        kw = {"executable_path": exe} if exe else {"channel": "chrome"}       # Brave if installed, otherwise Chrome
        self.ctx = self.pw.chromium.launch_persistent_context(config.path("brave_profile" if exe else "chrome_profile"), headless=False, viewport={"width": 1200, "height": 850}, **kw)
        return self.ctx

    def page(self):
        """The one browser tab Jerry's flowcharts and Instagram use. Call it only on the Playwright thread (inside run)."""
        ctx = self._context()
        pg = getattr(self, "_pg", None)
        try:
            if pg is not None and not pg.is_closed(): return pg
        except Exception:
            pass
        live = [p for p in ctx.pages if not p.is_closed()]
        self._pg = live[0] if live else ctx.new_page()
        return self._pg

    # ------------------------------------------------------------ Google AI Mode
    def ask_ai(self, question):
        def go():
            page = self._context().new_page()
            page.goto("https://www.google.com/search?udm=50&q=" + urllib.parse.quote(question), wait_until="domcontentloaded")
            last, stable = "", 0
            for _ in range(40):
                page.wait_for_timeout(1500)
                try:
                    txt = page.inner_text("body")
                except Exception:
                    continue
                if "unusual traffic" in txt.lower() or "not a robot" in txt.lower():
                    return "Google wants a captcha. Solve it in the Chrome window, then ask again."
                stable = stable + 1 if txt == last else 0
                last = txt
                if stable >= 3 and len(txt) > 250:
                    break
            return extract_answer(last, question)
        return self.run(go, 120)

    # ------------------------------------------------------------ jobs
    def job_hunt(self, site, apply, resume, per, say):
        kws = ["digital forensics", "cyber security fresher", "soc analyst fresher", "cyber forensic"]
        out = []
        if site in ("naukri", "both"):
            out.append(self.run(lambda: self._naukri(kws, apply, resume, per, say)))
        if site in ("linkedin", "both"):
            out.append(self.run(lambda: self._linkedin(kws, apply, per, say)))
        return " ".join(out)

    def _login_needed(self, page, what):
        return "Please sign in to %s in the Chrome window that opened, then say apply for jobs again." % what

    def _naukri(self, kws, apply, resume, per, say):
        ctx = self._context()
        page = ctx.new_page()
        page.goto("https://www.naukri.com/mnjuser/profile", wait_until="domcontentloaded"); page.wait_for_timeout(4000)
        if re.search(r"login|nlogin", page.url, re.I) or page.locator("text=/^Login$/").count():
            return self._login_needed(page, "Naukri")
        msg = ""
        if resume:
            try:
                page.locator("input[type=file]").first.set_input_files(resume); page.wait_for_timeout(4000); msg = "Naukri resume updated. "
            except Exception:
                msg = "I couldn't update the Naukri resume. "
        n = 0
        if apply:
            for kw in kws:
                if n >= per: break
                page.goto("https://www.naukri.com/%s-jobs?experience=0" % re.sub(r"[^a-z0-9]+", "-", kw.lower()), wait_until="domcontentloaded"); page.wait_for_timeout(3500)
                links = page.eval_on_selector_all("a.title, a[href*='job-listings']", "els => els.map(e => e.href)")
                for href in list(dict.fromkeys(links))[: per * 2]:
                    if n >= per: break
                    j = ctx.new_page()
                    try:
                        j.goto(href, wait_until="domcontentloaded"); j.wait_for_timeout(2500)
                        b = j.locator("button:has-text('Apply'), #apply-button").first
                        t = (b.inner_text() or "").strip().lower() if b.count() else ""
                        if t in ("apply", "apply now", "easy apply") or t.startswith("apply"):
                            if "company site" in t: continue
                            b.click(); j.wait_for_timeout(3000)
                            if j.locator("text=/applied|successfully/i").count(): n += 1; say("Applied to %d on Naukri." % n)
                    except Exception:
                        pass
                    finally:
                        j.close()
        return msg + ("Applied to %d jobs on Naukri." % n if apply else "")

    def _linkedin(self, kws, apply, per, say):
        if not apply:
            return ""
        ctx = self._context()
        page = ctx.new_page()
        n = 0
        for kw in kws:
            if n >= per: break
            page.goto("https://www.linkedin.com/jobs/search/?keywords=%s&location=India&f_TPR=r604800&f_E=1%%2C2&f_AL=true" % urllib.parse.quote(kw), wait_until="domcontentloaded")
            page.wait_for_timeout(4500)
            if re.search(r"login|authwall|checkpoint", page.url, re.I):
                return self._login_needed(page, "LinkedIn")
            cards = page.locator("li[data-occludable-job-id], div.job-card-container")
            for i in range(min(cards.count(), per * 2)):
                if n >= per: break
                try:
                    cards.nth(i).click(); page.wait_for_timeout(2500)
                    ea = page.locator("button:has-text('Easy Apply')").first
                    if not ea.count(): continue
                    ea.click(); page.wait_for_timeout(2000)
                    for _ in range(9):
                        if page.locator("text=/Application sent|application was sent/i").count(): n += 1; say("Applied to %d on LinkedIn." % n); break
                        if page.locator("text=/Please enter|Enter a valid|Make a selection|required/i").count():
                            page.keyboard.press("Escape"); page.wait_for_timeout(600)
                            d = page.locator("button:has-text('Discard')").first
                            if d.count(): d.click()
                            break
                        for lab in ("Submit application", "Review", "Next", "Continue"):
                            b = page.locator("button:has-text('%s')" % lab).first
                            if b.count() and b.is_visible(): b.click(); break
                        page.wait_for_timeout(1500)
                    for lab in ("Done", "Dismiss"):
                        b = page.locator("button:has-text('%s')" % lab).first
                        if b.count() and b.is_visible(): b.click()
                except Exception:
                    continue
        return "Applied to %d jobs on LinkedIn." % n


def extract_answer(text, question):
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    start = 0
    q = question.lower()[:25]
    for i, l in enumerate(lines):
        if q and q in l.lower():
            start = i + 1
    stop = re.compile(r"AI responses may include mistakes|Ask anything|Dive deeper|^Sources$|^Show all|^Show more|Share feedback", re.I)
    out = []
    for l in lines[start:]:
        if stop.search(l): break
        if len(l) < 3 or re.fullmatch(r"(?:AI Mode|All|Images|Videos|News|More|Sign in|Search|Thinking.*)", l, re.I): continue
        out.append(l)
    ans = " ".join(out).strip()
    return ans[:1800] if ans else "Google AI Mode didn't give an answer I could read."
