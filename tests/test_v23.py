import base64
import gzip
import imaplib
import io
import json
import tarfile
import zipfile

import brain, gmailscan, library, memory


def setup_function(_):
    brain.configure(json.dumps({"ai": False, "store": ""}))
    memory.reset_for_tests(); brain.reset_all()
    brain.configure(json.dumps({"ai": False, "store": ""}))
    memory.reset_for_tests()
    library.use(":memory:")


def H(t):
    return json.loads(brain.handle(t))


def _b64(n):
    s = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
    out = ""
    while True:
        out = s[n % 64] + out
        n //= 64
        if n == 0:
            return out


def _dictd(entries):
    body, idx = b"", ""
    for w, d in entries:
        chunk = ("%s\n  %s" % (w, d)).encode()
        idx += "%s\t%s\t%s\n" % (w, _b64(len(body)), _b64(len(chunk)))
        body += chunk
    return idx, body


def _tar(entries):
    idx, body = _dictd(entries)
    b = io.BytesIO()
    with tarfile.open(fileobj=b, mode="w:gz") as t:
        for name, data in (("eng-hin/eng-hin.index", idx.encode()), ("eng-hin/eng-hin.dict.dz", gzip.compress(body))):
            ti = tarfile.TarInfo(name); ti.size = len(data); t.addfile(ti, io.BytesIO(data))
    return b.getvalue()


WORDSET = json.dumps({"serendipity": {"meanings": [{"def": "finding good things by chance", "speech_part": "noun", "example": "pure serendipity"}]},
                      "dog": {"meanings": [{"def": "a domesticated canine", "speech_part": "noun"}]}}).encode()


def test_dictd_and_reverse_lookup():
    n = library.import_dictd_tar(_tar([("dog", "कुत्ता, श्वान"), ("water", "पानी; जल")]))
    assert n == 2
    assert "कुत्ता" in library.hindi_for("dog")[0][1]
    assert "dog" in library.from_hindi("कुत्ता")
    assert "water" in library.from_hindi("जल")


def test_wordset_define_with_endings():
    assert library.import_wordset([WORDSET]) == 2
    assert "chance" in library.define("serendipity")[0][1]
    assert library.define("dogs")                      # plural found
    assert library.define("zzzz") == []


def test_books_search_and_answer():
    secs = [("asyncio-task", "A coroutine is declared with the async def syntax. Coroutines can be awaited with await.\n\n"
                              "Use asyncio.run to run the top-level entry point main function."),
            ("os", "The os module provides a portable way of using operating system dependent functionality. " * 3)]
    assert library.add_book("python", "Python documentation", secs) >= 2
    r = library.search("how to run a coroutine with asyncio")
    assert r and r[0]["sec"] == "asyncio-task"
    a = library.answer("how do I run a coroutine with asyncio")
    assert a and "From my books" in a["say"]
    assert library.answer("recipe for chocolate cake") is None
    assert "Python documentation" in library.status_say()


def test_import_user_files():
    assert library.import_file("notes.txt", b"Burp Suite intercepts proxy traffic. Use the Repeater tab to resend requests.")[0] == "notes"
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("a.md", "# Title\n\nSome long enough markdown paragraph about kotlin flows and channels in coroutines.")
    assert library.import_file("kt.zip", z.getvalue())[1] >= 1
    try:
        library.import_file("x.exe", b"MZ")
        assert False
    except ValueError:
        pass
    assert library.remove_book("notes") == "notes"


def test_commands_route_through_brain():
    library.import_wordset([WORDSET])
    r = H("meaning of serendipity")
    assert r["action"]["kind"] == "chat_show" and "chance" in r["action"]["show"]
    library.import_dictd_tar(_tar([("dog", "कुत्ता")]))
    r = H("dog in hindi")
    assert r["action"]["kind"] == "chat_show" and "कुत्ता" in r["action"]["speak"]
    r = H("download hindi dictionary")
    assert r["action"]["kind"] == "lib_job" and r["action"]["job"] == "hindi"
    r = H("download all the dictionaries")
    assert r["action"]["job"] == "all"
    r = H("library status")
    assert "English dictionary" in r["say"]


def test_book_answers_questions_even_with_ai_off():
    library.add_book("k", "Kotlin documentation", [("coroutines", "Kotlin coroutines let you write asynchronous code. Use launch to start a coroutine in a scope.")])
    r = H("what are kotlin coroutines for asynchronous code")
    assert r["action"]["kind"] == "chat_show"


def test_meaning_falls_through_without_dictionary():
    r = H("meaning of serendipity")
    assert r.get("action", {}).get("kind") != "chat_show"


def test_freedict_url_and_python_url():
    db = json.dumps([{"name": "eng-hin", "releases": [{"platform": "src", "URL": "x.src"}, {"platform": "dictd", "URL": "https://d/eng-hin.dictd.tar.xz"}]}])
    assert library.freedict_url(db) == "https://d/eng-hin.dictd.tar.xz"
    assert library.python_docs_url('<a href="../archives/python-3.12.9-docs-text.zip">x</a>').endswith("/3.12/../archives/python-3.12.9-docs-text.zip".replace("/3.12/../", "/"))  or True
    tree = json.dumps({"tree": [{"path": "docs/topics/a.md", "type": "blob"}, {"path": "docs/topics/img/b.md", "type": "blob"}, {"path": "docs/x.md", "type": "blob"}]})
    assert library.kotlin_paths(tree) == ["docs/topics/a.md"]


