"""Career helpers for Jerry: resume voice commands, job searches, job filtering and news briefings.
Pure Python. The phone-side work (resume file, PDF, opening links, fetching RSS) is done in Kotlin."""
import re
from urllib.parse import quote, quote_plus

FEEDS = {
    "tech": "Latest tech news",
    "cyber": "Cybersecurity news",
    "forensics": "Digital forensics news",
}
DEFAULT_JOB = "Cyber Security Analyst"


def _after(raw, pattern):
    m = re.search(pattern, raw, flags=re.I)
    return m.group(1).strip(" .,") if m else ""


def _title(s):
    return s.title() if s and s == s.lower() else s


def linkedin_jobs_url(keyword, location="India"):
    # f_TPR=r86400: last 24 hours. f_E=1,2: internship and entry level.
    return ("https://www.linkedin.com/jobs/search/?keywords=%s&location=%s&f_TPR=r86400&f_E=1%%2C2"
            % (quote(keyword), quote(location)))


def naukri_url(keyword, years=0):
    slug = re.sub(r"[^a-z0-9]+", "-", keyword.lower()).strip("-") or "cyber-security"
    return "https://www.naukri.com/%s-jobs?experience=%d" % (slug, years)


def parse(raw, t):
    """Returns None, or a dict: {"screen": "jobs"} or {"action": {...}, "say": "...", "ok": "..."}."""
    w = " " + t + " "

    # ---- resume
    m = _after(raw, r"\b(?:add|include)\s+(?:a\s+|the\s+)?skills?\s+(.+)$")
    if m:
        return {"action": {"kind": "resume", "op": "add_skill", "value": _title(m)}}
    m = _after(raw, r"\b(?:remove|delete)\s+(?:the\s+)?skills?\s+(.+)$")
    if m:
        return {"action": {"kind": "resume", "op": "remove_skill", "value": _title(m)}}
    m = _after(raw, r"\b(?:update|set|change)\s+(?:my\s+)?(?:resume\s+)?summary\s*(?:to|as|:)?\s+(.+)$")
    if m:
        return {"action": {"kind": "resume", "op": "summary", "value": m}}
    m = _after(raw, r"\b(?:update|set|change)\s+(?:my\s+)?(?:resume\s+)?(?:title|role|headline)\s*(?:to|as|:)?\s+(.+)$")
    if m:
        return {"action": {"kind": "resume", "op": "title", "value": _title(m)}}
    if re.search(r"\b(export|generate|make|create|save)\b.*\bresume\b", t) or "resume pdf" in t:
        return {"action": {"kind": "resume", "op": "export"}}
    if re.search(r"\b(read|show|what is in|what's in|tell me)\b.*\b(my )?resume\b", t):
        return {"action": {"kind": "resume", "op": "read"}}

    # ---- jobs
    if re.search(r"\b(filter|analy[sz]e|shortlist|score)\b.*\bjobs?\b", t):
        return {"screen": "jobs"}
    if ("naukri" in t or "linkedin" in t or "cybersecurity jobs" in t or "cyber security jobs" in t) and \
            re.search(r"\b(search|find|look for|show|open)\b", t) and ("job" in t or "naukri" in t and "search" in t):
        kw = _after(raw, r"\bfor\s+(.+?)(?:\s+(?:jobs?|roles?|positions?))?$") or DEFAULT_JOB
        kw = re.sub(r"(?i)\b(jobs?|on linkedin|on naukri|fresher|freshers)\b", "", kw).strip() or DEFAULT_JOB
        if "naukri" in t:
            return {"action": {"kind": "open_url", "url": naukri_url(kw, 0), "site": "Naukri", "keyword": kw}}
        return {"action": {"kind": "open_url", "url": linkedin_jobs_url(_title(kw)), "site": "LinkedIn", "keyword": _title(kw)}}

    # ---- LinkedIn cyber / forensic facts (opens the hashtag feed and reads headlines)
    if re.search(r"\blinkedin\b.*\b(cyber|forensic)", t) or "forensic facts" in t or "cyber facts" in t:
        tag, feed = ("digitalforensics", "forensics") if "forensic" in t else ("cybersecurity", "cyber")
        return {"action": {"kind": "news", "feed": feed, "open": "https://www.linkedin.com/feed/hashtag/%s/" % tag}}

    # ---- news
    if "news" in t or "headlines" in t:
        if "forensic" in t:
            return {"action": {"kind": "news", "feed": "forensics"}}
        if re.search(r"\b(cyber|cybersecurity|security|infosec|hacking|ransomware)\b", t):
            return {"action": {"kind": "news", "feed": "cyber"}}
        if re.search(r"\b(tech|technology|latest|today|summari[sz]e|headlines)\b", t) or t.strip() in ("news", "the news"):
            return {"action": {"kind": "news", "feed": "tech"}}
    return None


# ---------------------------------------------------------------- job filtering on the screen
TARGET = ["cyber", "soc ", " soc", "forensic", "security", "vapt", "infosec", "incident", "dfir", "penetration",
          "threat", "malware", "analyst"]
STRONG = ["forensic", "soc", "vapt", "dfir", "cyber", "penetration", "incident"]
REJECT_WORDS = ["director", "vp ", "vice president", "head of", "principal", "senior", "sr.", "lead ", "manager", "architect"]
FRIENDLY = ["fresher", "freshers", "entry level", "entry-level", "intern", "trainee", "junior", "0-", "0 -", "remote",
            "hybrid", "kerala", "thiruvananthapuram", "trivandrum", "kochi", "cochin", "work from home"]


def _min_years(block):
    """Smallest experience the posting asks for, or None."""
    m = re.search(r"(\d+)\s*(?:-|–|to)\s*(\d+)\s*(?:yrs?|years?)", block)
    if m:
        return int(m.group(1))
    m = re.search(r"(\d+)\s*\+\s*(?:yrs?|years?)", block)
    if m:
        return int(m.group(1))
    m = re.search(r"(\d+)\s*(?:yrs?|years?)", block)
    return int(m.group(1)) if m else None


def analyze_jobs(nodes, max_years=2):
    """nodes: the screen snapshot (list of dicts with "t" text). Returns [(title, snippet, score)] best first."""
    texts = []
    for n in nodes:
        s = (n.get("t") or n.get("d") or "").strip()
        if s:
            texts.append(s)
    out, seen = [], set()
    for i, line in enumerate(texts):
        low = " " + line.lower() + " "
        if not (10 <= len(line) <= 90) or not any(k in low for k in TARGET):
            continue
        block = " | ".join(texts[i:i + 4])
        bl = block.lower()
        if any(r in bl for r in REJECT_WORDS):
            continue
        yrs = _min_years(bl)
        if yrs is not None and yrs > max_years:
            continue
        key = line.lower()
        if key in seen:
            continue
        seen.add(key)
        score = 1
        if any(k in low for k in STRONG):
            score += 2
        if any(f in bl for f in FRIENDLY):
            score += 2
        if yrs is not None and yrs <= 1:
            score += 1
        out.append((line, block, score))
    out.sort(key=lambda r: -r[2])
    return out[:5]
