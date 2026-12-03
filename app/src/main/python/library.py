"""Jerry's library: dictionaries (English, Hindi) and books (Python, Kotlin docs, your own files), all kept on the phone in one
SQLite file (library.db). Nothing here uses an AI service: words are looked up, books are searched with a small word index.

Downloads happen on the phone at run time, only from freely licensed sources:
  english  Wordset dictionary (GitHub: wordset/wordset-dictionary)       - modern English definitions
  webster  Webster's 1913 dictionary (GitHub: matthewreagan)            - old but large, used if Wordset fails
  hindi    FreeDict English-Hindi (freedict.org, found via its API)      - small and rough; also searched backwards (Hindi -> English)
  python   Python 3.12 documentation, plain text (docs.python.org)
  kotlin   Kotlin documentation (GitHub: JetBrains/kotlin-web-site, Apache 2.0)
Your own books and notes are added from files you pick (txt, md, html, epub, zip of those).
The same database also holds the Gmail addresses found by gmailscan.py.
"""
import base64
import gzip
import io
import json
import math
import re
import sqlite3
import tarfile
import threading
import time
import urllib.parse
import urllib.request
import zipfile

_LOCK = threading.RLock()
_con = None
_path = ":memory:"
STATE = {"job": "", "phase": "", "done": 0, "total": 0, "error": ""}
UA = "Mozilla/5.0 (Linux; Android 14) Jerry/1.21"

_STOP = set("a an the is are was were be to of in on for and or it this that my me i you your do does did how what why when which who "
            "can could should would please tell about with from at by as so if then than into jerry hey ok okay explain give show say "
            "know want need let us we have has had not no yes there their them they his her its our out up".split())
_DEVA = re.compile(r"[ऀ-ॿ]")


# ------------------------------------------------------------------ database
def use(path):
    """Open (or create) the library file. ':memory:' is used until this is called."""
    global _con, _path
    with _LOCK:
        if _con is not None:
            try:
                _con.close()
            except Exception:
                pass
        _con = None
        _path = path or ":memory:"
        _db()


def _db():
    global _con
    with _LOCK:
        if _con is None:
            _con = sqlite3.connect(_path, check_same_thread=False, timeout=30)
            _con.executescript("""
                create table if not exists dict(id integer primary key, word text, lang text, src text, body text);
                create index if not exists dict_w on dict(word, lang);
                create table if not exists rev(hi text, en text);
                create index if not exists rev_h on rev(hi);
                create table if not exists books(id integer primary key, key text unique, title text, src text, chunks integer);
                create table if not exists chunks(id integer primary key, book integer, sec text, text text);
                create table if not exists idx(term text, chunk integer);
                create index if not exists idx_t on idx(term);
                create index if not exists chunks_b on chunks(book);
                create table if not exists emails(addr text primary key, name text, n integer, first integer, last integer, folder text);
                create table if not exists meta(k text primary key, v text);
            """)
            _con.commit()
        return _con


def meta_get(k, default=""):
    with _LOCK:
        r = _db().execute("select v from meta where k=?", (k,)).fetchone()
        return r[0] if r else default


def meta_set(k, v):
    with _LOCK:
        _db().execute("insert or replace into meta(k,v) values(?,?)", (k, str(v)))
        _db().commit()


# ------------------------------------------------------------------ text helpers
def _norm(w):
    return (w or "").strip().lower().strip(" .,!?;:\"'()[]")


def terms(text):
    """Searchable words of a text: letters/digits (and _ . inside code names), no stop words."""
    out = []
    for w in re.findall(r"[a-z0-9_]+(?:\.[a-z0-9_]+)*|[ऀ-ॿഀ-ൿ]+", (text or "").lower()):
        if len(w) < 2 or w in _STOP:
            continue
        out.append(w)
        if "." in w:                       # os.path.join also matches "join", "path"
            out.extend(p for p in w.split(".") if len(p) > 1 and p not in _STOP)
    return out


def _stem(w):
    for suf, rep in (("ies", "y"), ("ing", ""), ("ed", ""), ("es", ""), ("s", ""), ("ly", "")):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            return w[:len(w) - len(suf)] + rep
    return w


