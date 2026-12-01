"""Skills pack 2 for Jerry: job-hunt helpers, Kerala PSC / law drills, DFIR lab references, authorised-lab security
checklists, writing templates and small utilities. Pure Python, English. Security items are checklists and
explanations for labs you own or are allowed to test; there are no ready-made attack payload or shell generators."""
import base64
import datetime
import hashlib
import json
import re
import time

import skills100

_store = {}


def bind(store):
    global _store
    _store = store if store is not None else {}


def _s():
    for k, v in (("followups", []), ("rejections", []), ("quota", {"target": 10, "log": {}}), ("docs", {}),
                 ("xp", {"days": [], "points": 0})):
        _store.setdefault(k, v)
    return _store


def _save():
    try:
        import memory
        memory.save()
    except Exception:
        pass


def _say(text):
    return {"say": text, "ask": False}


IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))

# ------------------------------------------------------------------------------------------------ extra drill decks
skills100.DECKS.update({
    "it act": [
        ("Which section of the IT Act covers identity theft?", ["66c", "66 c", "66 see"], 1, "Section 66C is identity theft."),
        ("Which section covers cheating by personation using a computer resource?", ["66d", "66 d"], 1, "Section 66D."),
        ("Which section covers violation of privacy, such as private images?", ["66e", "66 e"], 1, "Section 66E."),
        ("Which section deals with cyber terrorism?", ["66f", "66 f"], 1, "Section 66F."),
        ("Which section covers damage to a computer and unauthorised access with compensation?", ["43"], 1, "Section 43."),
        ("Which section gives intermediaries safe harbour?", ["79"], 1, "Section 79."),
        ("Which section of the Bharatiya Sakshya Adhiniyam covers the admissibility of electronic records?", ["63"], 1,
         "Section 63, which replaced section 65B of the old Evidence Act, with its certificate."),
    ],
    "kerala gk": [
        ("In which year was the state of Kerala formed?", ["1956"], 1, "Kerala was formed on the first of November 1956."),
        ("Who started the Vaikom Satyagraha in 1924?", ["tk madhavan", "madhavan", "kelappan", "t k madhavan"], 1,
         "It was led by T K Madhavan, K Kelappan and others, against untouchability around the Vaikom temple roads."),
        ("Who founded the SNDP Yogam?", ["sree narayana guru", "narayana guru", "guru"], 1, "Sree Narayana Guru, with Dr Palpu and Kumaran Asan, in 1903."),
        ("Which is the longest river in Kerala?", ["periyar"], 1, "The Periyar."),
        ("Who is known as the Father of Kerala Renaissance in many textbooks?", ["narayana guru", "chattampi", "swamikal", "guru"], 1,
         "Sree Narayana Guru is the figure most often named, with Chattampi Swamikal and Ayyankali also central."),
        ("Which Kerala district has the highest population?", ["malappuram"], 1, "Malappuram."),
    ],
    "burp": [
        ("In Burp Suite, which tool lets you resend a single request again and again with edits?", ["repeater"], 1, "Repeater."),
        ("Which tool records and lets you hold requests between browser and server?", ["proxy"], 1, "Proxy, with intercept on."),
        ("Which tool is for automated, varied requests against a parameter in your lab?", ["intruder"], 1, "Intruder."),
    ],
    "owasp api": [
        ("What does BOLA stand for?", ["broken object level", "object level"], 1, "Broken Object Level Authorization."),
        ("What is mass assignment?", ["bind", "extra", "fields", "properties", "unintended", "request body"], 1,
         "The API binds request fields straight to an object, letting a user set fields they shouldn't, like role."),
        ("What is the usual fix for BOLA?", ["check", "authoriz", "ownership", "per object", "permission"], 1,
         "Check on the server that the caller owns or may access that object, on every request."),
    ],
    "social engineering": [
        ("A caller pretends to be your bank and asks for an OTP. What is this called?", ["vishing", "voice"], 1, "Vishing, voice phishing."),
        ("A targeted phishing email aimed at one person is called?", ["spear"], 1, "Spear phishing."),
        ("Inventing a false story to get information is called?", ["pretext"], 1, "Pretexting."),
        ("Infecting a site your target often visits is called?", ["watering"], 1, "A watering hole attack."),
    ],
})
skills100.DECK_ALIASES.update({"it act": "it act", "cyber law": "it act", "law": "it act", "evidence act": "it act",
                               "psc gk": "kerala gk", "kerala": "kerala gk", "renaissance": "kerala gk",
                               "burp": "burp", "api": "owasp api", "social": "social engineering"})

