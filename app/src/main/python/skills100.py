"""Skills pack 1 for Jerry: offline cyber / forensics reference, drills and mock interviews, small security tools,
and a job pipeline. Pure Python (standard library). Everything here is defensive or educational; command
builders carry an 'only on systems you are authorised to test' note."""
import base64
import binascii
import hashlib
import json
import math
import re
import secrets
import string
import time
import urllib.parse

_store = {}
_D = {"deck": None, "i": 0, "score": 0, "n": 0}
PROFILE = {"name": "Sai Jyothish M S", "degree": "M.Sc. Forensic Science (Cyber Forensics), NFSU Goa",
           "intern": "6-month Junior Digital Forensic Examiner internship at SysTools"}


def bind(store):
    global _store
    _store = store if store is not None else {}


def _s():
    for k, v in (("seen", []), ("pipeline", {}), ("shortlist", []), ("alerts", [])):
        _store.setdefault(k, v)
    return _store


def _save():
    try:
        import memory
        memory.save()
    except Exception:
        pass


# ----------------------------------------------------------------------------------------------- reference data
EVENTS = {
    "4624": "successful logon", "4625": "failed logon", "4634": "logoff", "4648": "logon using explicit credentials",
    "4672": "special privileges assigned to a new logon", "4688": "a new process was created",
    "4697": "a service was installed", "4698": "a scheduled task was created", "4720": "a user account was created",
    "4722": "a user account was enabled", "4724": "an attempt to reset an account password",
    "4732": "a member was added to a local group", "4768": "a Kerberos ticket granting ticket was requested",
    "4769": "a Kerberos service ticket was requested", "1102": "the audit log was cleared",
    "7045": "a new service was installed on the system", "4104": "PowerShell script block logging",
}

PORTS = {
    "20": "FTP data", "21": "FTP", "22": "SSH", "23": "Telnet", "25": "SMTP", "53": "DNS", "67": "DHCP server",
    "80": "HTTP", "88": "Kerberos", "110": "POP3", "123": "NTP", "135": "RPC", "137": "NetBIOS name",
    "139": "NetBIOS session", "143": "IMAP", "161": "SNMP", "389": "LDAP", "443": "HTTPS", "445": "SMB",
    "465": "SMTPS", "514": "Syslog", "587": "SMTP submission", "636": "LDAPS", "993": "IMAPS", "995": "POP3S",
    "1433": "Microsoft SQL Server", "1521": "Oracle database", "3306": "MySQL", "3389": "Remote Desktop",
    "5432": "PostgreSQL", "5900": "VNC", "8080": "alternate HTTP",
}

WIRESHARK = {
    "http": "http.request", "dns": "dns", "syn": "tcp.flags.syn==1 && tcp.flags.ack==0",
    "handshake": "tls.handshake", "sni": "tls.handshake.extensions_server_name", "retransmission": "tcp.analysis.retransmission",
    "ftp": "ftp.request.command == \"USER\" || ftp.request.command == \"PASS\"", "arp": "arp",
    "icmp": "icmp", "post": "http.request.method == \"POST\"", "ip": "ip.addr == 192.168.1.10", "port": "tcp.port == 443",
    "smb": "smb || smb2", "errors": "http.response.code >= 400",
}

VOLATILITY = ["windows.info", "windows.pslist", "windows.pstree", "windows.psscan", "windows.cmdline", "windows.netscan",
              "windows.malfind", "windows.dlllist", "windows.handles", "windows.filescan", "windows.registry.hivelist"]

REGEX = {
    "ip": r"\b(?:\d{1,3}\.){3}\d{1,3}\b", "email": r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
    "md5": r"\b[a-fA-F0-9]{32}\b", "sha1": r"\b[a-fA-F0-9]{40}\b", "sha256": r"\b[a-fA-F0-9]{64}\b",
    "url": r"https?://[^\s\"'<>]+", "domain": r"\b(?:[a-z0-9-]+\.)+[a-z]{2,}\b", "cve": r"CVE-\d{4}-\d{4,7}",
    "timestamp": r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}",
}