def clean_md(text):
    """Plain text from markdown / rst / html-ish text (keeps code)."""
    t = text.replace("\r", "")
    t = re.sub(r"(?s)<!--.*?-->", " ", t)
    t = re.sub(r"(?m)^---\n.*?\n---\n", "", t, count=1, flags=re.S)           # front matter
    t = re.sub(r"\{[:#][^}\n]*\}", "", t)                                      # {style="note"} {id="x"}
    t = re.sub(r"(?s)<(script|style)\b.*?</\1>", " ", t, flags=re.I)
    t = re.sub(r"<br\s*/?>|</p>|</div>|</h\d>|</li>|</tr>", "\n", t, flags=re.I)
    t = re.sub(r"<[^>]+>", " ", t)
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", t)
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"(?m)^\s*```\w*\s*$", "", t)
    t = re.sub(r"(?m)^#{1,6}\s*", "", t)
    t = t.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"').replace("&#39;", "'")
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def _chunks(text, size=700):
    """Paragraph groups of about [size] characters."""
    out, cur = [], ""
    for para in re.split(r"\n\s*\n", text):
        para = para.strip()
        if not para:
            continue
        while len(para) > size * 2:                      # a giant paragraph (code listing): cut at a line break
            cut = para.rfind("\n", 0, size * 2)
            cut = cut if cut > size // 2 else size * 2
            if cur:
                out.append(cur); cur = ""
            out.append(para[:cut].strip())
            para = para[cut:].strip()
        if cur and len(cur) + len(para) > size:
            out.append(cur); cur = ""
        cur = (cur + "\n\n" + para) if cur else para
    if cur:
        out.append(cur)
    return [c for c in out if len(c) > 20]


# ------------------------------------------------------------------ dictionaries
def clear_dict(lang, src):
    with _LOCK:
        d = _db()
        d.execute("delete from dict where lang=? and src=?", (lang, src))
        if lang == "hi":
            d.execute("delete from rev")
        d.commit()


def add_dict_entries(lang, src, rows):
    """rows: iterable of (word, body). Replaces earlier entries of the same language and source."""
    with _LOCK:
        d = _db()
        d.execute("delete from dict where lang=? and src=?", (lang, src))
        d.executemany("insert into dict(word,lang,src,body) values(?,?,?,?)",
                      ((_norm(w), lang, src, b.strip()[:3000]) for w, b in rows if w and b and _norm(w)))
        d.commit()
        return d.execute("select count(*) from dict where lang=? and src=?", (lang, src)).fetchone()[0]


def import_wordset(blobs):
    """blobs: iterable of bytes of Wordset JSON files ({word: {meanings: [{def, speech_part, example}]}})."""
    def rows():
        for blob in blobs:
            try:
                data = json.loads(blob.decode("utf-8") if isinstance(blob, (bytes, bytearray)) else blob)
            except Exception:
                continue
            for word, ent in data.items():
                lines = []
                for m in (ent.get("meanings") or [])[:8]:
                    d = (m.get("def") or "").strip()
                    if not d:
                        continue
                    pos = (m.get("speech_part") or "").strip()
                    ex = (m.get("example") or "").strip()
                    lines.append(("(%s) " % pos if pos else "") + d + (' e.g. "%s"' % ex if ex else ""))
                if lines:
                    yield word, "\n".join(lines)
    return add_dict_entries("en", "wordset", rows())


def import_webster(blob):
    data = json.loads(blob.decode("utf-8") if isinstance(blob, (bytes, bytearray)) else blob)
    return add_dict_entries("en", "webster", ((w, d) for w, d in data.items() if isinstance(d, str)))


def _b64num(s):
    n = 0
    for ch in s:
        n = n * 64 + "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/".index(ch)
    return n


def import_dictd(index_text, dict_bytes, lang="hi", src="freedict-eng-hin"):
    """A dictd dictionary: .index (word, base64 offset, base64 length) and the (already unzipped) .dict bytes."""
    rows = []
    for line in index_text.splitlines():
        p = line.split("\t")
        if len(p) < 3 or p[0].startswith("00-database") or p[0].startswith("00database"):
            continue
        try:
            off, ln = _b64num(p[1]), _b64num(p[2])
            body = dict_bytes[off:off + ln].decode("utf-8", "replace").strip()
        except Exception:
            continue
        lines = [x.strip() for x in body.splitlines()]
        if lines and lines[0].lower() == p[0].lower():
            lines = lines[1:]
        body = "\n".join(x for x in lines if x)
        if body:
            rows.append((p[0], body))
    n = add_dict_entries(lang, src, rows)
    if lang == "hi":
        with _LOCK:
            d = _db()
            d.execute("delete from rev")
            rev = []
            for en, body in rows:
                for piece in re.split(r"[,;\n/]", body):
                    piece = re.sub(r"[\(\[].*?[\)\]]|\d+\.?", "", piece).strip(" .")
                    if piece and _DEVA.search(piece) and len(piece) < 40:
                        rev.append((piece, en.lower()))
            d.executemany("insert into rev(hi,en) values(?,?)", rev)
            d.commit()
    return n


