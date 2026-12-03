"""Finds every email address in your Gmail and keeps them in Jerry's library file on the phone.

How: Gmail's IMAP door (imap.gmail.com) with your address and an *app password* (Google account -> Security -> 2-Step Verification ->
App passwords). Only the message headers (From, To, Cc, Bcc, Reply-To, Date) are read, never message bodies, and nothing is changed
in the mailbox. The app password is typed in Jerry's settings and stays only on this phone. The scan remembers where it stopped, so
the next scan only reads new mail, and a scan that is cut off carries on from the last batch.
"""
import email.header
import email.utils
import imaplib
import json
import re
import time

import library

HOST = "imap.gmail.com"
BATCH = 200
_ADDR = re.compile(r"^[A-Za-z0-9._%+\-']+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)+$")
HEADERS = "(FROM TO CC BCC REPLY-TO DATE)"


def _decode(s):
    try:
        out = ""
        for part, enc in email.header.decode_header(s):
            out += part.decode(enc or "utf-8", "replace") if isinstance(part, bytes) else part
        return out.strip()
    except Exception:
        return (s or "").strip()


def addresses_in(header_blob):
    """[(address, name, epoch)] from the raw header text of one message."""
    msg = email.message_from_bytes(header_blob if isinstance(header_blob, bytes) else header_blob.encode("utf-8", "replace"))
    when = 0
    try:
        when = int(email.utils.parsedate_to_datetime(msg.get("Date", "")).timestamp())
    except Exception:
        when = 0
    pairs = email.utils.getaddresses([_decode(h) for k in ("From", "To", "Cc", "Bcc", "Reply-To") for h in msg.get_all(k, [])])
    out, seen = [], set()
    for name, addr in pairs:
        a = (addr or "").strip().lower()
        if a and _ADDR.match(a) and a not in seen:
            seen.add(a)
            out.append((a, _decode(name)[:80], when))
    return out


def save(rows, folder="", now=None):
    """rows: [(address, name, epoch)] -> inserted/updated in the library. Returns the number of NEW addresses."""
    new = 0
    now = int(now or time.time())
    with library._LOCK:
        d = library._db()
        for addr, name, when in rows:
            when = when or now
            cur = d.execute("select name, n, first, last from emails where addr=?", (addr,)).fetchone()
            if cur is None:
                d.execute("insert into emails(addr,name,n,first,last,folder) values(?,?,?,?,?,?)", (addr, name, 1, when, when, folder))
                new += 1
            else:
                nm = cur[0] or name
                d.execute("update emails set name=?, n=n+1, first=min(first,?), last=max(last,?) where addr=?", (nm, when, when, addr))
        d.commit()
    return new


def _all_mail_folder(m):
    try:
        typ, data = m.list()
        for line in data or []:
            s = line.decode("utf-8", "replace") if isinstance(line, bytes) else str(line)
            if "\\All" in s:
                mm = re.search(r'"([^"]+)"\s*$', s) or re.search(r"\s(\S+)\s*$", s)
                if mm:
                    return mm.group(1)
    except Exception:
        pass
    return "INBOX"


def _fetch_headers(m, uids):
    """{uid: header bytes} for a batch of UIDs."""
    typ, data = m.uid("FETCH", ",".join(uids), "(UID BODY.PEEK[HEADER.FIELDS %s])" % HEADERS)
    out = {}
    if typ != "OK":
        return out
    for item in data or []:
        if isinstance(item, tuple) and len(item) >= 2:
            mm = re.search(rb"UID (\d+)", item[0])
            if mm:
                out[mm.group(1).decode()] = item[1]
    return out


def scan(user, password, limit=0, imap_factory=None, now=None):
    """Read new mail headers and store the addresses. Returns what Jerry says. [limit] = max messages this run (0 = all)."""
    user = (user or "").strip()
    password = re.sub(r"\s+", "", password or "")
    if not user or not password:
        return "Put your Gmail address and an app password in Jerry's settings first."
    library.STATE.update(job="gmail", phase="connecting to Gmail", done=0, total=0, error="")
    try:
        m = (imap_factory or (lambda: imaplib.IMAP4_SSL(HOST, 993, timeout=60)))()
        try:
            m.login(user, password)
        except imaplib.IMAP4.error:
            return "Gmail refused the login. Use an app password (needs 2-step verification), not your normal password, and check that IMAP is on in Gmail settings."
        folder = _all_mail_folder(m)
        typ, _ = m.select('"%s"' % folder, readonly=True)
        if typ != "OK":
            folder = "INBOX"
            m.select("INBOX", readonly=True)
        status, validity = m.response("UIDVALIDITY")
        v = (validity[0].decode() if validity and validity[0] else "")
        key = "gm_last:%s:%s:%s" % (user.lower(), folder, v)
        last = int(library.meta_get(key, "0") or 0)
        typ, data = m.uid("SEARCH", None, "UID %d:*" % (last + 1) if last else "ALL")
        uids = [u for u in (data[0].split() if data and data[0] else [])]
        uids = [u.decode() for u in uids if int(u) > last]
        if limit:
            uids = uids[:limit]
        total, seen_new, read = len(uids), 0, 0
        library.STATE.update(phase="reading Gmail headers", done=0, total=total)
        for i in range(0, total, BATCH):
            batch = uids[i:i + BATCH]
            got = _fetch_headers(m, batch)
            rows = []
            for u in batch:
                if u in got:
                    rows.extend(addresses_in(got[u]))
            seen_new += save(rows, folder, now)
            read += len(batch)
            library.meta_set(key, batch[-1])                # resume point: this batch is done
            library.STATE.update(done=read)
        try:
            m.logout()
        except Exception:
            pass
        n = library.counts()["emails"]
        library.STATE.update(job="", phase="", done=0, total=0)
        if total == 0:
            return "No new mail since the last scan. I have %d email addresses saved." % n
        return "Scanned %d emails. %d new addresses, %d saved in all." % (read, seen_new, n)
    except Exception as e:
        msg = "I couldn't scan Gmail: %s" % (str(e)[:90] or e.__class__.__name__)
        library.STATE.update(job="", phase="", done=0, total=0, error=msg)
        return msg


