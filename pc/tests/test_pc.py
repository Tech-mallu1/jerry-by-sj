import json, os, sys, tempfile, threading, urllib.request
ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
sys.path[:0] = [os.path.join(ROOT, "app", "src", "main", "python"), os.path.join(ROOT, "pc")]
import brain, modes, jyotish, sync
from jerry_pc import rl, sync_server, executor, web, config


def test_bandit_prefers_what_works_and_never_explores_risky():
    import random
    b = rl.Bandit(rng=random.Random(1))
    for _ in range(40):
        b.reward(1, "open_app:x", "powershell"); b.reward(-1, "open_app:x", "startfile")
    picks = [b.choose("open_app:x", ["startfile", "cmd start", "powershell"]) for _ in range(60)]
    assert picks.count("powershell") > 40
    assert all(b.choose("apply to jobs", ["safe", "other"]) == "safe" for _ in range(30))
    assert rl.feedback("good job") == 1 and rl.feedback("that was wrong") == -1 and rl.feedback("open chrome") == 0


def test_sync_merge_renumbers_and_unions():
    modes.init(tempfile.mktemp()); jyotish.init(tempfile.mktemp())
    modes.save("question from pc one"); modes.save("shared question")
    phone = {"learning": [{"n": 1, "q": "shared question", "t": "2026-12-05 10:00", "count": 3, "a": "answer"},
                          {"n": 2, "q": "phone only", "t": "2026-12-05 11:00", "count": 1, "a": ""}],
             "jyotish": {"me": {"date": [1996, 3, 12], "time": [6, 30], "place": ["Thrissur", 10.5, 76.2, 5.5]}}}
    out = sync.merge(phone)
    qs = [i["q"] for i in out["learning"]]
    assert sorted(qs) == sorted(["question from pc one", "shared question", "phone only"])
    assert [i["n"] for i in out["learning"]] == [1, 2, 3]
    assert next(i for i in out["learning"] if i["q"] == "shared question")["a"] == "answer"
    assert "me" in out["jyotish"]


def test_sync_server_roundtrip():
    modes.init(tempfile.mktemp()); jyotish.init(tempfile.mktemp())
    srv = sync_server.SyncServer(0, "tok", sync.bundle, sync.merge).start()
    base = "http://127.0.0.1:%d" % srv.port
    req = urllib.request.Request(base + "/bundle", data=json.dumps({"learning": [{"n": 1, "q": "hello", "t": "2026-12-05 09:00", "count": 1, "a": ""}]}).encode(),
                                 headers={"X-Jerry-Token": "tok", "Content-Type": "application/json"}, method="POST")
    r = json.loads(urllib.request.urlopen(req, timeout=5).read())
    assert r["learning"][0]["q"] == "hello"
    bad = urllib.request.Request(base + "/bundle", headers={"X-Jerry-Token": "no"})
    try:
        urllib.request.urlopen(bad, timeout=5); assert False
    except urllib.error.HTTPError as e:
        assert e.code == 401
    srv.stop()


class FakeTg:
    def __init__(self): self.calls = []
    def lookup(self, n): self.calls.append(("lookup", n)); return "found"
    def movie(self, n): self.calls.append(("movie", n)); return "choice", "I found 2 options"
    def pick(self, i): self.calls.append(("pick", i)); return "Getting it."


class FakeWeb:
    def ask_ai(self, q): return "AI says " + q
    def job_hunt(self, site, apply, resume, per, say): return "done %s %s" % (site, apply)


def _ex():
    said = []
    e = executor.Executor({"jobs_per_site": 3, "resume_path": ""}, rl.Bandit(), FakeTg(), FakeWeb(), said.append, said.append)
    return e, said


def test_executor_kinds(monkeypatch=None):
    import webbrowser
    opened = []
    webbrowser.open = lambda u: opened.append(u)
    modes.init(tempfile.mktemp())
    e, said = _ex()
    e.perform(json.dumps({"type": "execute", "say": "Sure.", "action": {"kind": "web_search", "query": "cyber forensics", "site": "google"}}))
    assert "google.com/search?q=cyber%20forensics" in opened[0]
    e.perform(json.dumps({"type": "execute", "say": " ", "action": {"kind": "navigate", "dest": "Kochi", "mode": "d"}}))
    assert "maps/dir" in opened[1] and "Kochi" in opened[1]
    e.perform(json.dumps({"type": "execute", "say": " ", "action": {"kind": "ai_mode", "question": "what is a hash"}}))
    assert "AI says what is a hash" in said
    e.perform(json.dumps({"type": "execute", "say": " ", "action": {"kind": "job_hunt", "site": "naukri", "apply": True}}))
    assert "done naukri True" in said
    e.perform(json.dumps({"type": "execute", "say": " ", "action": {"kind": "tg_lookup", "number": "9876543210"}}))
    assert e.tg.calls[-1] == ("lookup", "9876543210")
    e.perform(json.dumps({"type": "execute", "say": " ", "action": {"kind": "tv", "key": "power"}}))
    assert any("needs the phone" in s for s in said)