def import_dictd_tar(tar_bytes, lang="hi", src="freedict-eng-hin"):
    """A FreeDict .dictd.tar.xz / .tar.bz2 / .tar.gz as downloaded."""
    tf = tarfile.open(fileobj=io.BytesIO(tar_bytes), mode="r:*")
    idx = dic = None
    for m in tf.getmembers():
        if m.name.endswith(".index"):
            idx = tf.extractfile(m).read().decode("utf-8", "replace")
        elif m.name.endswith(".dict.dz") or m.name.endswith(".dict"):
            raw = tf.extractfile(m).read()
            dic = gzip.decompress(raw) if m.name.endswith(".dz") else raw
    if idx is None or dic is None:
        raise ValueError("the dictionary file has no .index/.dict inside")
    return import_dictd(idx, dic, lang, src)


def define(word, lang="en"):
    """[(source, text)] for a word, trying simple endings (dogs -> dog, running -> runn/run)."""
    w = _norm(word)
    if not w:
        return []
    cands = [w]
    s = _stem(w)
    if s != w:
        cands += [s, s + "e"]
        if len(s) > 3 and s[-1] == s[-2]:
            cands.append(s[:-1])
    with _LOCK:
        for c in cands:
            rows = _db().execute("select src, body from dict where word=? and lang=? order by id", (c, lang)).fetchall()
            if rows:
                return rows
    return []


def hindi_for(word):
    return define(word, "hi")


def from_hindi(word):
    """English words whose Hindi translation contains this Hindi word."""
    w = (word or "").strip()
    with _LOCK:
        rows = _db().execute("select en from rev where hi=? limit 8", (w,)).fetchall()
        if not rows:
            rows = _db().execute("select en from rev where hi like ? limit 8", (w + "%",)).fetchall()
    seen, out = set(), []
    for (en,) in rows:
        if en not in seen:
            seen.add(en); out.append(en)
    return out


# ------------------------------------------------------------------ books
def add_book(key, title, sections, src="", replace=True):
    """sections: iterable of (section name, text). Returns the number of searchable chunks."""
    with _LOCK:
        d = _db()
        old = d.execute("select id from books where key=?", (key,)).fetchone()
        if old:
            if not replace:
                return 0
            d.execute("delete from idx where chunk in (select id from chunks where book=?)", (old[0],))
            d.execute("delete from chunks where book=?", (old[0],))
            d.execute("delete from books where id=?", (old[0],))
        cur = d.execute("insert into books(key,title,src,chunks) values(?,?,?,0)", (key, title, src))
        bid = cur.lastrowid
        n = 0
        for sec, text in sections:
            for ch in _chunks(text):
                cid = d.execute("insert into chunks(book,sec,text) values(?,?,?)", (bid, sec, ch)).lastrowid
                ts = set(terms(ch)) | set(terms(sec))
                d.executemany("insert into idx(term,chunk) values(?,?)", ((t, cid) for t in ts))
                n += 1
        d.execute("update books set chunks=? where id=?", (n, bid))
        d.commit()
        return n


