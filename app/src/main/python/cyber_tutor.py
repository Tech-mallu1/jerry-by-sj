"""Cyber-security tutor for Jerry: six staged lessons, each followed by a three-question quiz.
Pure Python, English. Defensive and educational content only. Progress lives in the memory store."""
import re

STAGES = [
    {
        "title": "Foundations",
        "lesson": (
            "Stage 1, foundations. Security rests on three goals, the CIA triad: confidentiality, "
            "meaning only the right people can read data; integrity, meaning data is not changed without "
            "permission; and availability, meaning systems work when needed. A vulnerability is a weakness, "
            "a threat is something that could exploit it, and risk is the chance and the damage together. "
            "Good defence layers many controls, so one failure does not break everything. That is called "
            "defence in depth."),
        "quiz": [
            ("What does the I in the CIA triad stand for?",
             ["Identity", "Integrity", "Internet"], 1,
             "Integrity means data is not altered without permission."),
            ("A weakness that could be exploited is called a what?",
             ["Threat", "Vulnerability", "Patch"], 1,
             "A vulnerability is the weakness; a threat is what might exploit it."),
            ("Using many layers of controls is called?",
             ["Defence in depth", "Single sign on", "Port forwarding"], 0,
             "Layering controls means one failure does not break everything."),
        ],
    },
    {
        "title": "Networking and Linux",
        "lesson": (
            "Stage 2, networking and Linux. Data travels in layers. IP addresses find machines, TCP gives "
            "reliable connections, and ports pick the service: 80 is web, 443 is secure web, 22 is SSH. "
            "DNS turns names into addresses, so attacks on DNS redirect people. On Linux, learn ls, cd, "
            "cat, grep and chmod, and remember that file permissions decide who can read, write or run a "
            "file. Learn to read the output of ping, traceroute and netstat before you learn any tool."),
        "quiz": [
            ("Which port is normally used for secure web traffic?",
             ["80", "443", "22"], 1, "Port 443 is HTTPS."),
            ("What does DNS do?",
             ["Encrypts files", "Turns names into IP addresses", "Blocks viruses"], 1,
             "DNS maps names such as a website to its IP address."),
            ("Which Linux command changes file permissions?",
             ["chmod", "grep", "ping"], 0, "chmod sets who can read, write or run a file."),
        ],
    },
    {
        "title": "Web and app security",
        "lesson": (
            "Stage 3, web security. Most web attacks come from trusting user input. In SQL injection, "
            "input is treated as database commands, and the fix is parameterised queries. In cross site "
            "scripting, input becomes a script in another user's browser, and the fix is output encoding. "
            "Weak login handling is another big one: use hashed passwords, rate limits and multi factor "
            "authentication. The OWASP Top 10 is the standard list to study. Practise only on legal labs "
            "such as OWASP Juice Shop, which you run yourself."),
        "quiz": [
            ("The best fix for SQL injection is?",
             ["Parameterised queries", "A bigger server", "Hiding the login page"], 0,
             "Parameterised queries keep input as data, never as commands."),
            ("Cross site scripting runs a script where?",
             ["In the database", "In another user's browser", "In the router"], 1,
             "XSS makes the victim's browser run attacker script."),
            ("Which list names the most common web risks?",
             ["OWASP Top 10", "ISO 9000", "The Yellow Pages"], 0,
             "OWASP Top 10 is the standard awareness list."),
        ],
    },
    {
        "title": "Defence and SOC",
        "lesson": (
            "Stage 4, defence and the security operations centre. Logs are the memory of a system. A SIEM "
            "gathers logs from many places so an analyst can search and raise alerts. An IDS watches for "
            "bad patterns, and an IPS can also block them. Incident response has steps: prepare, detect, "
            "contain, eradicate, recover, then learn from it. Contain first, so the problem stops "
            "spreading, and write down everything you do."),
        "quiz": [
            ("What does a SIEM do?",
             ["Collects and correlates logs", "Prints reports only", "Charges phones"], 0,
             "A SIEM gathers logs from many sources and raises alerts."),
            ("Which can also block attacks, not just detect?",
             ["IDS", "IPS", "DNS"], 1, "An IPS is an intrusion prevention system, it blocks."),
            ("During an incident, what usually comes before eradication?",
             ["Containment", "Celebration", "Deleting the logs"], 0,
             "Contain the incident first so it stops spreading."),
        ],
    },
    {
        "title": "Digital forensics",
        "lesson": (
            "Stage 5, digital forensics. The first rule is do not change the evidence. Work on a copy, a "
            "forensic image, and prove it matches the original with a hash such as SHA 256. Keep a chain of "
            "custody, a record of who held the evidence and when. Collect the most volatile data first: "
            "memory, then running processes and network connections, then disk. A write blocker stops a "
            "drive from being changed while you read it."),
        "quiz": [
            ("How do you prove an image matches the original drive?",
             ["Compare hashes", "Compare file names", "Ask the owner"], 0,
             "Matching hash values show the copy is identical."),
            ("What is a chain of custody?",
             ["A record of who handled the evidence", "A type of malware", "A backup tool"], 0,
             "It records every person who held the evidence and when."),
            ("Which data should be collected first?",
             ["Volatile data like memory", "Old photos", "Installed fonts"], 0,
             "Volatile data vanishes at power off, so it comes first."),
        ],
    },
    {
        "title": "Cryptography and career",
        "lesson": (
            "Stage 6, cryptography and your career. A hash is a one way fingerprint, used for integrity and "
            "password storage. Symmetric encryption, like AES, uses one shared key and is fast. Asymmetric "
            "encryption, like RSA, uses a public and a private key, and is used to share keys and to sign. "
            "TLS combines these to protect websites. For a career, build a home lab, write up what you "
            "learn, and aim for entry certificates such as Security Plus or the Google Cybersecurity "
            "certificate. Well done for reaching the last stage."),
        "quiz": [
            ("Which kind of encryption uses a public and a private key?",
             ["Symmetric", "Asymmetric", "Hashing"], 1, "Asymmetric uses a key pair."),
            ("AES is an example of what?",
             ["Symmetric encryption", "A hash", "A firewall"], 0, "AES uses one shared key."),
            ("A hash is mainly used for?",
             ["Integrity checks", "Sending emails", "Cooling servers"], 0,
             "A hash is a fingerprint, so changes can be detected."),
        ],
    },
]

