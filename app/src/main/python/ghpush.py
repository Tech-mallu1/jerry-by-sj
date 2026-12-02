"""Puts a Jerry project zip into the GitHub repository, watches the build, and reads the error when it fails.

It uses GitHub's own web API with a token that you keep in Jerry's settings (never in the code or the repository).
One commit is made on top of the branch's latest commit whose files are exactly the zip's files (so files that the zip no longer
has are removed, like `git push -f` of the same content) and only changed files are uploaded. A push by this token starts the
build workflow the same way a normal push does.
"""
import base64
import hashlib
import io
import json
import re
import urllib.error
import urllib.request
import zipfile

API = "https://api.github.com"
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".gradle", ".idea", "node_modules"}
SKIP_NAMES = {".DS_Store", "local.properties", "Thumbs.db"}
SKIP_SUFFIX = (".jks", ".keystore", ".p12", ".pem", ".pyc", ".key")
KEEP_FROM_REPO = ("update.json",)          # written by the build itself, so a zip without it must not delete it
MAX_FILE = 50 * 1024 * 1024
STATE = {"phase": "", "detail": ""}


# ------------------------------------------------------------------ the zip
def blob_sha(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def _skip(path):
    parts = path.split("/")
    if any(p in SKIP_DIRS for p in parts[:-1]) or parts[-1] in SKIP_NAMES or parts[-1].lower().endswith(SKIP_SUFFIX):
        return True
    return parts[0] == "build" or any(p == ".." for p in parts) or path.startswith("/")


def plan(zip_bytes):
    """{'files': {path: (bytes, mode)}, 'skipped': [...]} or {'error': '...'}"""
    try:
        z = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except Exception:
        return {"error": "That file isn't a zip I can open."}
    infos = [i for i in z.infolist() if not i.is_dir() and not i.filename.startswith("__MACOSX/")]
    names = [i.filename for i in infos]
    top = ""
    firsts = {n.split("/")[0] for n in names if "/" in n}
    for f in firsts:                                 # one wrapper folder around the project (jerry/...) is taken off
        if (f + "/settings.gradle.kts") in names:
            top = f + "/"
    files, skipped = {}, []
    for i in infos:
        n = i.filename
        if top:
            if not n.startswith(top):
                skipped.append(n); continue
            n = n[len(top):]
        if not n or _skip(n) or i.file_size > MAX_FILE:
            skipped.append(n); continue
        mode = "100755" if ((i.external_attr >> 16) & 0o111) or n == "gradlew" else "100644"
        files[n] = (z.read(i), mode)
    if "settings.gradle.kts" not in files or "app/build.gradle.kts" not in files:
        return {"error": "That zip doesn't look like the Jerry project, so I didn't push it."}
    return {"files": files, "skipped": skipped}


def version_of(files):
    try:
        t = files["app/build.gradle.kts"][0].decode("utf-8", "ignore")
        m = re.search(r'versionName\s*=\s*"([^"]+)"', t)
        return m.group(1) if m else ""
    except Exception:
        return ""


# ------------------------------------------------------------------ GitHub calls (replaceable in tests)
class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def _http(method, path, token, body=None):
    """(status, parsed JSON or text, Location header)."""
    url = path if path.startswith("http") else API + path
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Accept": "application/vnd.github+json", "Authorization": "Bearer " + token,
        "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "Jerry", "Content-Type": "application/json"})
    try:
        r = urllib.request.build_opener(_NoRedirect).open(req, timeout=60)
        status, raw, loc = r.status, r.read(), ""
    except urllib.error.HTTPError as e:
        status, raw, loc = e.code, e.read(), e.headers.get("Location", "")
    except Exception:
        return 0, "", ""
    text = raw.decode("utf-8", "replace")
    try:
        return status, json.loads(text), loc
    except Exception:
        return status, text, loc


def _fetch_text(url):
    """A plain download with no token (the log address GitHub redirects to carries its own permission)."""
    try:
        return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Jerry"}), timeout=60).read().decode("utf-8", "replace")
    except Exception:
        return ""


def _problem(status, what):
    if status == 0:
        return "I couldn't reach GitHub. Check the internet."
    if status in (401, 403):
        return "GitHub didn't accept the token. Check it in Jerry's settings."
    if status == 404:
        return "GitHub couldn't find %s. Check the repository name and that the token can use it." % what
    if status == 422:
        return "GitHub refused that change."
    return "GitHub answered with error %d." % status


# ------------------------------------------------------------------ push
def push(zip_path, repo, branch, token):
    """Returns JSON: {ok, sha, changed, removed, version, noop} or {ok: False, error}."""
    def fail(msg):
        STATE.update(phase="error", detail=msg)
        return json.dumps({"ok": False, "error": msg})
    try:
        with open(zip_path, "rb") as f:
            p = plan(f.read())
    except Exception:
        return fail("I couldn't read the zip file.")
    if "error" in p:
        return fail(p["error"])
    files = p["files"]
    STATE.update(phase="checking", detail="")
    st, ref, _ = _http("GET", "/repos/%s/git/ref/heads/%s" % (repo, branch), token)
    if st != 200:
        return fail(_problem(st, "the branch " + branch))
    head = ref["object"]["sha"]
    st, commit, _ = _http("GET", "/repos/%s/git/commits/%s" % (repo, head), token)
    if st != 200:
        return fail(_problem(st, "the latest commit"))
    st, tree, _ = _http("GET", "/repos/%s/git/trees/%s?recursive=1" % (repo, commit["tree"]["sha"]), token)
    if st != 200 or tree.get("truncated"):
        return fail(_problem(st, "the file list") if st != 200 else "The repository has too many files for me to compare.")
    old = {e["path"]: (e["sha"], e["mode"]) for e in tree["tree"] if e["type"] == "blob"}
    entries, todo = [], []
    for path in sorted(files):
        data, mode = files[path]
        sha = blob_sha(data)
        if old.get(path, ("",))[0] == sha:
            entries.append({"path": path, "mode": mode, "type": "blob", "sha": sha})
        else:
            todo.append((path, data, mode))
    for k in KEEP_FROM_REPO:
        if k not in files and k in old:
            entries.append({"path": k, "mode": old[k][1], "type": "blob", "sha": old[k][0]})
    removed = [x for x in old if x not in files and x not in KEEP_FROM_REPO]
    if not todo and not removed:
        STATE.update(phase="same", detail="")
        return json.dumps({"ok": True, "noop": True, "sha": head, "changed": 0, "removed": 0, "version": version_of(files)})
    for n, (path, data, mode) in enumerate(todo, 1):
        STATE.update(phase="uploading", detail="%d of %d" % (n, len(todo)))
        sha = ""
        for _try in range(3):
            st, b, _ = _http("POST", "/repos/%s/git/blobs" % repo, token,
                             {"content": base64.b64encode(data).decode("ascii"), "encoding": "base64"})
            if st in (200, 201):
                sha = b["sha"]; break
        if not sha:
            return fail(_problem(st, "the repository") if st != 201 else "Uploading %s failed." % path)
        entries.append({"path": path, "mode": mode, "type": "blob", "sha": sha})
    version = version_of(files)
    st, t, _ = _http("POST", "/repos/%s/git/trees" % repo, token, {"tree": entries})
    if st not in (200, 201):
        return fail(_problem(st, "the repository"))
    msg = "Jerry %s (pushed by Jerry from the Claude zip)" % ("v" + version if version else "update")
    st, c, _ = _http("POST", "/repos/%s/git/commits" % repo, token, {"message": msg, "tree": t["sha"], "parents": [head]})
    if st not in (200, 201):
        return fail(_problem(st, "the repository"))
    st, _r, _ = _http("PATCH", "/repos/%s/git/refs/heads/%s" % (repo, branch), token, {"sha": c["sha"], "force": True})
    if st != 200:
        return fail(_problem(st, "the branch " + branch))
    STATE.update(phase="pushed", detail=c["sha"])
    return json.dumps({"ok": True, "sha": c["sha"], "changed": len(todo), "removed": len(removed), "version": version})


# ------------------------------------------------------------------ the build
def run_for(repo, token, sha):
    """The workflow run for that commit: JSON {found, id, number, status, conclusion}."""
    st, d, _ = _http("GET", "/repos/%s/actions/runs?head_sha=%s&per_page=10" % (repo, sha), token)
    if st != 200 or not isinstance(d, dict):
        return json.dumps({"found": False, "error": _problem(st, "the build list")})
    runs = [r for r in d.get("workflow_runs", []) if r.get("event") in ("push", "workflow_dispatch")]
    if not runs:
        return json.dumps({"found": False})
    r = sorted(runs, key=lambda x: x.get("id", 0))[-1]
    return json.dumps({"found": True, "id": r["id"], "number": r.get("run_number"), "status": r.get("status"),
                       "conclusion": r.get("conclusion") or "", "url": r.get("html_url", "")})


_NOISE = re.compile(r"^\s*(##\[(group|endgroup)\]|\[command\]|\s*$)")
_KEY = re.compile(r"(?i)\berror\b|^e: |FAILED|What went wrong|Execution failed|Unresolved reference|Exception|AssertionError|"
                  r"cannot find symbol|Could not resolve|Could not find|No such file|##\[error\]|Missing|expected")
_AFTER = re.compile(r"What went wrong|Execution failed|Could not resolve|Could not find")


def digest(log, limit=3800):
    """The useful lines of a long build log: error lines, a little after the main failure, trimmed to a size Claude can read."""
    lines = []
    for ln in (log or "").splitlines():
        ln = re.sub(r"^\d{4}-\d\d-\d\dT[\d:.]+Z\s?", "", ln.rstrip())
        ln = re.sub(r"\x1b\[[0-9;]*m", "", ln)
        if not _NOISE.match(ln):
            lines.append(ln)
    keep = set()
    for i, ln in enumerate(lines):
        if _KEY.search(ln):
            keep.add(i)
            if _AFTER.search(ln):
                keep.update(range(i + 1, min(len(lines), i + 4)))
    picked = [lines[i] for i in sorted(keep)]
    if not picked:
        picked = lines[-40:]
    out, last = [], None
    for ln in picked:
        if ln != last:
            out.append(ln)
        last = ln
    text = "\n".join(out)
    if len(text) > limit:
        text = text[:limit // 3] + "\n...\n" + text[-(limit - limit // 3):]
    return text


def failure(repo, token, run_id, number=""):
    """JSON {text}: what to paste to Claude when the build failed."""
    st, d, _ = _http("GET", "/repos/%s/actions/runs/%s/jobs?filter=latest" % (repo, run_id), token)
    if st != 200 or not isinstance(d, dict):
        return json.dumps({"text": "", "error": _problem(st, "the build details")})
    bad = [j for j in d.get("jobs", []) if j.get("conclusion") == "failure"] or d.get("jobs", [])[:1]
    parts = []
    for j in bad[:2]:
        steps = [s["name"] for s in j.get("steps", []) if s.get("conclusion") == "failure"]
        st2, _b, loc = _http("GET", "/repos/%s/actions/jobs/%s/logs" % (repo, j["id"]), token)
        log = _fetch_text(loc) if loc else (_b if isinstance(_b, str) else "")
        parts.append("Failed step: %s\n%s" % (", ".join(steps) or j.get("name", "?"), digest(log)))
    head = "The GitHub build failed (run #%s). Please fix it and send the full zip again. Error details:\n" % (number or run_id)
    return json.dumps({"text": head + "\n\n".join(parts)})


def update_json(repo, branch, token):
    """update.json straight from the repository (the raw web address can lag a few minutes)."""
    st, d, _ = _http("GET", "/repos/%s/contents/update.json?ref=%s" % (repo, branch), token)
    if st != 200 or not isinstance(d, dict) or "content" not in d:
        return ""
    try:
        return base64.b64decode(d["content"]).decode("utf-8")
    except Exception:
        return ""