# ------------------------------------------------------------------------------------------------ references
ANDROID_PATHS = {
    "sms": "data/data/com.android.providers.telephony/databases/mmssms.db", "contacts": "data/data/com.android.providers.contacts/databases/contacts2.db",
    "calls": "data/data/com.android.providers.contacts/databases/calllog.db", "accounts": "data/system_ce/0/accounts_ce.db",
    "whatsapp": "data/data/com.whatsapp/databases/msgstore.db and wa.db, with the key file for decryption", "packages": "data/system/packages.xml",
    "usage": "data/system/usagestats", "wifi": "data/misc/wifi, such as WifiConfigStore.xml", "chrome": "data/data/com.android.chrome/app_chrome/Default/History",
}
REGISTRY = [
    "USB history: SYSTEM hive, ControlSet001 Enum USBSTOR and USB.",
    "User execution: NTUSER.DAT UserAssist, with ROT13 names.",
    "Program execution: ShimCache in the SYSTEM hive, and Amcache.hve.",
    "Persistence: Run and RunOnce keys in SOFTWARE and NTUSER.DAT, plus services under CurrentControlSet Services.",
    "Recent documents: NTUSER.DAT RecentDocs and ComDlg32 OpenSavePidlMRU.",
    "Network history: SOFTWARE Microsoft Windows NT CurrentVersion NetworkList.",
]
BROWSER = [
    "Chrome and Brave: the History file, a SQLite database, with tables urls and visits.",
    "Downloads are in the same History file, table downloads.",
    "Cookies: the Cookies file. Saved logins: Login Data, passwords encrypted.",
    "Firefox: places.sqlite for history and bookmarks, cookies.sqlite for cookies.",
    "Chrome times are microseconds since 1601, so convert them before reporting.",
]
IMAGING = [
    "Identify the disk first: lsblk. Use a write blocker.",
    "Image it with ewfacquire or dc3dd or dd if equals the device, of equals the image file, with conv noerror sync.",
    "Hash the source and the image, and compare the values.",
    "Look at the layout with mmls on the image, and list files with fls.",
    "Work only on a copy of the image, never on the original.",
]
MEMORY_TRIAGE = ["windows.info to confirm the profile", "windows.pslist then windows.pstree for odd parents and children",
                 "windows.psscan to find hidden processes", "windows.cmdline for suspicious arguments",
                 "windows.netscan for network connections", "windows.malfind for injected code"]
EXIF = ["GPS coordinates", "camera make, model and serial number", "software tag, which shows editing", "date taken versus date modified",
        "thumbnail that doesn't match the main picture", "image dimensions and compression history"]
ANTI_FORENSICS = [
    "Timestomping: compare $STANDARD_INFORMATION and $FILE_NAME times in the NTFS master file table.",
    "Log clearing: Security event 1102 and System event 104.",
    "Secure wipe tools: look for their prefetch entries and recently run programs.",
    "Hidden data: alternate data streams, slack space and steganography.",
    "Gaps in logs or shadow copies deleted around the incident time.",
]
PCAP = ["Statistics, then Protocol Hierarchy", "Statistics, then Conversations, sorted by bytes", "File, Export Objects, HTTP",
        "Filter dns and look for odd or long names", "Filter tls.handshake.extensions_server_name to see server names",
        "Follow the TCP stream on anything suspicious"]
MALWARE_STATIC = ["Hash the sample with sha256sum and check the hash on a reputation site", "Run file to learn what it is",
                  "Run strings and look for URLs, paths and commands", "Check PE headers and imports, for example with pefile or PE Studio",
                  "Check entropy, high values suggest packing", "Only then, and only in an isolated lab, consider dynamic analysis"]
ACQUISITION = [
    "ADB: needs USB debugging on and the authorisation prompt accepted.",
    "Fastboot or bootloader mode: used for flashing, and unlocking the bootloader wipes the phone, so never on evidence.",
    "Download mode on Samsung phones: used with Odin tooling.",
    "EDL on Qualcomm phones: low level access, used by specialist tools.",
    "Recovery mode: limited options. Always record what you did, and get legal authority first.",
]
TOOLS_XREF = {
    "ftk": "FTK Imager maps to dc3dd, ewfacquire and Guymager for imaging.",
    "encase": "EnCase maps to Autopsy with The Sleuth Kit for analysis.",
    "cellebrite": "Cellebrite maps to ALEAPP and iLEAPP parsers for Android and iOS data, plus Android Debug Bridge for pulls.",
    "autopsy": "Autopsy is open source, built on The Sleuth Kit.",
    "xways": "X-Ways maps to Autopsy plus Plaso for timelines.",
    "volatility": "Volatility 3 is the open source memory analysis tool.",
}
RANSOM = {
    "wncry": "WannaCry", "wcry": "WannaCry", "locky": "Locky", "cerber": "Cerber", "ryk": "Ryuk", "lockbit": "LockBit",
    "dharma": "Dharma (also seen as .wallet)", "wallet": "Dharma (also seen as .wallet)", "djvu": "STOP/Djvu", "crab": "GandCrab",
}
PRIVESC = ["Who am I: id and whoami", "What can I run as root: sudo -l", "SUID files: find / -perm -4000 2>/dev/null",
           "Scheduled jobs: crontab -l and the cron folders", "Listening services: ss -tulpn", "Kernel and OS: uname -a", "Writable service files and PATH folders"]
GTFO = ["vim, find, awk, python, less, tar and many others can be abused when allowed through sudo or SUID. Look each one up on GTFOBins, and fix it by removing the permission."]
AD_ATTACKS = {
    "llmnr": "LLMNR poisoning: a rogue host answers name lookups and captures hashes. Fix: turn off LLMNR and NetBIOS name service.",
    "kerberoasting": "Kerberoasting: any user can request service tickets, then crack the service account password offline. Fix: long random service passwords and gMSA accounts.",
    "asrep": "AS-REP roasting: accounts without Kerberos pre-authentication leak crackable data. Fix: require pre-authentication.",
    "pass the ticket": "Pass-the-ticket: stolen Kerberos tickets are replayed. Fix: protect LSASS, short ticket lifetimes, tiered admin accounts.",
    "dcsync": "DCSync: an account with replication rights asks a domain controller for password data. Fix: limit replication rights and alert on them.",
}
FUZZ = ["ffuf -u https://TARGET/FUZZ -w wordlist.txt -fc 404", "gobuster dir -u https://TARGET -w wordlist.txt -x php,html",
        "Use these only on your own lab or with written permission."]
SQLI_STEPS = ["Find an injectable parameter in your lab, like DVWA or PortSwigger.", "Count columns with ORDER BY 1, 2, 3 until an error.",
              "Match them with UNION SELECT and NULL for each column.", "Find which columns show text.",
              "Read the database name with database() and then information_schema tables.",
              "Then write the fix: parameterised queries, least privilege database accounts, and input validation."]