MITRE = {
    "T1059": "Command and Scripting Interpreter. Watch for PowerShell, cmd and bash with encoded or odd arguments.",
    "T1566": "Phishing. Detect with mail gateway logs, attachment sandboxing and user reports.",
    "T1078": "Valid Accounts. Look for impossible travel and logins at odd hours.",
    "T1110": "Brute Force. Many failed logons, event 4625, from one source.",
    "T1021": "Remote Services such as RDP and SMB. Check lateral movement logons, event 4624 type 3 and 10.",
    "T1053": "Scheduled Task or Job. Check event 4698 and new cron entries.",
    "T1055": "Process Injection. Memory forensics with malfind helps.",
    "T1003": "OS Credential Dumping. Watch for access to the LSASS process.",
    "T1486": "Data Encrypted for Impact, which means ransomware. Look for mass file renames and shadow copy deletion.",
    "T1070": "Indicator Removal, such as clearing logs. Event 1102 and timestomping.",
    "T1047": "Windows Management Instrumentation used for execution.",
    "T1105": "Ingress Tool Transfer, downloading tools onto a host.",
    "T1204": "User Execution. The victim opens a file or link.",
    "T1190": "Exploit Public-Facing Application.",
    "T1027": "Obfuscated Files or Information.",
}

MAGIC = {
    "ff d8 ff": "JPEG image", "89 50 4e 47": "PNG image", "47 49 46 38": "GIF image", "25 50 44 46": "PDF document",
    "50 4b 03 04": "ZIP archive, also APK, DOCX, XLSX and JAR", "52 61 72 21": "RAR archive", "4d 5a": "Windows executable (MZ header)",
    "7f 45 4c 46": "Linux ELF executable", "d0 cf 11 e0": "old Microsoft Office document", "1f 8b": "GZIP archive",
    "53 51 4c 69 74 65": "SQLite database", "49 44 33": "MP3 with ID3 tag", "37 7a bc af": "7-Zip archive",
}

LAB_IDEAS = [
    "Run DVWA locally and practise one SQL injection level, then write the fix.",
    "On PortSwigger Web Security Academy, finish one cross site scripting lab.",
    "On TryHackMe, do one room from the SOC Level 1 path.",
    "Image a USB stick with FTK Imager and verify the hash.",
    "Open a sample memory dump in Volatility 3 and list the processes.",
    "Read one Windows event log with Event Viewer and find the failed logons.",
    "Capture your own traffic in Wireshark and filter the DNS queries.",
    "Write a small Python script that pulls every IP address out of a log file.",
]

TERMS = [
    "Chain of custody: a record of who held the evidence and when.",
    "Write blocker: hardware or software that stops a drive being changed while you read it.",
    "Timestomping: changing file timestamps to hide activity.",
    "Defence in depth: layered controls so one failure doesn't break everything.",
    "IOC: an indicator of compromise, such as a hash, IP address or domain linked to an attack.",
    "Kerberoasting: asking for service tickets to crack their passwords offline.",
    "Volatile data: data lost at power off, like memory and network connections.",
    "SIEM: a system that gathers logs from many places and raises alerts.",
]