def test_brain_end_to_end_on_pc():
    brain.configure(json.dumps({"store": tempfile.mktemp(), "ai": True, "auto": True}))
    brain.reset()
    brain.set_context("[]", json.dumps([{"label": "Notepad", "pkg": "notepad.exe"}]))
    modes.set_modes(json.dumps({k: True for k in modes.NAMES}))
    r = json.loads(brain.handle("whose number is 9 8 7 6 5 4 3 2 1 0"))
    assert r["action"]["kind"] == "tg_lookup" and r["action"]["number"] == "9876543210"
    r = json.loads(brain.handle("apply for jobs on naukri"))
    assert r["action"]["kind"] == "job_hunt"
    r = json.loads(brain.handle("download the movie leo"))
    assert r["action"]["kind"] == "tg_movie"
    modes.set_modes(json.dumps({"automation": False}))
    r = json.loads(brain.handle("download the movie leo"))
    assert "switched off" in r["say"]
    modes.set_modes(json.dumps({"automation": True}))


def test_extract_answer():
    txt = "Search\nwhat is a hash\nA hash is a fixed-size fingerprint of data.\nIt is used to verify integrity.\nAI responses may include mistakes\nSources"
    assert web.extract_answer(txt, "what is a hash").startswith("A hash is a fixed-size")


# ------------------------------------------------------------------ v1.53: mic session, instagram, flowcharts on the PC
import time
from jerry_pc import voice, bulk_core, teach_pc


class _Src:
    def __enter__(self): return self
    def __exit__(self, *a): return False


class _Rec:
    def adjust_for_ambient_noise(self, s, d): self.adjusted = getattr(self, "adjusted", 0) + 1


def _voice(sentences, cfg=None):
    heard, state = [], []
    v = voice.Voice(dict({"name": "Sai", "mic_idle_s": 180}, **(cfg or {})), heard.append, lambda s: None, state.append)
    v.opened = 0
    queue_ = list(sentences)

    def open_src():
        v.opened += 1; v._rec = _Rec(); return _Src()
    class Timeout(Exception): pass
    Timeout.__name__ = "WaitTimeoutError"
    def listen(src, phrase_limit=15):
        if not queue_: time.sleep(0.05); raise Timeout()
        return queue_.pop(0)
    v._open_source, v._listen, v._transcribe = open_src, listen, lambda a: a
    v.speak = lambda t: None
    return v, heard, state


def _wait(cond, sec=3):
    end = time.time() + sec
    while time.time() < end and not cond(): time.sleep(0.02)
    return cond()


def test_mic_stays_on_for_many_commands_and_stops_on_the_stop_word():
    v, heard, state = _voice(["open chrome", "what time is it", "play music", "stop listening", "never heard"])
    v.start_session()
    assert _wait(lambda: not v.session)
    assert heard == ["open chrome", "what time is it", "play music"]
    assert v.opened == 1 and state == [True, False]


def test_mic_wake_mode_needs_jerry_and_idle_timeout_switches_off():
    v, heard, _ = _voice(["random chatter", "Jerry open notepad"])
    v.start_session(wake=True)
    assert _wait(lambda: len(heard) == 1); assert heard == ["open notepad"]; v.stop_session()
    v2, _, _ = _voice([], {"mic_idle_s": 0.2})
    v2.start_session(); assert _wait(lambda: not v2.session, 4)


class _FakePage:
    """A follow list: 6 people, 3 visible at a time, scrolls by 2."""
    def __init__(self, people, killed=False):
        self.people, self.top, self.clicked, self.killed, self._cancel = people, 0, [], killed, False
    def text(self): return "Limit: Try again later" if self.killed else " ".join(self.people)
    def buttons(self, labels, aria):
        return [bulk_core.Btn(n, "Follow", n, 10, 100 * (i + 1)) for i, n in enumerate(self.people[self.top:self.top + 3]) if n not in self.clicked]
    def click(self, b): self.clicked.append(b.name); return True
    def confirm(self, labels): return False
    def scroll(self): self.top = min(self.top + 2, max(0, len(self.people) - 3))
    def url(self): return "u"
    def back(self): pass
    def signature(self): return (self.top, tuple(self.clicked))
    def settle(self): pass
    def sleep(self, s): return True
    def has_liked(self): return False
    def cancelled(self): return self._cancel
    def row_names(self): return self.people