XSS_CONTEXTS = ["HTML body: the input lands between tags, so test whether tags are encoded.", "Attribute: test whether quotes are encoded and can break out.",
                "JavaScript string: test whether quotes and slashes are escaped.", "DOM sink: check innerHTML, document.write and eval use.",
                "Fix: context-aware output encoding, a Content Security Policy, and avoiding unsafe sinks."]
IDOR = ["Change the object ID in the URL or body to another user's ID and see if it works", "Check predictable or sequential IDs, and whether UUIDs leak elsewhere",
        "Try the same call with another HTTP method", "Test parameter pollution and hidden parameters",
        "Check that the server, not the client, enforces who owns what"]
SSRF = ["Localhost forms to test against a filter in your lab: 127.0.0.1, 0.0.0.0, [::1], decimal 2130706433, and short forms like 127.1.",
        "Also check redirects and DNS names that resolve to internal addresses.", "Fix: allow lists of destinations, blocking internal ranges after DNS resolution, and no raw URL fetching of user input."]
APK = ["allowBackup true in the manifest", "debuggable true in the manifest", "exported activities, services and receivers without permissions",
       "WebView with JavaScript enabled and loading untrusted content", "cleartext traffic allowed", "hard coded keys in the code",
       "certificate pinning present, and tested in your own lab"]
SUBDOMAIN = ["Passive: certificate transparency from crt.sh", "subfinder for passive sources", "httpx to see which are alive",
             "nuclei templates for known issues, only with permission"]
HEADERS = {
    "content-security-policy": "Content-Security-Policy limits where scripts can load from, reducing cross site scripting.",
    "strict-transport-security": "Strict-Transport-Security forces HTTPS for future visits.",
    "x-frame-options": "X-Frame-Options stops your page being framed, which prevents clickjacking.",
    "samesite": "SameSite on cookies stops them being sent on cross site requests, which reduces CSRF.",
    "x-content-type-options": "X-Content-Type-Options nosniff stops browsers guessing file types.",
}
WIFI_THEORY = ("WPA2 uses a four way handshake to prove both sides know the key without sending it. Capturing a handshake lets an attacker try guesses offline, "
               "so long random passphrases are the defence. Evil twin attacks copy a network name to trick users, so check certificates and avoid open Wi-Fi. "
               "Practise only on your own network.")
BURP_FLOW = ["Point the browser at the Burp proxy and install its certificate", "Browse your lab app and read the Proxy history",
             "Send a request to Repeater and change one thing at a time", "Use Decoder for encodings", "Use Intruder carefully, only on your own lab"]
OWASP_API = ["BOLA: broken object level authorization", "Broken authentication", "Broken object property level authorization, which includes mass assignment",
             "Unrestricted resource consumption", "Broken function level authorization"]
REMEDIATION = {
    "sql injection": "Use parameterised queries or an ORM, give the database account only the rights it needs, and validate input.",
    "xss": "Encode output for its context, add a Content Security Policy, and avoid innerHTML.",
    "idor": "Check object ownership on the server for every request, and don't rely on hidden IDs.",
    "csrf": "Use anti-CSRF tokens, SameSite cookies and re-authentication for sensitive actions.",
    "ssrf": "Allow list outbound destinations, block internal ranges, and don't fetch user URLs blindly.",
    "weak password": "Enforce length rather than complexity, check against breached lists, rate limit, and add multi factor authentication.",
    "open redirect": "Allow list redirect targets or use IDs instead of URLs.",
    "missing headers": "Add Content-Security-Policy, Strict-Transport-Security, X-Frame-Options and nosniff.",
}
STOPWORDS_SKILLS = ["siem", "splunk", "qradar", "autopsy", "ftk", "burp suite", "nmap", "wireshark", "volatility", "kali", "python", "linux", "mitre", "vapt", "incident response"]


# ------------------------------------------------------------------------------------------------ helpers
def ctc_to_inhand(ctc_lakh):
    """Rough monthly take-home from an annual CTC in lakh. Assumes basic is 40 percent of CTC, employee PF is 12 percent of basic
    (capped at the 15000 basic wage ceiling is NOT applied), a professional tax of 208 a month, and ignores income tax."""
    annual = ctc_lakh * 100000
    basic = annual * 0.40
    pf = basic * 0.12
    prof_tax = 2500
    monthly = (annual - pf - prof_tax) / 12
    return round(monthly)


def epoch_convert(kind, v):
    try:
        if kind == "unix":
            dt = datetime.datetime.fromtimestamp(int(v), IST)
        elif kind == "filetime":
            dt = datetime.datetime(1601, 1, 1, tzinfo=datetime.timezone.utc) + datetime.timedelta(microseconds=int(v) / 10)
            dt = dt.astimezone(IST)
        elif kind == "mac":
            dt = (datetime.datetime(2001, 1, 1, tzinfo=datetime.timezone.utc) + datetime.timedelta(seconds=float(v))).astimezone(IST)
        elif kind == "chrome":
            dt = (datetime.datetime(1601, 1, 1, tzinfo=datetime.timezone.utc) + datetime.timedelta(microseconds=int(v))).astimezone(IST)
        else:
            return None
        return dt.strftime("%d %B %Y, %I:%M:%S %p IST")
    except Exception:
        return None


def endian(hexstr):
    h = re.sub(r"[^0-9a-fA-F]", "", hexstr)
    if len(h) % 2:
        h = "0" + h
    b = bytes.fromhex(h)
    return "big endian value %d, little endian value %d" % (int.from_bytes(b, "big"), int.from_bytes(b, "little"))