def import_file(name, data, replace=True):
    """Add the user's own file as a book. Returns (title, chunks) or raises ValueError with a plain message."""
    base = re.sub(r"\.[A-Za-z0-9]+$", "", name.rsplit("/", 1)[-1]).strip() or "book"
    ext = name.lower().rsplit(".", 1)[-1] if "." in name else "txt"
    key = "user:" + base.lower()

    def dec(b):
        for enc in ("utf-8", "utf-16", "latin-1"):
            try:
                return b.decode(enc)
            except Exception:
                pass
        return b.decode("utf-8", "replace")

    secs = []
    if ext in ("txt", "md", "markdown", "rst", "py", "kt", "java", "js", "c", "cpp", "h", "json", "csv", "log", "html", "htm", "xml"):
        text = dec(data)
        secs = [(base, clean_md(text) if ext in ("html", "htm", "xml", "md", "markdown") else text)]
    elif ext == "epub":
        z = zipfile.ZipFile(io.BytesIO(data))
        for n in sorted(z.namelist()):
            if n.lower().endswith((".xhtml", ".html", ".htm")):
                secs.append((n.rsplit("/", 1)[-1], clean_md(dec(z.read(n)))))
    elif ext == "zip":
        z = zipfile.ZipFile(io.BytesIO(data))
        for n in sorted(z.namelist()):
            if n.endswith("/") or not n.lower().endswith((".txt", ".md", ".rst", ".html", ".htm", ".py", ".kt")):
                continue
            t = dec(z.read(n))
            secs.append((n, clean_md(t) if n.lower().endswith((".md", ".html", ".htm")) else t))
    elif ext == "pdf":
        try:
            import pypdf                                  # only if the app happens to have it
            r = pypdf.PdfReader(io.BytesIO(data))
            secs = [("page %d" % (i + 1), p.extract_text() or "") for i, p in enumerate(r.pages)]
        except ImportError:
            raise ValueError("PDF files need to be converted to text or epub first, I can't read them directly.")
    else:
        raise ValueError("I can read txt, md, html, epub and zip files.")
    n = add_book(key, base, secs, "your file", replace)
    if n == 0:
        raise ValueError("I found no readable text in that file.")
    return base, n


def remove_book(name):
    n = _norm(name)
    with _LOCK:
        d = _db()
        r = d.execute("select id,title from books where lower(title)=? or key=? or key=?", (n, n, "user:" + n)).fetchone()
        if not r:
            return ""
        d.execute("delete from idx where chunk in (select id from chunks where book=?)", (r[0],))
        d.execute("delete from chunks where book=?", (r[0],))
        d.execute("delete from books where id=?", (r[0],))
        d.commit()
        return r[1]


def search(query, limit=3, book=None):
    """Best matching chunks: [{title, sec, text, hit, of}] ranked by how many of the question's words they contain."""
    ts = []
    for t in terms(query):
        if t not in ts:
            ts.append(t)
    if not ts:
        return []
    with _LOCK:
        d = _db()
        if not d.execute("select 1 from books limit 1").fetchone():
            return []
        total = d.execute("select count(*) from chunks").fetchone()[0] or 1
        score, hits = {}, {}
        for t in ts[:12]:
            variants = {t, _stem(t)}
            rows = set()
            for v in variants:
                rows.update(r[0] for r in d.execute("select chunk from idx where term=? limit 40000", (v,)))
            if not rows or (total >= 50 and len(rows) > total * 0.6):         # unknown or in almost every chunk: no information
                continue
            w = math.log(1 + total / len(rows))
            for c in rows:
                score[c] = score.get(c, 0.0) + w
                hits[c] = hits.get(c, 0) + 1
        if not score:
            return []
        if book:
            allowed = {r[0] for r in d.execute("select c.id from chunks c join books b on b.id=c.book where lower(b.title) like ? or b.key=?",
                                                ("%" + _norm(book) + "%", _norm(book)))}
            score = {c: s for c, s in score.items() if c in allowed}
        best = sorted(score, key=lambda c: (hits[c], score[c]), reverse=True)[:limit]
        out = []
        for c in best:
            r = d.execute("select b.title, c.sec, c.text from chunks c join books b on b.id=c.book where c.id=?", (c,)).fetchone()
            if r:
                out.append({"title": r[0], "sec": r[1], "text": r[2], "hit": hits[c], "of": len(ts)})
        return out


def _short(text, n=330):
    t = re.sub(r"\s+", " ", text).strip()
    if len(t) <= n:
        return t
    cut = max(t.rfind(". ", 0, n), t.rfind("; ", 0, n))
    return t[:cut + 1] if cut > n // 2 else t[:n].rsplit(" ", 1)[0] + "..."


def answer(question):
    """A reply from the books for a question, or None if the books do not clearly contain it."""
    res = search(question, 3)
    if not res:
        return None
    top = res[0]
    need = 2 if top["of"] >= 2 else 1
    if top["of"] >= 3:
        need = math.ceil(top["of"] * 0.6)
    if top["hit"] < need or top["of"] < 2:
        return None
    show = []
    for r in res:
        if r["hit"] >= need:
            show.append("From %s (%s):\n%s" % (r["title"], r["sec"], r["text"].strip()))
    return {"show": "\n\n".join(show), "say": "From my books, %s. %s" % (top["title"], _short(top["text"]))}