def test_follow_all_goes_top_to_bottom_and_scrolls_to_the_end(tmp_path):
    pg = _FakePage(list("abcdef"))
    out = bulk_core.run(pg, "follow", {"cap": 200}, bulk_core.Store(str(tmp_path)))
    assert pg.clicked == list("abcdef") and "6" in out
    again = bulk_core.run(_FakePage(list("abcdef")), "follow", {"cap": 200}, bulk_core.Store(str(tmp_path)))
    assert "6 were already done" in again


def test_bulk_dry_run_clicks_nothing_and_kill_phrase_stops(tmp_path):
    pg = _FakePage(list("abc")); out = bulk_core.run(pg, "follow", {"dry": True}, bulk_core.Store(str(tmp_path)))
    assert pg.clicked == [] and "Preview" in out
    pg = _FakePage(list("abc"), killed=True); out = bulk_core.run(pg, "follow", {}, bulk_core.Store(str(tmp_path)))
    assert pg.clicked == [] and "protect your account" in out


class _FakeBe:
    mode = "web"
    def __init__(self): self.log = []; self.texts = {"Accept": 1}
    def sleep(self, s): return True
    def open_app(self, l): self.log.append(("open", l)); return True
    def open_url(self, u): self.log.append(("url", u)); return True
    def type_text(self, t): self.log.append(("type", t))
    def click_text(self, t, w=0.0): self.log.append(("click", t)); return t in self.texts
    def __getattr__(self, n): return lambda *a, **k: True


def test_flowchart_runner_runs_steps_and_cancel_stops():
    be = _FakeBe(); ev = threading.Event()
    ok, msg = teach_pc.Runner(be, lambda p, s: "", ev).run({"steps": [{"k": "url", "u": "https://x.com"}, {"k": "type", "text": "hi"}]})
    assert ("type", "hi") in be.log
    ev.set()
    ok, msg = teach_pc.Runner(be, lambda p, s: "", ev).run({"steps": [{"k": "type", "text": "no"}]})
    assert not ok and ("type", "no") not in be.log


def test_executor_routes_new_kinds(monkeypatch):
    said = []
    class W:
        def run(self, fn, t=0): return fn()
    ex = executor.Executor({"modes": {}}, rl.Bandit(tempfile.mktemp()), None, W(), said.append, said.append)
    assert ex._do("ig_stop", {}) == (True, "Nothing is running.")
    ok, m = ex._do("tv", {}); assert not ok and "phone" in m
    ex._ig_run = lambda steps: "Followed 3."
    assert ex._do("insta", {"steps": [{"k": "ig_bulk"}], "done_say": "ok"})[0]
    ex.job.join(3); assert said and said[-1] == "Followed 3."
    flows = []
    ex._flow_run = lambda flow: flows.append(flow) or "Went through 1."
    ex._do("teach", {"flow": {"steps": []}}); ex.job.join(3); assert flows and said[-1] == "Went through 1."


def test_restarting_the_mic_never_leaves_two_listeners():
    v, heard, _ = _voice(["one", "two", "three"])
    v.start_session(); v.stop_session(); v.start_session()
    assert _wait(lambda: len(heard) == 3); time.sleep(0.3)
    assert heard == ["one", "two", "three"]          # each sentence heard once, not twice
    v.stop_session()


def test_instagram_tab_is_picked_or_opened_and_close_tab_works():
    from jerry_pc import igweb
    class Ctx: pages = []
    class P:
        def __init__(s, url): s.url, s.context, s.went, s.front = url, Ctx, [], False
        def is_closed(s): return False
        def goto(s, u, **k): s.went.append(u)
        def bring_to_front(s): s.front = True
    naukri, ig = P("https://naukri.com"), P("https://www.instagram.com/x/followers/")
    Ctx.pages = [naukri, ig]
    w = igweb.IgWeb(lambda: naukri, threading.Event(), {})
    assert w.pick_page() == (ig, True) and ig.front
    Ctx.pages = [naukri]
    msg = w.run([{"k": "ig_bulk", "mode": "follow"}])
    assert naukri.went == ["https://www.instagram.com/"] and "Instagram" in msg
    keys = []
    from jerry_pc import pc_ui
    pc_ui.key = lambda *k: keys.append(k)
    ex = executor.Executor({"modes": {}}, rl.Bandit(tempfile.mktemp()), None, None, lambda t: None, lambda t: None)
    assert ex._do("close_app", {"label": "this tab"})[0] and keys == [("ctrl", "w")]
    assert config.browser_exe({"browser": "chrome"}) == ""