def compare_hashes(a, b):
    a, b = a.strip().lower(), b.strip().lower()
    if a == b:
        return "The hashes match exactly."
    n = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    return "They do not match. The first difference is at character %d. Lengths are %d and %d." % (n + 1, len(a), len(b))


def header_analyze(text):
    t = text
    ips = re.findall(r"Received: from [^\n]*?\[?(\d{1,3}(?:\.\d{1,3}){3})\]?", t)
    out = []
    if ips:
        out.append("The mail passed through %d servers; the earliest address I can see is %s" % (len(ips), ips[-1]))
    for k in ("spf", "dkim", "dmarc"):
        m = re.search(k + r"=(pass|fail|softfail|neutral|none)", t, re.I)
        if m:
            out.append("%s %s" % (k.upper(), m.group(1).lower()))
    fr = re.search(r"From:[^<\n]*<?([\w.+-]+@[\w.-]+)", t)
    rp = re.search(r"Return-Path:\s*<?([\w.+-]+@[\w.-]+)", t)
    if fr and rp and fr.group(1).split("@")[-1].lower() != rp.group(1).split("@")[-1].lower():
        out.append("the From domain %s differs from the Return-Path domain %s, a spoofing sign" % (fr.group(1).split("@")[-1], rp.group(1).split("@")[-1]))
    return ("; ".join(out) + ".") if out else "I couldn't find hops or authentication results in that text."


def iocs(text):
    found = {k: sorted(set(re.findall(v, text))) for k, v in skills100.REGEX.items() if k in ("ip", "url", "md5", "sha256", "cve", "email")}
    parts = ["%d %s" % (len(v), k) for k, v in found.items() if v]
    if not parts:
        return "I found no indicators."
    return "Found " + ", ".join(parts) + ". First ones: " + "; ".join(
        "%s %s" % (k, skills100.defang(v[0]) if k in ("ip", "url") else v[0]) for k, v in found.items() if v) + "."


def jd_flags(text):
    t = text.lower()
    rules = [(r"bond|service agreement|\b\d+\s*(year|yr)s? (bond|commitment)", "a bond or minimum service period"),
             (r"rotational (night )?shifts?|night shift|24x7", "night or rotational shifts"),
             (r"unpaid|without (a )?stipend|training fee|pay for training", "unpaid or paid-for training"),
             (r"probation.*(12|twelve) months", "a very long probation"),
             (r"original (certificates|documents) .*(submit|deposit)", "asks to hold your original certificates")]
    hits = [w for rx, w in rules if re.search(rx, t)]
    return ("Watch out: " + "; ".join(hits) + ".") if hits else "I see no bond, shift or unpaid-training red flags in that text."


def connection_note(company="", role="SOC"):
    base = ("Hi, I'm an M.Sc. Cyber Forensics graduate (NFSU Goa) with a six-month digital forensics internship at SysTools. "
            "I'm exploring %s roles%s and would value connecting." % (role, (" at " + company) if company else ""))
    return base[:280]


def calc(expr):
    """Small safe calculator: numbers, + - * / ** % and parentheses, plus hex/binary conversion words."""
    m = re.search(r"\b(?:to|in)\s+(binary|hex|hexadecimal|decimal)\b", expr)
    num = re.search(r"(0x[0-9a-f]+|0b[01]+|\d+)", expr, re.I)
    if m and num:
        n = int(num.group(1), 0)
        return {"binary": bin(n), "hex": hex(n), "hexadecimal": hex(n), "decimal": str(n)}[m.group(1)]
    e = expr.replace("x", "*").replace("percent of", "/100*").replace("plus", "+").replace("minus", "-").replace("times", "*") \
        .replace("divided by", "/").replace("into", "*")
    if not re.fullmatch(r"[\d\s+\-*/().%]+", e):
        return None
    try:
        v = eval(compile(e, "calc", "eval"), {"__builtins__": {}}, {})
        return str(round(v, 6)).rstrip("0").rstrip(".") if isinstance(v, float) else str(v)
    except Exception:
        return None


def subnet(cidr):
    m = re.fullmatch(r"(\d{1,3}(?:\.\d{1,3}){3})/(\d{1,2})", cidr.strip())
    if not m:
        return None
    import ipaddress
    try:
        n = ipaddress.ip_network(cidr.strip(), strict=False)
        return "%s: mask %s, %d addresses, usable range %s to %s." % (
            n, n.netmask, n.num_addresses, n[1] if n.num_addresses > 2 else n[0], n[-2] if n.num_addresses > 2 else n[-1])
    except Exception:
        return None


def psc_score(right, wrong):
    return round(right - wrong / 3.0, 2)


def roadmap(skills):
    sk = [s for s in skills if s][:3] or ["networking", "SIEM basics", "digital forensics"]
    weeks = ["Week 1: learn the basics of %s." % sk[0], "Week 2: practise %s in a lab." % sk[1 % len(sk)],
             "Week 3: practise %s and write notes." % sk[2 % len(sk)], "Week 4: build one small project, write it up, and post it."]
    return " ".join(weeks)


def readme(project):
    return ("README for %s. Include: one line saying what it does, features, how to install, a screenshot, how to use it, how it works in two paragraphs, "
            "your tech stack, known limits, and how to contact you. Recruiters read the first lines, so make them count." % project)


def li_post(lab):
    return ("Today I worked on %s. What I did: set up the lab, ran the steps, and documented the findings. What I learned: one key takeaway in a sentence. "
            "What I'd do next: one improvement. #cybersecurity #digitalforensics #learning" % lab)