def format_define(word, lang="en"):
    rows = define(word, lang)
    if not rows:
        return None
    show = "\n\n".join(b for _, b in rows[:2])
    first = _short(rows[0][1].replace("\n", " "), 260)
    return {"show": "%s\n\n%s" % (word, show), "say": "%s. %s" % (word, re.sub(r"^\(\w+\)\s*", "", first))}


# ------------------------------------------------------------------ status
def counts():
    with _LOCK:
        d = _db()
        c = {"en": d.execute("select count(*) from dict where lang='en'").fetchone()[0],
             "hi": d.execute("select count(*) from dict where lang='hi'").fetchone()[0],
             "books": [r[0] for r in d.execute("select title from books order by title")],
             "emails": d.execute("select count(*) from emails").fetchone()[0]}
        c["chunks"] = d.execute("select count(*) from chunks").fetchone()[0]
        return c


def status_say():
    c = counts()
    parts = []
    parts.append("English dictionary with %d words" % c["en"] if c["en"] else "no English dictionary yet")
    parts.append("Hindi dictionary with %d words" % c["hi"] if c["hi"] else "no Hindi dictionary yet")
    parts.append("books: " + ", ".join(c["books"]) if c["books"] else "no books yet")
    if c["emails"]:
        parts.append("%d email addresses" % c["emails"])
    return "I have " + "; ".join(parts) + "."


def status_json():
    c = counts()
    c["job"] = dict(STATE)
    return json.dumps(c)


# ------------------------------------------------------------------ downloads
def _get(url, timeout=90):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _prog(phase, done=0, total=0):
    STATE.update(phase=phase, done=done, total=total)


def _dl_english():
    blobs, ok = [], 0
    names = [chr(c) for c in range(97, 123)] + ["misc"]
    for i, n in enumerate(names):
        _prog("English dictionary %s" % n, i, len(names))
        try:
            blobs.append(_get("https://raw.githubusercontent.com/wordset/wordset-dictionary/master/data/%s.json" % n))
            ok += 1
        except Exception:
            pass
    if ok >= 20:
        n = import_wordset(blobs)
        return True, "The English dictionary is ready with %d words." % n
    _prog("Webster's dictionary")
    n = import_webster(_get("https://raw.githubusercontent.com/matthewreagan/WebstersEnglishDictionary/master/dictionary.json", 180))
    return True, "The English dictionary is ready with %d words (the older Webster's)." % n


def _dl_webster():
    _prog("Webster's dictionary")
    n = import_webster(_get("https://raw.githubusercontent.com/matthewreagan/WebstersEnglishDictionary/master/dictionary.json", 180))
    return True, "Webster's dictionary added with %d words." % n


def freedict_url(db_json, pair="eng-hin"):
    """The dictd download link of a FreeDict dictionary from its API file."""
    data = json.loads(db_json.decode("utf-8") if isinstance(db_json, (bytes, bytearray)) else db_json)
    items = data if isinstance(data, list) else data.get("dictionaries", [])
    for it in items:
        if it.get("name") == pair:
            best = ""
            for rel in it.get("releases", []):
                if str(rel.get("platform", "")).lower() == "dictd":
                    best = rel.get("URL") or rel.get("url") or best
            return best
    return ""


def _dl_hindi():
    _prog("finding the Hindi dictionary")
    url = freedict_url(_get("https://freedict.org/freedict-database.json"), "eng-hin")
    if not url:
        return False, "I couldn't find the Hindi dictionary on freedict dot org."
    _prog("Hindi dictionary")
    try:
        n = import_dictd_tar(_get(url, 180), "hi", "freedict-eng-hin")
    except tarfile.ReadError:
        return False, "This phone's Python can't unpack that dictionary file."
    return True, "The Hindi dictionary is ready with %d words. It is a small free one, so some words will be missing." % n


def python_docs_url(html, base="https://docs.python.org/3.12/download.html"):
    m = re.search(r'href="([^"]*python-[\d.]+-docs-text\.zip)"', html)
    return urllib.parse.urljoin(base, m.group(1)) if m else ""