PASS = 2
_L = ["a", "b", "c"]
_ORD = {"first": 0, "one": 0, "1": 0, "second": 1, "two": 1, "2": 1, "third": 2, "three": 2, "3": 2}
_ctx = {"stage": 0, "quiz": None, "qi": 0, "score": 0}      # stage is 0-based; quiz is a stage index or None
_store = {}


def bind(store):
    """Attach the persistent dict (memory store) that keeps progress."""
    global _store
    _store = store if store is not None else {}


def _done():
    return sorted(set(int(x) for x in _store.get("done", [])))


def current_stage():
    d = _done()
    return min(len(d), len(STAGES) - 1) if len(d) < len(STAGES) else len(STAGES) - 1


def _save():
    try:
        import memory
        memory.save()
    except Exception:
        pass


def lesson(stage=None):
    if stage is None:
        stage = current_stage()
    stage = max(0, min(len(STAGES) - 1, stage))
    _ctx["stage"] = stage
    _ctx["given"] = True
    return STAGES[stage]["lesson"] + " Say quiz me when you are ready."


def progress():
    d = _done()
    if not d:
        return "You haven't finished a stage yet. Say teach me cyber security to begin."
    if len(d) >= len(STAGES):
        return "You finished all six stages. Say cyber stage and a number to revisit any of them."
    return "You finished %d of %d stages. Next is stage %d, %s." % (
        len(d), len(STAGES), len(d) + 1, STAGES[len(d)]["title"])