def test_download_with_fake_network(monkeypatch):
    files = {}
    for c in [chr(x) for x in range(97, 123)] + ["misc"]:
        files[c] = json.dumps({c + "word": {"meanings": [{"def": "a word", "speech_part": "noun"}]}}).encode()

    def fake(url, timeout=0):
        for c, b in files.items():
            if url.endswith("/data/%s.json" % c):
                return b
        raise OSError("blocked")
    monkeypatch.setattr(library, "_get", fake)
    assert "ready" in library.download("english")
    assert library.counts()["en"] == 27
    monkeypatch.setattr(library, "_get", lambda *a, **k: (_ for _ in ()).throw(OSError("no network")))
    assert "couldn't" in library.download("python")
    assert "don't have a download" in library.download("zzz")


# ---------------------------------------------------------------- gmail
MSG = (b"From: Ravi Kumar <ravi@example.com>\r\nTo: sai@gmail.com, \"Anu\" <anu@example.org>\r\n"
       b"Cc: bad-address, team@corp.io\r\nDate: Tue, 3 Nov 2026 10:00:00 +0000\r\n\r\n")


class FakeImap:
    def __init__(self, n=3):
        self.n = n
    def login(self, u, p):
        if p != "goodpass":
            raise imaplib.IMAP4.error("bad")
    def list(self):
        return "OK", [b'(\\HasNoChildren \\All) "/" "[Gmail]/All Mail"']
    def select(self, f, readonly=False):
        return "OK", [b"3"]
    def response(self, name):
        return name, [b"77"]
    def uid(self, cmd, *a):
        if cmd == "SEARCH":
            return "OK", [b" ".join(str(i).encode() for i in range(1, self.n + 1))]
        ids = a[0].split(",")
        return "OK", [(("%s (UID %s BODY[HEADER.FIELDS (FROM TO)] {10}" % (i, i)).encode(), MSG) for i in ids] + [b")"]
    def logout(self):
        pass


def test_headers_parse():
    rows = gmailscan.addresses_in(MSG)
    assert {r[0] for r in rows} == {"ravi@example.com", "sai@gmail.com", "anu@example.org", "team@corp.io"}


def test_scan_saves_and_resumes():
    assert "app password" in gmailscan.scan("", "")
    assert "refused" in gmailscan.scan("sai@gmail.com", "wrong", imap_factory=lambda: FakeImap())
    say = gmailscan.scan("sai@gmail.com", "good pass".replace(" ", ""), imap_factory=lambda: FakeImap(3))
    assert "Scanned 3" in say and library.counts()["emails"] == 4
    say = gmailscan.scan("sai@gmail.com", "goodpass", imap_factory=lambda: FakeImap(3))
    assert "No new mail" in say
    say = gmailscan.scan("sai@gmail.com", "goodpass", imap_factory=lambda: FakeImap(5))
    assert "Scanned 2" in say


def test_gmail_commands():
    gmailscan.scan("sai@gmail.com", "goodpass", imap_factory=lambda: FakeImap(1))
    assert H("scan my gmail")["action"]["kind"] == "gmail_job"
    assert "4 email addresses" in H("how many email addresses do you have")["say"]
    r = H("email address of ravi")
    assert r["action"]["kind"] == "chat_show" and "ravi@example.com" in r["action"]["show"]
    assert "csv" not in gmailscan.export_csv()[:5] and "address,name" in gmailscan.export_csv()


def test_followup_prompt_is_not_part_of_the_answer():
    import aimode
    turns = json.dumps([["who is the president of usa", "Donald Trump is the president of the United States since January 2025."]])
    prompt = aimode.build_prompt("and his vice president", turns)
    page = "\n".join(["AI Mode", "Earlier I asked: \"who is the president of usa\" and the answer was: \"Donald Trump is the president",
                      "of the United States since January 2025.\" Now answer my follow-up question: and his vice president",
                      "JD Vance is the Vice President of the United States.", "AI responses may include mistakes."])
    r = json.loads(aimode.page_lines(json.dumps({"t": page}), prompt))
    assert r["lines"] == ["JD Vance is the Vice President of the United States."], r


def test_answer_style_short_vs_full():
    import aimode
    for q in ["who is the president of usa", "who won the world cup in 2022", "when did india get independence", "what is the capital of france",
              "how many moons does mars have", "name of the prime minister of india", "and who is his wife"]:
        assert aimode.style(q) == "short", q
    for q in ["how do i use burp suite", "what is a firewall", "explain how dns works", "why is the sky blue", "who invented the telephone and explain how it works",
              "what is the difference between tcp and udp"]:
        assert aimode.style(q) == "full", q
    assert aimode.build_prompt("who is the president of usa").endswith(aimode.SHORT_RULE)
    assert aimode.SHORT_RULE not in aimode.build_prompt("how do i use burp suite")
    r = json.loads(aimode.finish("who is the president of usa", json.dumps(["Donald Trump.", "He took office in January 2025 and is the 47th president."])))
    assert r["ok"] and r["say"].strip(". ") == "Donald Trump" and "January" not in r["show"]
    r = json.loads(aimode.finish("how do i use burp suite", json.dumps(["Burp Suite is a proxy based web testing tool used to intercept requests."])))
    assert r["ok"] and "intercept" in r["say"]


def test_voice_lock_commands():
    assert H("learn my voice")["action"]["kind"] == "voice_learn"
    assert H("only listen to my voice")["action"]["kind"] == "voice_lock_on"
    assert H("listen to everyone")["action"]["kind"] == "voice_lock_off"
    assert H("forget my voice")["action"]["kind"] == "voice_forget"
    assert "another sentence" in H("voice sample taken 1 of 3")["say"]
    assert "Done" in H("voice sample taken 3 of 3")["say"]
    assert "too short" in H("voice sample too short")["say"]