def _dl_python():
    _prog("finding the Python documentation")
    url = python_docs_url(_get("https://docs.python.org/3.12/download.html").decode("utf-8", "replace"))
    if not url:
        return False, "I couldn't find the Python documentation download."
    _prog("Python documentation")
    z = zipfile.ZipFile(io.BytesIO(_get(url, 240)))
    secs = []
    for n in sorted(z.namelist()):
        if n.endswith(".txt"):
            secs.append((re.sub(r"^[^/]+/", "", n)[:-4], z.read(n).decode("utf-8", "replace")))
    c = add_book("python", "Python documentation", secs, "docs.python.org")
    return True, "The Python documentation is in my library, %d parts." % c


def kotlin_paths(tree_json):
    data = json.loads(tree_json.decode("utf-8") if isinstance(tree_json, (bytes, bytearray)) else tree_json)
    return [t["path"] for t in data.get("tree", [])
            if t.get("type") == "blob" and re.fullmatch(r"docs/topics/[^/]+\.md", t.get("path", ""))]


def _dl_kotlin():
    _prog("finding the Kotlin documentation")
    paths = kotlin_paths(_get("https://api.github.com/repos/JetBrains/kotlin-web-site/git/trees/master?recursive=1"))
    if not paths:
        return False, "I couldn't list the Kotlin documentation."
    from concurrent.futures import ThreadPoolExecutor
    got = {}

    def one(p):
        try:
            got[p] = _get("https://raw.githubusercontent.com/JetBrains/kotlin-web-site/master/" + urllib.parse.quote(p), 60).decode("utf-8", "replace")
        except Exception:
            pass
        _prog("Kotlin documentation", len(got), len(paths))
    with ThreadPoolExecutor(6) as ex:
        list(ex.map(one, paths))
    if len(got) < len(paths) // 2:
        return False, "Too many Kotlin pages failed to download. Try again later."
    secs = [(p.rsplit("/", 1)[-1][:-3], clean_md(t)) for p, t in sorted(got.items())]
    c = add_book("kotlin", "Kotlin documentation", secs, "kotlinlang.org docs (Apache 2.0)")
    return True, "The Kotlin documentation is in my library, %d parts." % c


CATALOG = {
    "english": ("English dictionary", _dl_english),
    "webster": ("Webster's dictionary", _dl_webster),
    "hindi": ("Hindi dictionary", _dl_hindi),
    "python": ("Python documentation", _dl_python),
    "kotlin": ("Kotlin documentation", _dl_kotlin),
}
ALL = ("english", "hindi", "python", "kotlin")


def download(key):
    """Download and add one item (or 'all'). Blocks; the app runs it on a thread and reads status_json(). Returns the spoken result."""
    keys = list(ALL) if key == "all" else [key]
    if any(k not in CATALOG for k in keys):
        return "I don't have a download called %s." % key
    msgs = []
    for k in keys:
        STATE.update(job=k, error="")
        try:
            ok, say = CATALOG[k][1]()
        except Exception as e:                              # no network, blocked host, bad file...
            ok, say = False, "I couldn't get the %s: %s" % (CATALOG[k][0], str(e)[:90] or e.__class__.__name__)
            STATE["error"] = say
        msgs.append(say)
    STATE.update(job="", phase="", done=0, total=0)
    return " ".join(msgs)


# ------------------------------------------------------------------ voice commands
_W = r"([A-Za-zऀ-ॿ'\- ]{1,40}?)"
_DEF = re.compile(r"(?i)^\s*(?:(?:what(?:'s| is| are)\s+the\s+)?meaning\s+of|define|definition\s+of|dictionary\s+(?:for|of)?|look\s*up|"
                  r"what\s+does)\s+(?:the\s+word\s+)?" + _W + r"(?:\s+mean)?\s*\??\s*$")
_HI = re.compile(r"(?i)^\s*(?:(?:how\s+(?:do|can)\s+(?:you|i)\s+say|what(?:'s| is)(?:\s+the)?|translate|say)\s+)?" + _W +
                 r"\s+(?:in|to|into)\s+hindi\s*\??\s*$|^\s*hindi\s+(?:for|of|word\s+for)\s+" + _W + r"\s*\??\s*$")
