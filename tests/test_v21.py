import base64, io, json, zipfile
import brain, claude, ghpush


def mkzip(files, top=""):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for k, v in files.items():
            z.writestr(top + k, v)
    return b.getvalue()


PROJ = {"settings.gradle.kts": "x", "app/build.gradle.kts": 'versionName = "9.9.9"', "a.kt": "A", "build/out.txt": "n",
        "app/__pycache__/x.pyc": "n", "app/k.jks": "n", "gradlew": "g"}


def test_plan_strips_top_and_skips():
    p = ghpush.plan(mkzip(PROJ, "jerry/"))
    assert set(p["files"]) == {"settings.gradle.kts", "app/build.gradle.kts", "a.kt", "gradlew"}
    assert p["files"]["gradlew"][1] == "100755"
    assert ghpush.version_of(p["files"]) == "9.9.9"


def test_plan_rejects_other_zip():
    assert "error" in ghpush.plan(mkzip({"a.txt": "1"}))
    assert "error" in ghpush.plan(b"nope")


def test_blob_sha_matches_git():
    assert ghpush.blob_sha(b"hello\n") == "ce013625030ba8dba906f756967f9e9ca394464a"


def fake(old_files, calls):
    head, tree = "h1", "t1"
    def http(method, path, token, body=None):
        calls.append((method, path.split("?")[0]))
        if "/git/ref/heads" in path:
            return 200, {"object": {"sha": head}}, ""
        if "/git/commits/h1" in path:
            return 200, {"tree": {"sha": tree}}, ""
        if "/git/trees/t1" in path:
            return 200, {"truncated": False, "tree": [{"path": k, "type": "blob", "mode": "100644", "sha": ghpush.blob_sha(v.encode())} for k, v in old_files.items()]}, ""
        if path.endswith("/git/blobs"):
            return 201, {"sha": ghpush.blob_sha(base64.b64decode(body["content"]))}, ""
        if path.endswith("/git/trees"):
            calls.append(("TREE", sorted(e["path"] for e in body["tree"])))
            return 201, {"sha": "t2"}, ""
        if path.endswith("/git/commits"):
            assert body["parents"] == ["h1"]
            return 201, {"sha": "c2"}, ""
        if method == "PATCH":
            assert body["force"] is True
            return 200, {}, ""
    return http


def test_push_uploads_only_changed(tmp_path, monkeypatch):
    zp = tmp_path / "j.zip"; zp.write_bytes(mkzip(PROJ))
    calls = []
    monkeypatch.setattr(ghpush, "_http", fake({"settings.gradle.kts": "x", "old.kt": "o", "update.json": "{}"}, calls))
    r = json.loads(ghpush.push(str(zp), "o/r", "main", "tok"))
    assert r["ok"] and r["sha"] == "c2" and r["version"] == "9.9.9"
    assert r["changed"] == 3 and r["removed"] == 1
    tree = [c[1] for c in calls if c[0] == "TREE"][0]
    assert "update.json" in tree and "old.kt" not in tree


def test_push_noop(tmp_path, monkeypatch):
    zp = tmp_path / "j.zip"; zp.write_bytes(mkzip({"settings.gradle.kts": "x", "app/build.gradle.kts": "y"}))
    monkeypatch.setattr(ghpush, "_http", fake({"settings.gradle.kts": "x", "app/build.gradle.kts": "y"}, []))
    assert json.loads(ghpush.push(str(zp), "o/r", "main", "t"))["noop"]


def test_push_bad_token(tmp_path, monkeypatch):
    zp = tmp_path / "j.zip"; zp.write_bytes(mkzip(PROJ))
    monkeypatch.setattr(ghpush, "_http", lambda *a, **k: (401, {}, ""))
    r = json.loads(ghpush.push(str(zp), "o/r", "main", "t"))
    assert not r["ok"] and "token" in r["error"]


def test_digest_keeps_errors():
    log = "\n".join(["2026-01-01T00:00:00.1Z compile ok"] * 50 + ["2026-01-01T00:00:01Z e: Foo.kt: (3, 4): Unresolved reference: bar",
                     "2026-01-01T00:00:02Z > Task :app:compileDebugKotlin FAILED", "* What went wrong:", "Execution failed for task", "detail line"])
    d = ghpush.digest(log)
    assert "Unresolved reference: bar" in d and "compile ok" not in d and "detail line" in d and "2026" not in d
    assert len(ghpush.digest("x error\n" * 2000)) < 4000


def test_failure_text(monkeypatch):
    def http(m, path, tok, body=None):
        if "/jobs?" in path:
            return 200, {"jobs": [{"id": 5, "name": "build", "conclusion": "failure", "steps": [{"name": "Build", "conclusion": "failure"}]}]}, ""
        return 302, "", "https://logs/x"
    monkeypatch.setattr(ghpush, "_http", http)
    monkeypatch.setattr(ghpush, "_fetch_text", lambda u: "e: A.kt: Unresolved reference: z")
    t = json.loads(ghpush.failure("o/r", "t", "9", "12"))["text"]
    assert "run #12" in t and "Failed step: Build" in t and "Unresolved reference: z" in t


def test_run_for(monkeypatch):
    monkeypatch.setattr(ghpush, "_http", lambda *a, **k: (200, {"workflow_runs": [{"id": 3, "event": "push", "status": "completed", "conclusion": "success"}]}, ""))
    r = json.loads(ghpush.run_for("o/r", "t", "sha"))
    assert r["found"] and r["conclusion"] == "success"


def test_claude_parse():
    assert claude.parse("type in claude fix the build error")["action"]["text"] == "fix the build error"
    assert claude.parse("tell claude to continue")["action"]["text"] == "continue"
    assert claude.parse("push the zip to github")["action"]["mode"] == "push"
    assert claude.parse("update jerry from claude")["action"]["mode"] == "claude"
    assert claude.parse("claude limit")["action"]["kind"] == "claude_limit"
    assert claude.parse("call amma") is None and claude.parse("what is the weather") is None


def test_brain_routes():
    brain.reset_all()
    r = json.loads(brain.handle("type in claude make the orb bigger"))
    assert r["action"]["kind"] == "claude_type"


def test_limit_seconds():
    n = lambda t: json.dumps([{"t": t}])
    assert claude.limit_seconds(n("You've reached your limit. It resets at 4:30 PM."), 15 * 3600) == 5460
    assert claude.limit_seconds(n("Limit reached. Try again in 2 hours 15 minutes")) == 8160
    assert claude.limit_seconds(n("hello")) == 0


def test_send_bounds():
    nodes = [{"d": "Send message", "c": True, "b": [900, 2100, 1000, 2200]}, {"b": [0, 0, 1080, 2400]}]
    assert json.loads(claude.send_bounds(json.dumps(nodes))) == [900, 2100, 1000, 2200]
