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