def rescan_reset(user=""):
    with library._LOCK:
        d = library._db()
        d.execute("delete from meta where k like 'gm_last:%'")
        d.commit()


def find(query, limit=15):
    q = (query or "").strip().lower()
    if not q:
        return []
    with library._LOCK:
        return library._db().execute(
            "select addr, name, n from emails where lower(addr) like ? or lower(name) like ? order by n desc limit ?",
            ("%" + q + "%", "%" + q + "%", limit)).fetchall()


def all_rows(limit=500):
    with library._LOCK:
        return library._db().execute("select addr, name, n from emails order by n desc, addr limit ?", (limit,)).fetchall()


def export_csv():
    import csv
    import io
    b = io.StringIO()
    w = csv.writer(b)
    w.writerow(["address", "name", "messages"])
    with library._LOCK:
        for r in library._db().execute("select addr, name, n from emails order by addr"):
            w.writerow(r)
    return b.getvalue()


def state_json():
    c = library.counts()
    return json.dumps({"emails": c["emails"], "job": dict(library.STATE)})


_SCAN = re.compile(r"(?i)^\s*(?:scan|read|go\s+through|collect|save|find|get)\s+(?:all\s+)?(?:my\s+)?(?:gmail|g\s*mail|mail|emails?|inbox)"
                   r"(?:\s+(?:and\s+)?(?:save|collect|get|find)?\s*(?:all\s+)?(?:the\s+)?(?:email\s+|gmail\s+|e-?mail\s+)?(?:addresses|ids|contacts))?\s*$|"
                   r"^\s*(?:scan|save|collect|get)\s+(?:all\s+)?(?:my\s+)?(?:gmail\s+|email\s+|e-?mail\s+)(?:addresses|ids)\s*$|"
                   r"^\s*scan\s+gmail\s+(?:for\s+)?(?:email\s+)?addresses\s*$")
_COUNT = re.compile(r"(?i)^\s*how\s+many\s+(?:gmail\s+|email\s+|e-?mail\s+)(?:addresses|ids)(?:\s+(?:do\s+you\s+have|have\s+you\s+(?:saved|found)|saved|are\s+saved))?\s*\??\s*$")
_FIND = re.compile(r"(?i)^\s*(?:(?:what(?:'s| is)\s+)?(?:the\s+)?(?:gmail|email|e-?mail)\s+(?:address|id)\s+(?:of|for)|find\s+(?:the\s+)?(?:gmail|email|e-?mail)\s+(?:address\s+)?(?:of|for)|"
                   r"who\s+(?:has|is)\s+(?:the\s+)?(?:email|gmail)\s+address)\s+(?P<q>.+?)\s*\??\s*$")
_LIST = re.compile(r"(?i)^\s*(?:list|show|read)\s+(?:all\s+)?(?:my\s+|the\s+)?(?:saved\s+)?(?:gmail|email|e-?mail)\s+(?:addresses|ids)\s*$")


def parse(raw):
    """None or {say, show?, question?, job?}"""
    t = (raw or "").strip()
    if not t:
        return None
    if _SCAN.match(t):
        return {"job": "scan", "say": "Scanning your Gmail headers. I'll tell you when it's done."}
    if _COUNT.match(t):
        n = library.counts()["emails"]
        return {"say": "I have %d email addresses saved." % n if n else "I haven't saved any email addresses yet. Say: scan my Gmail."}
    m = _LIST.match(t)
    if m:
        rows = all_rows(60)
        if not rows:
            return {"say": "I haven't saved any email addresses yet. Say: scan my Gmail."}
        return {"question": "Saved email addresses", "show": "\n".join("%s%s" % (a, " (%s)" % n if n else "") for a, n, _ in rows),
                "say": "Here are your most used addresses, %d in all." % library.counts()["emails"]}
    m = _FIND.match(t)
    if m:
        q = m.group("q")
        rows = find(q, 10)
        if not rows:
            return {"say": "I found no saved address for %s." % q}
        show = "\n".join("%s%s" % (a, " (%s)" % n if n else "") for a, n, _ in rows)
        return {"question": "Email address of %s" % q, "show": show, "say": "%s." % rows[0][0].replace("@", " at ").replace(".", " dot ")}
    return None