def parse(raw, t):
    """Return None, or {"say": text, "ask": bool}. ask=True means a quiz is running (Jerry waits for an answer)."""
    cyber = re.search(r"\b(cyber|cybersecurity|security tutor|hacking course)\b", t) is not None
    if cyber and re.search(r"\b(progress|how far|stages done)\b", t):
        return {"say": progress(), "ask": False}
    m = re.search(r"\b(?:cyber\w*|security)\s+(?:lesson\s+|stage\s+)(\d)\b", t) or re.search(r"\bstage (\d)\b", t)
    if cyber and m and 1 <= int(m.group(1)) <= len(STAGES):
        return {"say": lesson(int(m.group(1)) - 1), "ask": False}
    if cyber and re.search(r"\b(teach|lesson|learn|tutor|study|start|continue|next)\b", t):
        return {"say": lesson(), "ask": False}
    if re.search(r"\bquiz me\b|\bstart (?:the )?quiz\b|\btest me\b", t) and (cyber or _lesson_given()):
        return start_quiz()
    if re.search(r"\b(repeat|again)\b.*\blesson\b|\blesson\b.*\bagain\b", t) and _lesson_given():
        return {"say": lesson(_ctx["stage"]), "ask": False}
    return None


def _lesson_given():
    return _ctx.get("given", False)


def start_quiz():
    _ctx["quiz"] = _ctx["stage"]
    _ctx["qi"] = 0
    _ctx["score"] = 0
    return {"say": "Quiz on stage %d. Answer with a, b or c. %s" % (_ctx["stage"] + 1, _ask_text()), "ask": True}


def _ask_text():
    q, opts, _, _ = STAGES[_ctx["quiz"]]["quiz"][_ctx["qi"]]
    return "Question %d. %s %s." % (_ctx["qi"] + 1, q, ". ".join("%s, %s" % (_L[i], o) for i, o in enumerate(opts)))


def active():
    return _ctx["quiz"] is not None


def cancel():
    _ctx["quiz"] = None


def _pick(t, opts):
    words = t.split()
    if len(words) <= 4:
        for w in words:
            if w in _L:
                return _L.index(w)
            if w in _ORD:
                return _ORD[w]
    best, bi = 0, None
    tw = set(words)
    for i, o in enumerate(opts):
        ow = set(re.findall(r"[a-z0-9]+", o.lower()))
        n = len(tw & ow)
        if n > best:
            best, bi = n, i
    return bi


def answer(raw, t):
    """Handle one spoken answer during the quiz. Returns {"say": text, "done": bool}."""
    if re.search(r"\b(stop|cancel|quit|exit|skip)\b", t):
        cancel()
        return {"say": "Okay, quiz stopped. Say quiz me whenever you want to try again.", "done": True}
    st = _ctx["quiz"]
    q, opts, right, why = STAGES[st]["quiz"][_ctx["qi"]]
    pick = _pick(t, opts)
    if pick is None:
        return {"say": "Say a, b or c. " + _ask_text(), "done": False}
    if pick == right:
        _ctx["score"] += 1
        fb = "Correct. " + why
    else:
        fb = "Not quite. The answer is %s, %s. %s" % (_L[right], opts[right], why)
    _ctx["qi"] += 1
    if _ctx["qi"] < len(STAGES[st]["quiz"]):
        return {"say": fb + " " + _ask_text(), "done": False}
    score, total = _ctx["score"], len(STAGES[st]["quiz"])
    _ctx["quiz"] = None
    best = _store.setdefault("best", {})
    best[str(st + 1)] = max(int(best.get(str(st + 1), 0)), score)
    if score >= PASS:
        d = set(_done())
        d.add(st)
        _store["done"] = sorted(d)
        _save()
        tail = (" Stage %d complete." % (st + 1)) + (
            " You finished the whole course." if len(d) >= len(STAGES)
            else " Say next cyber lesson for stage %d." % (st + 2))
        _ctx["stage"] = min(st + 1, len(STAGES) - 1)
    else:
        _save()
        tail = " Let's go over it once more. Say repeat the lesson, then quiz me."
    return {"say": "%s You scored %d out of %d.%s" % (fb, score, total, tail), "done": True}