SCRIPTS = {
    "upi": "Namaskaram. A stranger sends you a link to receive money on UPI. Remember, you never need to enter your PIN to receive money. If a screen asks for your PIN, it is taking money out. Stop and tell someone.",
    "otp": "Your bank will never ask for your OTP on a call. If someone does, cut the call. The OTP is the key to your money. Report on 1930.",
    "job": "A job that asks you to pay a fee first is a scam. Real companies pay you, not the other way round. Check the company's own website before you pay anything.",
}


def tick_day():
    xp = _s()["xp"]
    today = datetime.date.today().isoformat()
    if today not in xp["days"]:
        xp["days"].append(today)
    xp["points"] += 10
    xp["days"] = xp["days"][-400:]
    streak = 0
    d = datetime.date.today()
    while d.isoformat() in xp["days"]:
        streak += 1
        d -= datetime.timedelta(days=1)
    _save()
    return streak, xp["points"]


# ------------------------------------------------------------------------------------------------ router
def parse(raw, t):
    # drills for the new decks run through skills100's engine
    if re.search(r"\b(quiz|drill|test|mock|practice)\b", t):
        d = skills100._deck_name(t)
        if d:
            return skills100._start_drill(d)
    # DFIR references
    if re.search(r"\bandroid\b.*\b(path|artifact|where)\b", t) or re.search(r"\bwhere (is|are) .*\b(sms|contacts|whatsapp|call log|packages)\b", t):
        for k, v in ANDROID_PATHS.items():
            if k in t or (k == "calls" and "call log" in t):
                return _say("%s: %s." % (k.title(), v))
        return _say("I know Android paths for: " + ", ".join(ANDROID_PATHS) + ".")
    if "registry" in t and "forensic" in t:
        return _say(" ".join(REGISTRY))
    if "browser" in t and "forensic" in t:
        return _say(" ".join(BROWSER))
    if re.search(r"\bdisk imaging\b|\bimage a disk\b", t):
        return _say(" ".join("%d. %s" % (i + 1, x) for i, x in enumerate(IMAGING)) + " Only on evidence you are authorised to handle.")
    if re.search(r"\bmemory (forensics )?triage\b", t):
        return _say("Steps. " + ". ".join("%d, %s" % (i + 1, x) for i, x in enumerate(MEMORY_TRIAGE)) + ".")
    if "exif" in t:
        return _say("Check: " + "; ".join(EXIF) + ".")
    if re.search(r"\banti.?forensics\b", t):
        return _say(" ".join(ANTI_FORENSICS))
    if re.search(r"\bpcap\b", t):
        return _say("Steps. " + ". ".join(PCAP) + ".")
    if re.search(r"\bmalware\b.*\bstatic\b|\bstatic (triage|analysis)\b", t):
        return _say("Steps. " + ". ".join("%d, %s" % (i + 1, x) for i, x in enumerate(MALWARE_STATIC)) + ".")
    if re.search(r"\b(acquisition|edl|download mode)\b", t) and re.search(r"\b(mode|modes|guide|android|mobile)\b", t):
        return _say(" ".join(ACQUISITION))
    for k, v in TOOLS_XREF.items():
        if k in t and re.search(r"\b(equivalent|open source|alternative|maps to)\b", t):
            return _say(v)
    m = re.search(r"\bransomware\b.*?(\.?\w+)$", t)
    if m and re.search(r"\b(extension|identify|which)\b", t):
        for k, v in RANSOM.items():
            if k in t:
                return _say("That extension is associated with %s. Confirm with a sample on ID Ransomware." % v)
        return _say("I don't recognise that. Upload a note and sample to ID Ransomware to check.")
    m = re.search(r"\b(?:compare|match) (?:the )?hashes?\b\s+([0-9a-fA-F]{8,})\s+(?:and\s+|with\s+)?([0-9a-fA-F]{8,})", raw, re.I)
    if m:
        return _say(compare_hashes(m.group(1), m.group(2)))
    m = re.search(r"\b(unix|filetime|mac|chrome) (?:time|timestamp|epoch)?\s*(\d{5,20}(?:\.\d+)?)", raw, re.I)
    if m:
        r = epoch_convert(m.group(1).lower(), m.group(2))
        return _say(r if r else "I couldn't convert that.")
    m = re.search(r"\bendian\b.*?(?:0x)?([0-9a-fA-F]{2,16})\b", raw)
    if m:
        return _say(endian(m.group(1)))
    m = re.search(r"\bheader\b.*?:\s*(.+)$", raw, re.I | re.S)
    if m and re.search(r"\b(email|mail)\b", t):
        return _say(header_analyze(m.group(1)))
    m = re.search(r"\b(?:extract|find) (?:iocs?|indicators)\b\s*(?:from)?\s*:?\s*(.+)$", raw, re.I | re.S)
    if m:
        return _say(iocs(m.group(1)))
    if re.search(r"\bchain of custody\b", t) and re.search(r"\b(form|template|log)\b", t):
        case = re.search(r"\bcase\s+(\w+)", raw, re.I)
        return {"say": "Chain of custody form written.", "ask": False,
                "action": {"kind": "save_note", "name": "chain_of_custody_%s.md" % (case.group(1) if case else "case"),
                           "text": "# Chain of Custody\n\nCase ID: %s\nItem description:\nSeized by / at (date, time IST):\nSource location:\nMD5:\nSHA-256:\n\n"
                                   "| Date and time | Released by | Received by | Purpose | Signature |\n|---|---|---|---|---|\n" % (case.group(1) if case else "")}}
    if re.search(r"\b(forensic|executive) report\b", t) and re.search(r"\b(write|format|template|summary)\b", t):
        return _say("Report outline. Summary in plain words. Scope and authority. Evidence handled, with hashes. Method used. Findings, each with proof. "
                    "Conclusion limited to what the evidence shows. Appendix with technical detail. Keep opinions out and the language neutral.")
    # offensive security checklists for authorised labs
    if re.search(r"\bburp\b", t) and re.search(r"\b(workflow|coach|steps)\b", t):
        return _say("Burp workflow for your own lab. " + ". ".join("%d, %s" % (i + 1, x) for i, x in enumerate(BURP_FLOW)) + ".")
    if re.search(r"\bsql ?i(njection)?\b", t) and re.search(r"\b(steps|stepper|enumerat|walk)\b", t):
        return _say("In your own lab. " + " ".join("%d. %s" % (i + 1, x) for i, x in enumerate(SQLI_STEPS)))
    if re.search(r"\bxss\b", t) and re.search(r"\b(context|checklist|test)\b", t):
        return _say(" ".join(XSS_CONTEXTS))
    if "idor" in t:
        return _say("IDOR checklist. " + ". ".join(IDOR) + ".")
    if "ssrf" in t:
        return _say(" ".join(SSRF))
    m = re.search(r"\bjwt\b.*?\b([\w-]+\.[\w-]+(?:\.[\w-]*)?)\s*$", raw)
    if m and re.search(r"\b(decode|read|check)\b", t):
        try:
            seg = m.group(1).split(".")
            dec = lambda s: json.loads(base64.urlsafe_b64decode(s + "=" * (-len(s) % 4)))
            h, p = dec(seg[0]), dec(seg[1])
            warn = " The algorithm is none, which is unsafe." if str(h.get("alg", "")).lower() == "none" else ""
            return _say("Header %s. Claims %s.%s" % (json.dumps(h), json.dumps(p)[:300], warn))
        except Exception:
            return _say("That isn't a readable token.")
    if re.search(r"\b(privesc|privilege escalation)\b.*\b(checklist|enumeration|steps)\b|\blinux privesc\b", t):
        return _say("Linux enumeration order for your lab. " + ". ".join(PRIVESC) + ".")
    if "gtfobins" in t:
        return _say(GTFO[0])
    for k, v in AD_ATTACKS.items():
        if k in t or (k == "asrep" and "as-rep" in t) or (k == "asrep" and "as rep" in t):
            return _say(v)
    if re.search(r"\b(ad|active directory) attack", t):
        return _say("I can explain: llmnr poisoning, kerberoasting, as rep roasting, pass the ticket and dcsync. Ask for one.")
    if re.search(r"\b(ffuf|gobuster)\b", t):
        return _say(" ".join(FUZZ))
    if re.search(r"\bapk\b.*\b(checklist|pentest|security)\b", t):
        return _say("APK review checklist. " + ". ".join(APK) + ".")
    if re.search(r"\bsubdomain\b", t):
        return _say("Recon flow. " + ", then ".join(SUBDOMAIN) + ".")
    if re.search(r"\bsecurity headers?\b", t) or any(k in t for k in ("content security policy", "strict transport", "x frame", "samesite")):
        for k, v in HEADERS.items():
            if k.replace("-", " ") in t or k in t:
                return _say(v)
        return _say(" ".join(HEADERS.values()))
    if re.search(r"\bwpa2?\b|\bevil twin\b|\bhandshake\b", t) and "wifi" in t.replace("-", "").replace(" ", "") + "wifi":
        return _say(WIFI_THEORY)
    m = re.search(r"\bremediation\b.*\bfor\b\s+(.+)$", t) or re.search(r"\bhow (?:do i |to )?fix\b\s+(.+)$", t)
    if m:
        for k, v in REMEDIATION.items():
            if k in m.group(1) or k.replace(" ", "") in m.group(1).replace(" ", ""):
                return _say("Fix for %s: %s" % (k, v))
    m = re.search(r"\bformat (?:a )?finding\b\s*:?\s*(.+)$", raw, re.I)
    if m:
        return _say("Finding. Title: %s. Severity: to be rated. Affected endpoint: fill in. Steps to reproduce: fill in. Impact: fill in. Remediation: fill in." % m.group(1).strip(" ."))
    # career extras
    m = re.search(r"\b(?:stipend|ctc)\b.*?(\d+(?:\.\d+)?)\s*(?:lpa|lakhs?|l)\b", t) or re.search(r"(\d+(?:\.\d+)?)\s*(?:lpa|lakhs?)\b", t)
    if m and re.search(r"\b(in hand|inhand|take home|takehome|ctc)\b", t):
        c = float(m.group(1))
        return _say("About %d rupees a month in hand for %s lakh a year, before income tax. Assumes basic is 40 percent of CTC. Your offer letter breakdown decides the real figure." % (ctc_to_inhand(c), m.group(1)))
    m = re.search(r"\b(?:connection note|connect(?:ion)? request)\b(?:.*?\bat\s+(.+))?$", raw, re.I)
    if m and re.search(r"\b(write|draft|linkedin)\b", t):
        return _say(connection_note((m.group(1) or "").strip()))
    m = re.search(r"\b(?:check|scan) (?:this )?(?:job|jd|description)\b.*?[:,-]\s*(.+)$", raw, re.I | re.S)
    if m:
        return _say(jd_flags(m.group(1)))
    m = re.search(r"\bfollow ?up\b.*\b(?:for|with|to)\s+(.+?)\s+in\s+(\d+)\s+days?", raw, re.I)
    if m:
        due = time.time() + int(m.group(2)) * 86400
        _s()["followups"].append({"company": m.group(1).strip(), "due": due})
        _save()
        return _say("I'll remind you to follow up with %s in %s days. Ask: follow ups due." % (m.group(1).strip(), m.group(2)))
    if re.search(r"\bfollow ?ups? due\b", t):
        due = [f["company"] for f in _s()["followups"] if f["due"] <= time.time()]
        return _say(("Follow up with: " + ", ".join(due) + ".") if due else "No follow ups are due.")
    m = re.search(r"\brejected\b.*?(?:by|from|at)\s+(.+?)(?:\s+because\s+(.+))?$", raw, re.I)
    if m and "pipeline" not in t:
        _s()["rejections"].append({"company": m.group(1).strip(), "why": (m.group(2) or "").strip(), "t": time.time()})
        _save()
        return _say("Logged the rejection from %s. Tell me the skills they wanted and I'll note the gap." % m.group(1).strip())
    m = re.search(r"\b(?:daily )?(?:application )?(?:target|quota)\b.*?(\d+)", t)
    if m and re.search(r"\bset\b", t):
        _s()["quota"]["target"] = int(m.group(1))
        _save()
        return _say("Daily target set to %s applications." % m.group(1))
    if re.search(r"\b(log|add)\b.*\bapplications?\b", t) or re.search(r"\bi applied to (\d+)\b", t):
        n = int((re.search(r"(\d+)", t) or [0, 1])[1]) if re.search(r"\d", t) else 1
        today = datetime.date.today().isoformat()
        q = _s()["quota"]
        q["log"][today] = q["log"].get(today, 0) + n
        _save()
        left = max(0, q["target"] - q["log"][today])
        return _say("Logged. %d of %d today%s." % (q["log"][today], q["target"], (", %d to go" % left) if left else ", target reached"))
    if re.search(r"\b(applications?|quota) (today|status)\b", t):
        q = _s()["quota"]
        n = q["log"].get(datetime.date.today().isoformat(), 0)
        return _say("%d of %d applications today." % (n, q["target"]))
    # PSC and law
    m = re.search(r"\bpsc score\b.*?(\d+)\D+(\d+)", t)
    if m:
        return _say("%d right and %d wrong gives %s marks with one third negative marking." % (int(m.group(1)), int(m.group(2)), psc_score(int(m.group(1)), int(m.group(2)))))
    m = re.search(r"\bmark (\w+)\b.*\b(ready|done|uploaded)\b", t)
    if m and "document" not in t:
        _s()["docs"][m.group(1)] = True
        _save()
        return _say("Marked %s as ready." % m.group(1))
    if re.search(r"\b(psc|otr) (documents?|checklist)\b", t):
        need = ["sslc", "degree", "msc", "photo", "signature", "id proof", "community"]
        have = _s()["docs"]
        left = [d for d in need if d not in have]
        return _say(("Still to check: " + ", ".join(left) + ". Say mark sslc ready after you check each.") if left else "All your listed documents are marked ready. Check photo and signature sizes on the PSC site.")
    m = re.search(r"\b(?:route|directions?|navigate)\b.*?\bto\b\s+(.+)$", raw, re.I)
    if m and re.search(r"\b(exam|centre|center|psc)\b", t):
        import urllib.parse
        dest = m.group(1).strip(" .")
        return {"say": "", "ask": False, "action": {"kind": "open_url", "url": "https://www.google.com/maps/dir/?api=1&destination=" + urllib.parse.quote(dest),
                                                        "site": "Maps", "keyword": dest}}
    # writing and study
    m = re.search(r"\breadme\b.*\bfor\b\s+(.+)$", raw, re.I)
    if m:
        return _say(readme(m.group(1).strip(" .")))
    m = re.search(r"\blinkedin post\b.*?\babout\b\s+(.+)$", raw, re.I)
    if m:
        return _say(li_post(m.group(1).strip(" .")))
    m = re.search(r"\b(upi|otp|job)\b.*\b(awareness|shorts?|script)\b|\b(awareness|shorts?) script\b.*\b(upi|otp|job)\b", t)
    if m:
        k = next(x for x in ("upi", "otp", "job") if x in t)
        return _say(SCRIPTS[k])
    if re.search(r"\b30 day\b.*\b(roadmap|plan)\b|\bstudy roadmap\b", t):
        return _say(roadmap([x for x in STOPWORDS_SKILLS[:3]]))
    if re.search(r"\b(log|finished|did)\b.*\b(study|lesson|lab)\b|\bstudy done\b", t):
        s, p = tick_day()
        return _say("Logged. Streak %d day%s, %d points." % (s, "" if s == 1 else "s", p))
    if re.search(r"\b(my )?(streak|xp)\b", t):
        xp = _s()["xp"]
        today = datetime.date.today()
        s = 0
        while (today - datetime.timedelta(days=s)).isoformat() in xp["days"]:
            s += 1
        return _say("Streak %d days, %d points." % (s, xp["points"]))
    m = re.search(r"\b(?:pomodoro|focus timer|study timer)\b.*?(\d+)?", t)
    if m and re.search(r"\b(start|begin|set)\b", t):
        mins = int(m.group(1) or 25)
        return {"say": "", "ask": False, "action": {"kind": "timer", "seconds": mins * 60,
                                                    "ok_say": "Focus timer for %d minutes. Stay on it." % mins, "fail_say": "I couldn't start the timer."}}
    m = re.search(r"\bsubnet\b.*?(\d{1,3}(?:\.\d{1,3}){3}/\d{1,2})", raw)
    if m:
        r = subnet(m.group(1))
        return _say(r or "That isn't a valid subnet.")
    m = re.search(r"\b(?:calculate|what is|what's|compute)\b\s+(.+)$", t)
    if m and re.search(r"[\d]", m.group(1)) and not re.search(r"[a-wyz]{4,}", re.sub(r"\b(percent|plus|minus|times|divided|by|into|of|binary|hex|hexadecimal|decimal|to|in)\b", "", m.group(1))):
        r = calc(m.group(1))
        if r is not None:
            return _say("That is " + r + ".")
    return None