# ----------------------------------------------------------------------------------------------- drills and mock interviews
# (question, keywords that count, how many are needed, model answer)
DECKS = {
    "windows events": [
        ("Which Windows event ID means a failed logon?", ["4625"], 1, "4625 is a failed logon."),
        ("Which event ID shows the audit log was cleared?", ["1102"], 1, "1102, the audit log was cleared."),
        ("Which event ID records a new process being created?", ["4688"], 1, "4688, a process was created."),
        ("Which event ID is a successful logon?", ["4624"], 1, "4624 is a successful logon."),
        ("Which event ID shows a new service installed on the system?", ["7045"], 1, "7045, a new service was installed."),
        ("Which event ID is a user account being created?", ["4720"], 1, "4720, a user account was created."),
    ],
    "ports": [
        ("Which port does SSH use?", ["22"], 1, "SSH uses port 22."),
        ("Which port does HTTPS use?", ["443"], 1, "HTTPS uses 443."),
        ("Which port does DNS use?", ["53"], 1, "DNS uses port 53."),
        ("Which port does Remote Desktop use?", ["3389"], 1, "RDP uses 3389."),
        ("Which port does SMB use?", ["445"], 1, "SMB uses 445."),
        ("Which port does MySQL use?", ["3306"], 1, "MySQL uses 3306."),
    ],
    "linux forensics": [
        ("Which command lists listening sockets and the programs behind them?", ["ss", "netstat"], 1, "ss with the t u l p n flags, or netstat."),
        ("Where would you look for scheduled persistence besides the user crontab?", ["cron", "/etc/cron", "systemd", "timer"], 1, "The cron folders under etc, and systemd timers."),
        ("Which find option locates SUID binaries?", ["perm", "4000", "suid"], 1, "find slash minus perm minus 4000."),
        ("Which file records authentication attempts on Debian systems?", ["auth.log", "auth"], 1, "var log auth dot log."),
        ("Which command shows who is logged in?", ["who", "w", "last"], 1, "who, w, or last."),
    ],
    "crypto": [
        ("What is the difference between symmetric and asymmetric encryption?", ["key", "public", "private", "same", "pair"], 2,
         "Symmetric uses one shared key. Asymmetric uses a public and private key pair."),
        ("Why are passwords salted before hashing?", ["rainbow", "same", "unique", "precomputed", "identical"], 1,
         "A unique salt stops rainbow tables and makes identical passwords hash differently."),
        ("Name a hash function that is no longer safe for security use.", ["md5", "sha1", "sha-1"], 1, "MD5 and SHA-1 have known collisions."),
        ("What does TLS use asymmetric encryption for?", ["key", "exchange", "handshake", "certificate", "sign"], 1,
         "To exchange keys and prove identity, then it switches to a fast symmetric key."),
    ],
    "android forensics": [
        ("Which database holds SMS messages on many Android phones?", ["mmssms", "telephony"], 1, "mmssms dot db."),
        ("Which database holds contacts?", ["contacts2", "contacts"], 1, "contacts2 dot db."),
        ("Which partition folder holds app data?", ["data/data", "data"], 1, "Slash data slash data."),
        ("Which file lists installed packages?", ["packages.xml", "packages"], 1, "packages dot xml."),
        ("Which tool lets you pull files from an Android phone over USB?", ["adb"], 1, "ADB."),
    ],
    "incident response": [
        ("Ransomware is found on an endpoint at 2 AM. What is your first action?", ["isolate", "disconnect", "contain", "network"], 1,
         "Contain it: isolate the machine from the network, keep it powered on to preserve memory, and escalate."),
        ("After containment, what comes next?", ["eradicat", "remove", "root cause", "clean"], 1, "Eradicate the cause, then recover and learn from it."),
        ("What should you record throughout an incident?", ["timeline", "notes", "actions", "log", "document"], 1, "Write down every action with times."),
        ("Who do you tell first when you find a serious incident?", ["escalat", "manager", "lead", "ir team", "soc"], 1, "Escalate to your lead and follow the runbook."),
    ],
    "soc interview": [
        ("How do you triage a phishing email report?", ["header", "sender", "link", "attachment", "sandbox", "url"], 2,
         "Check the headers and sender, inspect links and attachments in a sandbox, search for other recipients, and block."),
        ("What is a false positive?", ["alert", "not", "benign", "harmless", "legit"], 1, "An alert that looks bad but is harmless."),
        ("What does a SIEM do?", ["log", "correlat", "alert", "collect"], 2, "It collects and correlates logs and raises alerts."),
        ("When do you escalate an alert?", ["confirmed", "impact", "critical", "malicious", "severity", "playbook"], 1,
         "When it looks malicious or has serious impact, following the playbook."),
    ],
    "dfir interview": [
        ("Why use a write blocker?", ["change", "alter", "modify", "preserve", "integrity", "write"], 1, "To stop the evidence drive being altered."),
        ("How do you prove a forensic image matches the original?", ["hash", "sha", "md5", "checksum"], 1, "Compare hash values."),
        ("What is chain of custody?", ["who", "record", "handled", "document", "custody", "transfer"], 2, "A record of everyone who handled the evidence."),
        ("What data should you collect first on a live machine?", ["volatile", "memory", "ram"], 1, "Volatile data such as memory."),
        ("Name a tool for disk imaging.", ["ftk", "dd", "dcfldd", "ewf", "imager", "autopsy"], 1, "FTK Imager, dd or ewfacquire."),
    ],
    "vapt interview": [
        ("What is SQL injection and how do you stop it?", ["parameter", "prepared", "input", "sanit", "validate"], 1,
         "Untrusted input becomes database commands. Use parameterised queries."),
        ("What is cross site scripting?", ["script", "browser", "inject"], 2, "Attacker script runs in another user's browser. Encode output."),
        ("Name three items from the OWASP Top 10.", ["injection", "broken", "access", "crypto", "misconfig", "xss", "authentication", "ssrf"], 2,
         "For example injection, broken access control and cryptographic failures."),
        ("What does Nmap do?", ["scan", "port", "host", "network", "service"], 1, "It discovers hosts and open ports and services."),
    ],
}
DECK_ALIASES = {"windows event": "windows events", "event id": "windows events", "events": "windows events", "port": "ports",
                "linux": "linux forensics", "encryption": "crypto", "tls": "crypto", "android": "android forensics",
                "incident": "incident response", "scenario": "incident response", "ransomware": "incident response",
                "soc": "soc interview", "dfir": "dfir interview", "forensics interview": "dfir interview",
                "vapt": "vapt interview", "pentest": "vapt interview"}


