"""Daily resume refresh + beginner job applications in the Naukri, LinkedIn, Indeed and Apna apps (cyber security / digital forensics roles)."""
import re

TITLES = ["Digital Forensic Analyst", "Junior Digital Forensic Examiner", "Cyber Forensic Analyst", "Cyber Forensics Intern",
          "Cyber Security Analyst", "SOC Analyst Trainee", "Information Security Analyst", "Incident Response Analyst",
          "Mobile Forensics Analyst", "Forensic Associate", "Cyber Crime Investigator", "Security Analyst Intern"]
KEYWORDS = ["digital forensics", "cyber forensics", "cyber security fresher", "soc analyst fresher", "forensic analyst", "mobile forensics"]
SKILLS = ["Digital Evidence Analysis", "Chain of Custody", "FTK Imager", "Cellebrite UFED", "Physical Analyzer", "MOBILedit", "Magnet AXIOM",
          "X-Ways", "DVR Examiner", "Nmap", "Linux", "Forensic Report Writing"]


def parse(raw):
    t = " ".join(raw.lower().replace("?", " ").replace("!", " ").split())
    if re.search(r"\b(?:choose|select|pick|change|upload)\s+(?:a\s+|my\s+|the\s+|new\s+)?resume\b", t) and not re.search(r"\b(?:skill|title|summary)\b", t):
        return {"kind": "resume_pick"}
    ap = re.search(r"\bapply\b.*\b(?:jobs?|internships?|naukr\w*|linkedin|indeed|apna)\b|\b(?:job ?hunt\w*|jobs? ?hunt\w*|hunt(?:ing)? (?:for )?(?:the )?jobs?|auto apply|start applying)\b", t)
    up = re.search(r"\b(?:update|refresh)\s+(?:my\s+)?(?:resume|profile)(?:\s+(?:on|in)\s+(?:naukr\w*|linkedin|indeed|apna|both|all))?\s*$", t) or \
        re.search(r"\b(?:update|refresh)\s+(?:my\s+)?(?:resume|profile)\s+(?:on|in)\s+(?:naukr\w*|linkedin)", t)
    if not (ap or up):
        return None
    site = "naukri" if re.search(r"naukr", t) else "linkedin" if "linkedin" in t else "indeed" if "indeed" in t else "apna" if re.search(r"\bapna\b", t) else "both"
    only_update = not ap
    return {"kind": "job_hunt", "site": site, "apply": not only_update}


def say(a):
    if a.get("kind") == "resume_pick":
        return "Choose the resume file you want Jerry to upload."
    s = {"naukri": "Naukri", "linkedin": "LinkedIn", "indeed": "Indeed", "apna": "Apna", "both": "Naukri, LinkedIn, Indeed and Apna"}[a["site"]]
    if a["apply"]:
        return "Starting. I'll update your resume on %s, then apply to beginner cyber and forensic roles. Keep the phone unlocked." % s
    return "Updating your resume on %s." % s