# ------------------------------------------------------------------------------------------------ course assignment coach
# Internshala "Cyber Security with AI" labs (modules 3 to 6). The coach gives the steps and the report skeleton;
# you do the lab on your own machine and log what you really found, so the report holds your own results.
MODULES = {
    3: ("Reconnaissance and information gathering",
        ["Pick a target you are allowed to look at, such as a site you own or a practice site.",
         "Passive only: whois, nslookup or dig for DNS records, and crt.sh for certificate names.",
         "Look up the site on Wayback Machine, Shodan and Google dorks such as site: and filetype:.",
         "Note technologies with Wappalyzer or whatweb, plus emails and social pages found publicly.",
         "Write what you found, where you found it, and why it matters to an attacker."]),
    4: ("VAPT of testphp.vulnweb.com",
        ["Say in the report that the site is a deliberately vulnerable demo, and name your lab setup.",
         "nmap -sV testphp.vulnweb.com for ports and services. Save the output.",
         "nikto -h http://testphp.vulnweb.com for the automated scan. Save the output.",
         "Burp Suite: proxy the browser, then test the search, login and cart pages for SQL injection, XSS and CSRF.",
         "Map each finding to an OWASP Top 10 category, a CWE number and a CVE if one applies.",
         "Write the report: executive summary, method, findings, risk rating, and fixes in order of severity."]),
    5: ("SQL injection on DVWA",
        ["Run DVWA in a local lab, for example in Docker, and set security to low first.",
         "Test the SQL Injection page by hand and write down what you tried and what came back.",
         "Cover the types: error based, union based, blind boolean, and time based blind.",
         "Run sqlmap against your own DVWA with your session cookie, and save the commands and output.",
         "Show the login bypass idea and GET versus POST parameter tampering.",
         "Report the impact, then the fix: parameterised queries, least privilege, validation."]),
    6: ("Client side attacks on DVWA",
        ["Use DVWA at low, then medium and high, to see how each defence changes the result.",
         "XSS: test reflected, stored and DOM based pages. Describe each with a harmless proof such as an alert box.",
         "CSRF: show how a forged request changes the password page, and why anti-CSRF tokens stop it.",
         "Headers: check the response in Burp or browser tools for Content-Security-Policy, X-Content-Type-Options, X-Frame-Options.",
         "Brute force: use the DVWA brute force page with a small wordlist, and note how lockout or rate limiting would stop it.",
         "PII: list any personal data exposed and the legal duty to protect it, for example the DPDP Act 2023 in India.",
         "Add remediation, a short awareness handout, and responsible disclosure steps. Then build the slides."]),
}
FINDINGS_KEY = "assign"