def _deck_name(t):
    for a, d in DECK_ALIASES.items():
        if a in t:
            return d
    for d in DECKS:
        if d in t:
            return d
    return None


def drill_active():
    return _D["deck"] is not None


def drill_cancel():
    _D["deck"] = None


def _drill_q():
    return DECKS[_D["deck"]][_D["i"]][0]


def _start_drill(name):
    _D.update(deck=name, i=0, score=0, n=len(DECKS[name]))
    return {"say": "Starting the %s drill. Say stop to quit. %s" % (name, _drill_q()), "ask": True}


def drill_answer(raw, t):
    if re.search(r"\b(stop|cancel|quit|exit|skip)\b", t):
        drill_cancel()
        return {"say": "Okay, drill stopped.", "done": True}
    q, kws, need, model = DECKS[_D["deck"]][_D["i"]]
    nums = {"zero": "0", "oh": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9"}
    tt = " ".join(nums.get(w, w) for w in t.split())
    tt = re.sub(r"(?<=\d)[ ,](?=\d)", "", tt)
    hits = sum(1 for k in kws if k in tt)
    ok = hits >= need
    _D["score"] += 1 if ok else 0
    fb = ("Correct. " + model) if ok else ("Not quite. " + model)
    _D["i"] += 1
    if _D["i"] < _D["n"]:
        return {"say": fb + " Next. " + _drill_q(), "ask": True, "done": False}
    sc, n = _D["score"], _D["n"]
    drill_cancel()
    return {"say": "%s Drill finished. You scored %d out of %d." % (fb, sc, n), "done": True}


# ----------------------------------------------------------------------------------------------- tools
def cvss_score(vec):
    try:
        m = dict(p.split(":") for p in vec.replace("CVSS:3.1/", "").replace("CVSS:3.0/", "").split("/"))
        AV = {"N": .85, "A": .62, "L": .55, "P": .2}[m["AV"]]
        AC = {"L": .77, "H": .44}[m["AC"]]
        scope_changed = m["S"] == "C"
        PR = {"N": .85, "L": .68 if scope_changed else .62, "H": .5 if scope_changed else .27}[m["PR"]]
        UI = {"N": .85, "R": .62}[m["UI"]]
        cia = {"H": .56, "L": .22, "N": 0}
        iss = 1 - (1 - cia[m["C"]]) * (1 - cia[m["I"]]) * (1 - cia[m["A"]])
        impact = 7.52 * (iss - .029) - 3.25 * (iss - .02) ** 15 if scope_changed else 6.42 * iss
        expl = 8.22 * AV * AC * PR * UI
        if impact <= 0:
            return 0.0
        base = min((impact + expl) * (1.08 if scope_changed else 1), 10)
        return math.ceil(round(base * 10, 5)) / 10
    except Exception:
        return None


def cvss_band(x):
    return "none" if x == 0 else "low" if x < 4 else "medium" if x < 7 else "high" if x < 9 else "critical"


def nmap_cmd(t, target):
    tgt = target or "TARGET"
    if "ping" in t or "sweep" in t:
        c = "nmap -sn %s" % tgt
    elif "udp" in t:
        c = "nmap -sU --top-ports 100 %s" % tgt
    elif "stealth" in t or "syn" in t:
        c = "nmap -sS -T2 %s" % tgt
    elif "os" in t.split():
        c = "nmap -O -sV %s" % tgt
    elif "script" in t or "vuln" in t:
        c = "nmap -sV --script vuln %s" % tgt
    elif "all ports" in t or "full" in t:
        c = "nmap -p- -sV %s" % tgt
    elif "version" in t or "service" in t:
        c = "nmap -sV %s" % tgt
    else:
        c = "nmap -F %s" % tgt
    return c + ". Use it only on systems you own or are authorised to test."


def url_triage(u):
    flags = []
    p = urllib.parse.urlparse(u if "://" in u else "http://" + u)
    host = (p.hostname or "").lower()
    if re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", host):
        flags.append("the host is a raw IP address")
    if "xn--" in host:
        flags.append("it uses punycode, which can hide look-alike letters")
    if host.count(".") >= 4:
        flags.append("it has many subdomain levels")
    if "@" in (p.netloc or ""):
        flags.append("it has an at sign that hides the real host")
    if re.search(r"\.(zip|top|xyz|click|work|loan|gq|tk|ml)$", host):
        flags.append("it ends in a tld often used in scams")
    if re.search(r"(login|verify|update|secure|account|bank|upi|kyc)", host) and host.count("-") >= 1:
        flags.append("it mixes login or bank words with hyphens")
    if p.scheme == "http":
        flags.append("it is not encrypted")
    if not flags:
        return "Nothing obviously wrong with the link text, but that doesn't prove it's safe. Check the real domain before entering anything."
    return "Suspicious: " + "; ".join(flags) + "."


def scam_check(text):
    t = text.lower()
    pts = []
    rules = [
        (r"registration fee|security deposit|pay .* (fee|amount)|training fee|kit fee", "asks you to pay money"),
        (r"whatsapp only|contact on whatsapp|telegram", "pushes you to WhatsApp or Telegram"),
        (r"@(gmail|yahoo|outlook|hotmail)\.com", "recruiter uses a free email address"),
        (r"earn .*(per day|daily|weekly)|work from home .*(\d{4,})|no experience .*(salary|earn)", "promises easy money"),
        (r"urgent|immediate joining|limited seats|today only", "creates pressure"),
        (r"aadhaar|pan card|bank (account|details)|otp", "asks for ID or bank details early"),
        (r"offer letter .* (fee|pay)|dear candidate.*congratulations", "a generic offer before any interview"),
    ]
    for rx, why in rules:
        if re.search(rx, t):
            pts.append(why)
    if not pts:
        return "I see no obvious red flags, but still check the company's own careers page. Real employers don't charge fees."
    return "This looks risky, %d red flag%s: %s. Real employers never charge fees." % (len(pts), "" if len(pts) == 1 else "s", "; ".join(pts))


def password(n=16):
    n = max(10, min(64, n))
    chars = string.ascii_letters + string.digits + "!@#$%^&*-_"
    return "".join(secrets.choice(chars) for _ in range(n))


def defang(s):
    return s.replace("http", "hxxp").replace(".", "[.]")


# ----------------------------------------------------------------------------------------------- job pipeline
STAGES = ["applied", "assessment", "hr round", "technical interview", "offer", "rejected"]


def _h(platform, title):
    return hashlib.sha256(("%s:%s" % (platform, title.lower().strip())).encode()).hexdigest()[:20]


TARGET = ["cyber", "forensic", "soc", "security", "vapt", "analyst", "infosec", "incident", "scientific officer", "dfir"]
REJECT = ["3+ yrs", "4+ yrs", "5+ yrs", "5-10 yrs", "6-10 yrs", "7-12 yrs", "senior", "manager", "director", "lead "]
BOOST = ["forensic", "nfsu", "fresher", "trainee", "intern", "kerala", "trivandrum", "thiruvananthapuram", "kochi", "remote", "psc", "cert-in", "cfsl"]


def fresh(items):
    """items: list of {"title","url","src"}. Returns the new, relevant ones (best first) and remembers them."""
    s = _s()
    seen = set(s["seen"])
    out = []
    for it in items:
        title = (it.get("title") or "").strip()
        low = title.lower()
        if not title or not any(k in low for k in TARGET) or any(r in low for r in REJECT):
            continue
        h = _h(it.get("src", ""), title)
        if h in seen:
            continue
        seen.add(h)
        out.append({"title": title, "url": it.get("url", ""), "src": it.get("src", ""),
                    "score": 1 + sum(2 for b in BOOST if b in low)})
    s["seen"] = list(seen)[-3000:]
    out.sort(key=lambda x: -x["score"])
    s["alerts"] = (out + s["alerts"])[:30]
    _save()
    return out


def digest():
    a = _s()["alerts"][:5]
    if not a:
        return "No new job or vacancy alerts right now."
    return "%d new alert%s. " % (len(_s()["alerts"]), "" if len(_s()["alerts"]) == 1 else "s") + " ".join(
        "%d: %s." % (i + 1, x["title"].rstrip(".")) for i, x in enumerate(a))


def pipeline_text():
    p = _s()["pipeline"]
    if not p:
        return "You have no tracked applications yet. Say applied to a company for a role."
    cnt = {}
    for v in p.values():
        cnt[v["stage"]] = cnt.get(v["stage"], 0) + 1
    return "You are tracking %d applications. " % len(p) + ", ".join("%d %s" % (n, k) for k, n in cnt.items()) + "."


def weekly_text():
    wk = time.time() - 7 * 86400
    p = _s()["pipeline"]
    ap = sum(1 for v in p.values() if v["t"] >= wk)
    return "This week you applied to %d, saved %d jobs, and have %d alerts waiting." % (
        ap, len(_s()["shortlist"]), len(_s()["alerts"]))


def cover_letter(role, company):
    return ("Dear Hiring Manager at %s, I am applying for the %s position. I hold an %s, and completed a %s, where I "
            "worked on acquiring and analysing digital evidence with verified hashes and clear documentation. I enjoy "
            "triaging alerts, investigating incidents carefully, and writing reports others can act on. I would be glad "
            "to bring this discipline to your team and would welcome a chance to talk. Regards, %s."
            % (company, role, PROFILE["degree"], PROFILE["intern"], PROFILE["name"]))


def _after(raw, pat):
    m = re.search(pat, raw, re.I)
    return m.group(1).strip(" .") if m else ""


# ----------------------------------------------------------------------------------------------- router
def parse(raw, t):
    """None, or {"say": str, "ask": bool} (ask=True: a drill is waiting for the next answer), or {"action": {...}}."""
    # drills / mock interviews
    if re.search(r"\b(quiz|drill|test|mock interview|interview me|practice)\b", t):
        d = _deck_name(t)
        if d:
            return _start_drill(d)
    # event id and port lookups
    m = re.search(r"\bevent (?:id )?(\d{4})\b", t)
    if m:
        return {"say": "%s: %s." % (m.group(1), EVENTS.get(m.group(1), "I don't have that one")), "ask": False}
    m = re.search(r"\bport (\d{1,5})\b", t)
    if m and "scan" not in t:
        return {"say": "Port %s: %s." % (m.group(1), PORTS.get(m.group(1), "not a well-known port I have")), "ask": False}
    m = re.search(r"\bwhat port (?:does|is used by|for) (\w+)", t)
    if m:
        for k, v in PORTS.items():
            if m.group(1).lower() in v.lower():
                return {"say": "%s uses port %s." % (v, k), "ask": False}
    # tools
    m = re.search(r"\b(sha ?256|sha ?1|md5)\b.*?\b(?:of|for)\b\s+(.+)$", raw, re.I)
    if m:
        algo = m.group(1).lower().replace(" ", "")
        d = hashlib.new({"sha256": "sha256", "sha1": "sha1", "md5": "md5"}[algo], m.group(2).strip().encode()).hexdigest()
        return {"say": "%s of that text is %s." % (algo, d), "ask": False}
    m = re.search(r"\bbase ?64 (encode|decode)\b\s+(.+)$", raw, re.I)
    if m:
        try:
            x = m.group(2).strip()
            r = base64.b64encode(x.encode()).decode() if m.group(1).lower() == "encode" else base64.b64decode(x + "=" * (-len(x) % 4)).decode("utf-8", "replace")
            return {"say": r, "ask": False}
        except Exception:
            return {"say": "That isn't valid base 64.", "ask": False}
    m = re.search(r"\bhex (encode|decode)\b\s+(.+)$", raw, re.I)
    if m:
        try:
            x = m.group(2).strip()
            r = x.encode().hex() if m.group(1).lower() == "encode" else binascii.unhexlify(x.replace(" ", "")).decode("utf-8", "replace")
            return {"say": r, "ask": False}
        except Exception:
            return {"say": "That isn't valid hex.", "ask": False}
    m = re.search(r"\burl decode\b\s+(.+)$", raw, re.I)
    if m:
        return {"say": urllib.parse.unquote(m.group(1).strip()), "ask": False}
    m = re.search(r"\b(?:generate|make|create)\b.*\bpassword\b(?:.*?(\d{2}))?", t)
    if m:
        return {"say": "Here is a new password, shown on screen only: " + password(int(m.group(1) or 16)), "ask": False}
    m = re.search(r"\bdefang\b\s+(\S+)", raw, re.I)
    if m:
        return {"say": defang(m.group(1)), "ask": False}
    m = re.search(r"\b(?:check|triage|is this)\b.*\b(?:url|link)\b\s*:?\s*(\S+)", raw, re.I)
    if m:
        return {"say": url_triage(m.group(1)), "ask": False}
    m = re.search(r"\bscam\b.*?[:,-]\s*(.+)$", raw, re.I) or re.search(r"\bis this (?:job|offer|message).*?[:,-]\s*(.+)$", raw, re.I)
    if m:
        return {"say": scam_check(m.group(1)), "ask": False}
    m = re.search(r"\bcvss\b.*?((?:AV|av):[A-Za-z]/.*)$", raw)
    if m:
        v = m.group(1).upper()
        sc = cvss_score(v)
        if sc is None:
            return {"say": "I couldn't read that CVSS vector.", "ask": False}
        return {"say": "That scores %.1f, which is %s severity." % (sc, cvss_band(sc)), "ask": False}
    m = re.search(r"\bnmap\b(.*)$", t)
    if m and re.search(r"\b(command|scan|build|give)\b", t):
        tg = re.search(r"(\d{1,3}(?:\.\d{1,3}){3}(?:/\d+)?|[a-z0-9.-]+\.[a-z]{2,})", raw)
        return {"say": nmap_cmd(m.group(1), tg.group(1) if tg else ""), "ask": False}
    if "wireshark" in t and re.search(r"\b(filter|filters)\b", t):
        for k, v in WIRESHARK.items():
            if k in t:
                return {"say": "Wireshark filter for %s: %s" % (k, v), "ask": False}
        return {"say": "I have filters for: " + ", ".join(WIRESHARK) + ".", "ask": False}
    if "volatility" in t and "plugin" in t:
        return {"say": "Volatility 3 triage order: " + ", ".join(VOLATILITY[:8]) + ".", "ask": False}
    m = re.search(r"\bregex\b.*\b(" + "|".join(REGEX) + r")\b", t)
    if m:
        return {"say": "Regex for %s: %s" % (m.group(1), REGEX[m.group(1)]), "ask": False}
    m = re.search(r"\b(t\d{4})\b", t)
    if m and (m.group(1).upper() in MITRE):
        return {"say": "%s: %s" % (m.group(1).upper(), MITRE[m.group(1).upper()]), "ask": False}
    if "mitre" in t:
        return {"say": "I know these ATT&CK IDs: " + ", ".join(MITRE) + ". Ask for one, like mitre T1566.", "ask": False}
    if re.search(r"\bmagic bytes?\b|\bfile signature\b", t):
        for k, v in MAGIC.items():
            if v.split()[0].lower() in t or k.replace(" ", "") in t.replace(" ", ""):
                return {"say": "%s starts with %s." % (v, k.upper()), "ask": False}
        return {"say": "I know signatures for: " + ", ".join(v.split(" (")[0] for v in MAGIC.values()) + ".", "ask": False}
    if re.search(r"\b(lab|ctf) (idea|challenge|for today)\b|daily (lab|ctf)", t):
        return {"say": "Today's lab: " + LAB_IDEAS[int(time.time() // 86400) % len(LAB_IDEAS)], "ask": False}
    if re.search(r"\bterm of the day\b|\bcyber term\b", t):
        return {"say": TERMS[int(time.time() // 86400) % len(TERMS)], "ask": False}
    if re.search(r"\bstar (method|answer)\b", t):
        return {"say": "Use STAR: Situation, what was happening. Task, what you had to do. Action, what you did, step by step. Result, the outcome with a number or proof.", "ask": False}
    # job pipeline
    m = re.search(r"\b(?:cover letter)\b.*?\bfor\b\s+(.+?)\s+(?:at|in)\s+(.+)$", raw, re.I)
    if m:
        return {"say": cover_letter(m.group(1).strip(), m.group(2).strip()), "ask": False}
    m = re.search(r"\bapplied (?:to|for)\s+(.+?)\s+(?:for|as)\s+(.+)$", raw, re.I)
    if m:
        co, role = m.group(1).strip(), m.group(2).strip(" .")
        _s()["pipeline"][co.lower()] = {"company": co, "role": role, "stage": "applied", "t": time.time()}
        _save()
        return {"say": "Tracked: applied to %s for %s." % (co, role), "ask": False}
    m = re.search(r"\bmove\s+(.+?)\s+to\s+(%s)\b" % "|".join(STAGES), raw, re.I)
    if m:
        k = m.group(1).strip().lower()
        if k in _s()["pipeline"]:
            _s()["pipeline"][k]["stage"] = m.group(2).lower()
            _save()
            return {"say": "%s is now at %s." % (_s()["pipeline"][k]["company"], m.group(2).lower()), "ask": False}
        return {"say": "I'm not tracking %s yet." % m.group(1), "ask": False}
    if re.search(r"\b(job pipeline|my applications|application status)\b", t):
        return {"say": pipeline_text(), "ask": False}
    if re.search(r"\b(weekly|this week).*\b(job|application)s?\b|\bjob (hunt )?stats\b", t):
        return {"say": weekly_text(), "ask": False}
    m = re.search(r"\bsave (?:this )?job\b\s*:?\s*(.*)$", raw, re.I)
    if m:
        title = m.group(1).strip() or "job saved from screen"
        _s()["shortlist"].append({"title": title, "t": time.time()})
        _save()
        return {"say": "Saved to your shortlist: %s." % title, "ask": False}
    if re.search(r"\b(shortlist|saved jobs)\b", t):
        sl = _s()["shortlist"][-5:]
        return {"say": ("Your latest saved jobs: " + "; ".join(x["title"] for x in sl)) if sl else "Your shortlist is empty.", "ask": False}
    if re.search(r"\b(new )?(job|vacancy|psc) alerts?\b|\bany new jobs\b", t):
        return {"say": digest(), "ask": False, "scan": True}
    # device helpers
    if re.search(r"\bcamera (privacy|lock)\b|\bdisable (all |the )?cameras\b", t):
        return {"action": {"kind": "priv", "op": "camera", "on": False}}
    if re.search(r"\benable (all |the )?cameras\b|\bcamera privacy off\b", t):
        return {"action": {"kind": "priv", "op": "camera", "on": True}}
    if re.search(r"\b(clear|wipe) (the )?clipboard\b", t):
        return {"action": {"kind": "priv", "op": "clip_clear"}, "say": "Clipboard cleared."}
    if re.search(r"\b(jerry )?(health|readiness) (check|audit)\b|\bself check\b", t):
        return {"action": {"kind": "health"}}
    return None


def fresh_json(s):
    """Bridge for Kotlin: JSON list in, JSON list of new items out."""
    return json.dumps(fresh(json.loads(s)), ensure_ascii=False)