_EN = re.compile(r"(?i)^\s*(?:what(?:'s| is)\s+)?(?:the\s+)?(?:english\s+(?:for|of|word\s+for)\s+|" + r")([ऀ-ॿ ]{1,40})(?:\s+in\s+english)?\s*\??\s*$")
_SEARCH = re.compile(r"(?i)^\s*(?:search|look|find|check)\s+(?:in\s+)?(?:my\s+|the\s+)?(?:books?|library)\s+(?:for\s+|about\s+)?(?P<q>.+?)\s*$|"
                     r"^\s*(?:what\s+do\s+my\s+books\s+(?:say|tell)\s+about|according\s+to\s+my\s+books,?)\s+(?P<q2>.+?)\s*$")
_STATUS = re.compile(r"(?i)^\s*(?:library\s+status|what\s+(?:books|dictionaries)\s+do\s+you\s+have|show\s+(?:my\s+)?library|which\s+books\s+do\s+you\s+have)\s*$")
_DL = re.compile(r"(?i)^\s*(?:download|get|add|install|load|upload)\s+(?:the\s+|my\s+)?(?:(?P<a>english|hindi|webster'?s?|python|kotlin)\s+(?:dictionary|book|books|docs|documentation|reference)?|"
                 r"(?P<b>all\s+(?:the\s+)?(?:dictionaries|books|library)|everything|library))\s*$")
_ADDFILE = re.compile(r"(?i)^\s*(?:add|import|upload)\s+(?:a\s+|my\s+)?(?:book|file|text|document)s?(?:\s+to\s+(?:the\s+|my\s+)?library)?\s*$")
_REMOVE = re.compile(r"(?i)^\s*(?:remove|delete)\s+(?:the\s+)?book\s+(?P<n>.+?)\s*$")


def parse(raw):
    """None, or {say, show?, question?, job?, pick?}. 'job' = a download key for the app to run on a thread; 'pick' = open the file picker."""
    t = (raw or "").strip()
    if not t:
        return None
    m = _DL.match(t)
    if m:
        a = (m.group("a") or "").lower().rstrip("'s")
        key = "all" if m.group("b") else ("webster" if a.startswith("webster") else a)
        return {"job": key, "say": "Starting the download. I'll tell you when it's ready."}
    if _ADDFILE.match(t):
        return {"pick": True, "say": "Pick the file to add."}
    if _STATUS.match(t):
        return {"say": status_say()}
    m = _REMOVE.match(t)
    if m:
        n = remove_book(m.group("n"))
        return {"say": "Removed %s." % n if n else "I don't have a book called %s." % m.group("n")}
    m = _SEARCH.match(t)
    if m:
        q = m.group("q") or m.group("q2")
        res = search(q, 3)
        if not res:
            return {"say": "I found nothing about that in my books."}
        show = "\n\n".join("From %s (%s):\n%s" % (r["title"], r["sec"], r["text"].strip()) for r in res)
        return {"question": q, "show": show, "say": "From my books, %s. %s" % (res[0]["title"], _short(res[0]["text"]))}
    m = _HI.match(t)
    if m:
        w = (m.group(1) or m.group(2) or "").strip()
        rows = hindi_for(w) if w else []
        if rows:
            body = rows[0][1]
            first = ", ".join(x.strip() for x in re.split(r"[\n;]", body) if x.strip())[:240]
            return {"question": "%s in Hindi" % w, "show": "%s → Hindi\n\n%s" % (w, body), "say": "%s in Hindi: %s." % (w, first)}
        if counts()["hi"] == 0:
            return {"say": "I don't have the Hindi dictionary yet. Say: download Hindi dictionary."}
        return None                                          # let the normal route (translator / AI) take it
    m = _EN.match(t)
    if m and _DEVA.search(m.group(1)):
        w = m.group(1).strip()
        en = from_hindi(w)
        if en:
            return {"question": w, "show": "%s → English\n\n%s" % (w, ", ".join(en)), "say": "%s means %s." % (w, ", ".join(en[:4]))}
        return None
    m = _DEF.match(t)
    if m:
        w = m.group(1).strip()
        if _DEVA.search(w):
            en = from_hindi(w)
            if en:
                return {"question": w, "show": "%s → English\n\n%s" % (w, ", ".join(en)), "say": "%s means %s." % (w, ", ".join(en[:4]))}
            return None
        if counts()["en"] == 0:
            return None                                       # no dictionary yet: let the AI answer
        f = format_define(w, "en")
        if f:
            return {"question": "Meaning of %s" % w, "show": f["show"], "say": f["say"]}
    return None