def _assign():
    return _s().setdefault(FINDINGS_KEY, {"module": 6, "findings": []})


def _module_from(t):
    m = re.search(r"\bmodule\s*(\d)\b", t)
    return int(m.group(1)) if m and int(m.group(1)) in MODULES else None


def assign_report(a):
    title = MODULES.get(a["module"], ("Assignment",))[0]
    lines = ["# %s" % title, "", "Author: Sai Jyothish M S", "Date: %s" % datetime.date.today().strftime("%d %B %Y"), "",
             "## 1. Executive summary", "Write 3 to 5 sentences: what you tested, the main risks, and the top fix.", "",
             "## 2. Scope and lab setup", "Target, tools and versions, and a line that testing was done only in an authorised lab.", "",
             "## 3. Method", "\n".join("- " + x for x in MODULES.get(a["module"], ("", []))[1]), "", "## 4. Findings", ""]
    if not a["findings"]:
        lines.append("(No findings logged yet. Say: log finding, then describe it.)")
    for i, f in enumerate(a["findings"], 1):
        lines += ["### Finding %d: %s" % (i, f["title"]), "- Evidence: add your screenshot or command output here.",
                  "- Impact: what an attacker could do.", "- Fix: %s" % (f.get("fix") or "add a recommendation."), ""]
    lines += ["## 5. Recommendations in priority order", "List fixes from highest to lowest severity.", "",
              "## 6. Conclusion and responsible disclosure", "Summarise, and state how you would report this to the owner.", ""]
    return "\n".join(lines)


def assign_parse(raw, t):
    a = _assign()
    m = _module_from(t)
    if m and re.search(r"\b(assignment|lab|project|help|steps|guide)\b", t):
        a["module"] = m
        _save()
        title, steps = MODULES[m]
        return _say("Module %d, %s. " % (m, title) + " ".join("Step %d. %s" % (i + 1, s) for i, s in enumerate(steps)) +
                    " Do the lab yourself, then say log finding for each real result, and finally write my report.")
    mm = re.search(r"\blog (?:a )?finding\b\s*:?\s*(.+)$", raw, re.I)
    if mm:
        txt = mm.group(1).strip(" .")
        fix = next((v for k, v in REMEDIATION.items() if k in txt.lower()), "")
        a["findings"].append({"title": txt[:120], "fix": fix})
        _save()
        return _say("Logged finding %d: %s.%s" % (len(a["findings"]), txt[:80], (" Fix noted: " + fix) if fix else ""))
    if re.search(r"\b(clear|reset) (my )?findings\b", t):
        a["findings"] = []
        _save()
        return _say("Findings cleared.")
    if re.search(r"\b(write|make|save|build)\b.*\b(assignment|lab) report\b|\bwrite my report\b", t):
        return {"say": "Report skeleton saved to Downloads. Add your screenshots and output, and put it in your own words.", "ask": False,
                "action": {"kind": "save_note", "name": "module_%d_report.md" % a["module"], "text": assign_report(a)}}
    return None


_old_parse = parse


def parse(raw, t):
    return assign_parse(raw, t) or _old_parse(raw, t)
