"""Instagram voice commands for Jerry.

Everything here turns a spoken sentence into a list of small screen steps (see Teach.kt / IgSteps.kt / IgBulk.kt) that Kotlin runs
through screen access. Button names are the ones Instagram gives its buttons today; if a version names one differently Jerry says
which button it could not find.

Some commands work anywhere ("follow all", "like all", "stop instagram"). The rest are only understood when the sentence says
Instagram ("instagram reels") or when an Instagram command was used in the last 15 minutes ("Instagram mode"), so ordinary phrases such
as "home" or "search" keep their normal meaning.
"""
import re
import time

PKG = "com.instagram.android"
_MODE = {"until": 0.0}
_NUMW = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "fifteen": 15, "twenty": 20,
         "thirty": 30, "forty": 40, "fifty": 50, "hundred": 100}


def activate(seconds=900):
    _MODE["until"] = time.time() + seconds


def deactivate():
    _MODE["until"] = 0.0


def is_active():
    return time.time() < _MODE["until"]


def _t(raw):
    return " ".join(re.sub(r"[.,!?\"]", " ", raw.lower().replace("’", "'")).split())


def _num(s, default=0):
    s = (s or "").strip()
    if s.isdigit():
        return int(s)
    return _NUMW.get(s, default)


def _name(s):
    s = " " + s.strip() + " "
    s = s.replace(" underscore ", "_").replace(" dot ", ".").replace(" at the rate of ", "@")
    return s.strip().lstrip("@")


def S(k, **kw):
    d = {"k": k}
    d.update(kw)
    return d


def tap(*labels, exact=False, hold=0, wait=None, optional=False, mx=None, region=""):
    d = S("click_any", labels=list(labels), exact=exact)
    if region:
        d["region"] = region
    if hold:
        d["hold"] = hold
    if wait:
        d["wait"] = wait
    if optional:
        d["optional"] = True
    if mx:
        d["max"] = mx
    return d


def typ(text):
    return S("type", text=text)


def pause(ms=1200):
    return S("wait", ms=ms)


TABS = {
    "home": tap("Home", exact=True, region="bottom"),
    "search": tap("Search and explore", "Search", exact=True, region="bottom"),
    "reels": tap("Reels", exact=True, region="bottom"),
    "messages": tap("Messages", "Direct messages", "Message", exact=True, region="bottom"),
    "profile": tap("Profile", exact=True, region="bottom"),
    "create": tap("Create", "New post", "Create new", exact=True, region="bottom"),
    "notifications": tap("Notifications", "Activity", exact=True, region="bottom"),
}
TAB_WORDS = {"home": "home", "home feed": "home", "feed": "home", "reels": "reels", "reel": "reels", "messages": "messages", "message": "messages",
             "dms": "messages", "dm": "messages", "inbox": "messages", "direct": "messages", "direct messages": "messages", "chats": "messages",
             "search": "search", "explore": "search", "search and explore": "search", "profile": "profile", "my profile": "profile",
             "notifications": "notifications", "activity": "notifications", "create": "create", "new post": "create"}
TAB_SAY = {"home": "Instagram home.", "reels": "Reels.", "messages": "Messages.", "search": "Search.", "profile": "Your profile.",
           "notifications": "Notifications.", "create": "Create."}


def bulk(mode, cap=0, scroll=True, dry=False, kw=None, **extra):
    d = S("ig_bulk", mode=mode, scroll=scroll, dry=dry)
    if cap:
        d["cap"] = cap
    if kw:
        d["kw"] = kw
    d.update(extra)
    return d


def _act(steps, say, done="Done.", **extra):
    a = {"kind": "insta", "steps": steps, "done_say": done}
    a.update(extra)
    return {"action": a, "say": say}


def _opened(steps, first):
    """Add the 'open Instagram' step in front unless Instagram mode is on and this is not the first command."""
    if first or not is_active():
        return [S("open", pkg=PKG)] + steps
    return steps


def hashtags(niche):
    """A few hashtags built from the niche words (no AI: simple rules)."""
    words = [w for w in re.findall(r"[a-z0-9]+", niche.lower()) if w not in ("and", "the", "for", "about", "a", "an", "of", "on", "in", "my", "with", "to")]
    base = {"tech": ["technology", "gadgets", "techtips", "innovation"], "cybersecurity": ["infosec", "hacking", "cyber", "privacy", "security"],
            "android": ["androidapps", "androiddev", "smartphone", "mobiletech"], "travel": ["wanderlust", "explore", "traveldiaries"],
            "food": ["foodie", "instafood", "yummy"], "fitness": ["workout", "gymlife", "fitfam"], "music": ["musiclover", "newmusic"],
            "kerala": ["keralagram", "godsowncountry", "mallu", "keralatourism"], "coding": ["programming", "developer", "codinglife"],
            "ai": ["artificialintelligence", "machinelearning", "aitools"]}
    tags = []
    for w in words:
        tags.append(w)
        tags += base.get(w, [])
    seen = []
    for x in tags + ["reels", "explore"]:
        if x not in seen:
            seen.append(x)
    return " ".join("#" + x for x in seen[:12])


def caption(desc):
    d = desc.strip().rstrip(".")
    d = d[:1].upper() + d[1:]
    return "%s. What do you think? Tell me in the comments." % d


def _like_feed(cap, fav=False):
    st = [TABS["home"], tap("Instagram", "Home", wait=1200, optional=True),
          tap("Favorites" if fav else "Following", exact=True, wait=2500, optional=True),
          bulk("like", cap=cap or 15, scroll=True, until_liked=True)]
    return st


def parse(raw):
    """Spoken sentence -> {"action": {...}, "say": "...", "confirm": "..."?} or None."""
    t = _t(raw)
    t = re.sub(r"^(?:hey |ok |okay )?(?:jerry )?(?:please |can you |could you |will you |would you )*", "", t).strip()
    t = re.sub(r"\s+please$", "", t)
    if not t:
        return None
    ig = bool(re.search(r"\b(?:instagram|insta|ig)\b", t))
    if re.fullmatch(r"(?:close|exit|leave|quit|stop using) (?:the )?(?:instagram|insta)(?: app)?|(?:i am|i'm) done with (?:instagram|insta)", t):
        deactivate()
        return None
    if re.fullmatch(r"(?:open|launch|start) (?:the )?(?:instagram|insta)(?: app)?", t):
        activate()
        return None
    core = re.sub(r"\b(?:on|in|at|of|from|to|into)\s+(?:the\s+)?(?:instagram|insta|ig)(?:\s+app)?\b", " ", t)
    core = re.sub(r"\b(?:instagram|insta|ig)(?:\s+app)?\b", " ", core)
    core = " ".join(core.split())
    live = ig or is_active()
    trailing = bool(re.search(r"\b(?:in|on) (?:the )?(?:instagram|insta)(?: app)?$", t))    # "open reels in instagram", "search lofi in instagram": the planner handles those

    # ---------------- stop / logs / memory (work anywhere)
    if re.fullmatch(r"(?:stop|cancel|end|abort) (?:the )?(?:instagram|insta|following|unfollowing|liking|bulk|bot|job|auto ?like|auto ?follow)(?: job)?(?: now)?", t) or \
       re.fullmatch(r"(?:kill switch|emergency stop|stop all instagram)", t):
        return {"action": {"kind": "ig_stop"}, "say": ""}
    if ig and re.search(r"\b(?:log|history|report)\b", core) and re.match(r"(?:show|read|what(?:'s| is)|tell me|open)", core):
        return {"action": {"kind": "ig_log"}, "say": ""}
    if ig and re.match(r"(?:clear|reset|forget|delete) (?:the |my )?(?:log|memory|history|list)", core):
        return {"action": {"kind": "ig_clear"}, "say": ""}

    # ---------------- bulk actions (work on any screen that has the buttons)
    dry = False
    b = t
    m = re.match(r"^(?:preview|dry run|test run|simulate|show me who you would)\s+(.+)$", b)
    if m:
        dry = True
        b = m.group(1)
    b = re.sub(r"\b(?:on|in) (?:the )?(?:instagram|insta|ig)(?: app)?\b", " ", b)
    b = " ".join(b.split())
    kw = []
    mk = re.search(r"\s+(?:only )?(?:with|if (?:the )?(?:bio|name) (?:has|contains|says)|matching|containing)\s+(?:the )?(?:words? |keywords? )?([a-z0-9 ]+)$", b)
    if mk and re.match(r"^(?:follow|unfollow)", b):
        kw = [w for w in re.split(r"\s+(?:or|and)\s+|,\s*|\s+", mk.group(1).strip()) if w and w not in ("or", "and")]
        b = b[:mk.start()]
    pace = "dry run: nothing is tapped. " if dry else ""
    m = re.fullmatch(r"follow (?:all|everyone|everybody|them all)(?: (?:here|visible|on (?:this )?(?:screen|page)|on screen))", b)
    if m:
        return _act([bulk("follow", scroll=False, dry=dry, kw=kw)], pace + "Following everyone I can see on this screen.", "Done.")
    if re.fullmatch(r"follow (?:all|everyone|everybody|them all)", b):          # top to bottom, then slowly down the list until the end
        return _act([bulk("follow", scroll=True, dry=dry, kw=kw)], pace + "Following from the top, then scrolling down slowly.", "Done.")
    m = re.fullmatch(r"follow (?:all|everyone|everybody)(?: (?:and|then))? (?:keep )?(?:scroll|scrolling|scroll down)(?: down| through| the list)?", b) or \
        re.fullmatch(r"follow (?:all|everyone|everybody) (?:with|and) scrolling", b)
    if m:
        return _act([bulk("follow", scroll=True, dry=dry, kw=kw)], pace + "Following and scrolling down the list.", "Done.")
    m = re.fullmatch(r"follow (\w+)(?: (?:more )?(?:people|accounts|users|of them|persons))?(?: (?:and|then))?(?: (?:keep )?scroll(?:ing)?)?", b)
    if m and _num(m.group(1)) > 0:
        n = _num(m.group(1))
        return _act([bulk("follow", cap=n, scroll=True, dry=dry, kw=kw)], pace + "Following up to %d, scrolling down the list." % n, "Done.")
    m = re.fullmatch(r"follow back (?:all|everyone|everybody)(?: (?:who|that) follow(?:s)? me)?(?: (?:and )?(?:keep )?scroll(?:ing)?)?", b)
    if m:
        return _act([bulk("followback", scroll=True, dry=dry)], pace + "Following back everyone who follows you.", "Done.")
    m = re.fullmatch(r"follow (?:all )?(?:the )?(?:likers|people who liked(?: this post)?|liked by)", b) or re.fullmatch(r"follow everyone who liked (?:this )?(?:post|reel)", b)
    if m:
        return _act([tap("likes", "liked by", "Liked by", exact=False, wait=2200), bulk("follow", scroll=True, dry=dry)], pace + "Opening the likes list and following.", "Done.")
    m = re.fullmatch(r"unfollow (?:all|everyone|everybody)(?: (?:here|on (?:this )?(?:screen|page)|on screen))?", b) or re.fullmatch(r"unfollow (\w+)(?: (?:people|accounts|users))?", b)
    if m and not b.startswith("unfollow non"):
        n = _num(m.group(1)) if m.lastindex else 0
        if n or m.lastindex is None:
            what = "up to %d people" % n if n else "everyone I can see, up to your session limit"
            r = _act([bulk("unfollow", cap=n, scroll=bool(n) or "screen" not in b and "here" not in b and "page" not in b, dry=dry)], pace + "Unfollowing %s." % what, "Done.")
            if not dry:
                r["confirm"] = "That will unfollow %s on this list. Say yes to start, or no to cancel." % what
            return r
    if re.fullmatch(r"unfollow (?:the )?(?:non followers|non-followers|people who don't follow (?:me )?back|people who do not follow (?:me )?back|everyone who doesn't follow (?:me )?back)", b):
        r = {"action": {"kind": "ig_nonfollow", "dry": dry}, "say": pace + "Comparing your saved followers and following lists."}
        if not dry:
            r["confirm"] = "I'll unfollow the accounts that don't follow you back, up to your session limit. Say yes to start, or no to cancel."
        return r
    m = re.fullmatch(r"save (?:my |the )?(followers|following)(?: list)?", b)
    if m:
        which = m.group(1)
        return _act([S("ig_bulk", mode="collect", which=which)], "Reading your %s list. Keep the list open." % which, "Done.")
    if re.fullmatch(r"(?:cancel|withdraw) (?:all )?(?:my )?(?:pending )?follow requests(?: to private accounts)?", b):
        r = _act([bulk("cancel_requests", scroll=True, dry=dry)], pace + "Cancelling pending follow requests.", "Done.")
        if not dry:
            r["confirm"] = "I'll cancel the pending follow requests I can see. Say yes to start, or no to cancel."
        return r
    if re.fullmatch(r"accept (?:all )?(?:the )?(?:my )?follow requests", b) or re.fullmatch(r"accept all(?: of them)?", b) and live:
        return _act([tap("Notifications", "Activity", exact=True, optional=True), tap("Follow requests", wait=2200, optional=True), bulk("accept", scroll=True, dry=dry)],
                    pace + "Accepting follow requests.", "Done.")
    if re.fullmatch(r"(?:delete|decline) (?:all )?(?:the )?(?:my )?follow requests", b):
        r = _act([tap("Follow requests", wait=2200, optional=True), bulk("decline", scroll=True, dry=dry)], pace + "Declining follow requests.", "Done.")
        if not dry:
            r["confirm"] = "I'll delete the follow requests I can see. Say yes to start, or no to cancel."
        return r
    m = re.fullmatch(r"like (?:all|every)(?: (?:the )?(?:posts|post|comments|comment|reels|photos))?(?: (?:on|of|in) (?:this |the )?(?:screen|page|feed|post|hashtag feed|profile))?(?: (?:and )?(?:keep )?scroll(?:ing)?)?", b)
    if m:
        scroll = "scroll" in b or "feed" in b or "comments" in b or "hashtag" in b
        return _act([bulk("like", scroll=scroll, dry=dry)], pace + "Liking what I can see" + (" and scrolling." if scroll else "."), "Done.")
    m = re.fullmatch(r"like (\w+) (?:posts|comments|photos|reels|pictures)(?: (?:and|then))?(?: (?:keep )?scroll(?:ing)?)?", b)
    if m and _num(m.group(1)) > 0:
        n = _num(m.group(1))
        return _act([bulk("like", cap=n, scroll=True, dry=dry)], pace + "Liking %d." % n, "Done.")
    m = re.fullmatch(r"(?:auto ?like|like) (?:all )?(?:my )?(friends|friend'?s?|following|favou?rites?|favou?rite friends|close friends)(?:'s?)? (?:new |latest |recent )?(?:posts?|pictures|photos)(?: (\w+))?", b) or \
        re.fullmatch(r"(?:auto ?like|like) (?:the )?new posts? (?:of|from) (?:my )?(friends|following|favou?rites?)", b)
    if m:
        who = m.group(1)
        n = _num(m.group(2)) if m.lastindex and m.lastindex >= 2 and m.group(2) else 0
        fav = who.startswith("fav") or "close" in who
        return _act(_opened(_like_feed(n, fav), True), pace.replace("dry run: nothing is tapped. ", "") + "Liking the new posts from your %s." % ("favorites" if fav else "friends"),
                    "Done.") if not dry else _act(_opened([TABS["home"], tap("Instagram", "Home", wait=1200, optional=True), tap("Following", exact=True, wait=2500, optional=True),
                                                           bulk("like", cap=n or 15, scroll=True, until_liked=True, dry=True)], True), "Preview of liking new posts.", "Done.")

    # ---------------- everything below needs Instagram in the sentence or Instagram mode
    if not live:
        return None
    c = core
    first = ig and not is_active()

    def go(steps, say, done="Done.", **kw):
        r = _act(_opened(steps, first), say, done, **kw)
        activate()
        return r

    # open instagram / its tabs
    m = re.fullmatch(r"(?:open |go to |show |take me to |switch to |go )?(?:the |my )?(home feed|home|feed|reels|reel|messages|message|dms|dm|inbox|direct messages|direct|chats|search and explore|search|explore|profile|my profile|notifications|activity|create|new post)(?: tab| page| screen| section)?", c)
    verb = bool(re.match(r"(?:open|go to|show|take me to|switch to)\b", c))
    if m and not trailing and m.group(1) in TAB_WORDS and (ig or m.group(1) in ("reels", "reel", "dms", "dm", "inbox", "home feed", "notifications", "new post") or
                                         (verb and m.group(1) not in ("home", "feed", "create", "activity"))):
        k = TAB_WORDS[m.group(1)]
        return go([TABS[k]], TAB_SAY[k])
    if re.fullmatch(r"(?:open|launch|start)", c) and ig:
        return go([TABS["home"]], "Opening Instagram.")
    m = re.fullmatch(r"(?:open |go to )?(?:the )?(?:following|favou?rites) feed", c) or re.fullmatch(r"(?:switch|change) (?:the )?feed to (following|favou?rites)", c)
    if m:
        w = "Favorites" if "favo" in c else "Following"
        return go([TABS["home"], tap("Instagram", "Home", wait=1200, optional=True), tap(w, exact=True, wait=2000)], "%s feed." % w)
    if re.fullmatch(r"(?:open |check )?(?:my )?(?:new )?notifications?(?: tab)?", c) or re.fullmatch(r"check (?:my )?(?:likes|new likes|comments and follows|activity)", c):
        return go([TABS["notifications"]], "Notifications.")
    if re.fullmatch(r"(?:dismiss|close|clear|skip|remove) (?:the |this |all )?(?:pop ?ups?|prompts?|dialogs?|notification prompt)", c):
        return go([tap("Not now", "Not Now", "Skip", "Cancel", "Close", "Maybe later", exact=True)], "Dismissed.")
    if re.fullmatch(r"(?:refresh|reload|update)(?: the)?(?: home)?(?: feed)?", c):
        return go([TABS["home"], S("scroll", dir="up")], "Refreshing.")

    # feed reading and scrolling (scrolling the feed by itself is the normal "scroll down" / "keep scrolling")
    if re.fullmatch(r"(?:read|tell me) (?:this |the )?(?:post|caption)(?: aloud| out loud)?|(?:who posted this|what does (?:this|the) caption say|read the caption)", c):
        return go([S("screen_text", kind="post", n=4)], "")
    m = re.fullmatch(r"read (?:me )?(?:the )?(?:top |first )?(\w+)?\s*comments?(?: aloud| out loud)?", c)
    if m:
        n = _num(m.group(1), 5) or 5
        return go([tap("Comment", "Comments", exact=False, wait=2200, optional=True), S("screen_text", kind="comments", n=n)], "")

    # likes, saves, links
    if re.fullmatch(r"(?:double tap|heart|like)(?: (?:this|it|the post|the reel|this post|this reel))?", c) and c != "like":
        return go([S("dtap")], "Liked.")
    if c in ("like", "like this", "like it", "like the post", "like this post", "like the reel", "like this reel", "like story", "like this story", "like the story"):
        return go([tap("Like", exact=True)], "Liked.")
    if re.fullmatch(r"(?:unlike|remove (?:my )?like)(?: (?:this|it|the post|this post))?", c):
        return go([tap("Unlike", "Liked", exact=True)], "Unliked.")
    m = re.fullmatch(r"save (?:this |the )?(?:post|reel|it)? ?(?:to|in|into) (?:my |the )?(.+?)(?: collection)?", c)
    if m:
        nm = m.group(1)
        return go([tap("Save", "Add to saved", exact=True, hold=800, wait=1800), tap(nm, wait=1500)], "Saving to %s." % nm)
    if re.fullmatch(r"(?:save|bookmark)(?: (?:this|it|the post|this post|the reel|this reel|for later))*", c):
        return go([tap("Save", "Add to saved", exact=True)], "Saved.")
    if re.fullmatch(r"(?:unsave|remove from saved)(?: (?:this|it|the post|this post))?", c):
        return go([tap("Remove from saved", "Remove from Saved", "Saved", exact=True)], "Removed from saved.")
    if re.fullmatch(r"(?:copy|get)(?: the)?(?: (?:post|reel))? link|copy (?:this )?(?:post|reel)(?: link)?|copy the share link", c):
        return go([tap("More", "Options", "More options", exact=True), tap("Link", "Copy link", wait=1200)], "Copied the link.")
    if re.fullmatch(r"(?:save|log|keep|store) (?:the |this )?(?:post |reel )?link(?: to (?:my )?(?:list|file|notes))?", c):
        return go([tap("More", "Options", "More options", exact=True), tap("Link", "Copy link", wait=1200), S("save_clip")], "")
    if re.fullmatch(r"(?:not interested|show less like this|i'm not interested)", c) or re.fullmatch(r"tap not interested", c):
        return go([tap("More", "Options", "More options", exact=True), tap("Not interested", wait=1200)], "Marked not interested.")
    m = re.fullmatch(r"mute (?:this )?(?:account|user|person|posts?|his posts?|her posts?)(?: (?:from|in) (?:the )?feed)?", c)
    if m:
        return go([tap("More", "Options", "More options", exact=True), tap("Mute", wait=1200), tap("Mute posts", "Mute", wait=1200, optional=True)], "Muted.")
    if re.fullmatch(r"unmute (?:this )?(?:account|user|person|posts?)", c):
        return go([tap("Following", exact=True), tap("Mute", wait=1200), tap("Posts", wait=1000, optional=True), tap("Save", "Done", exact=True, optional=True)], "Unmute screen opened.")

    # reels
    if re.fullmatch(r"(?:next|skip|swipe)(?: (?:reel|video|one|post))?|(?:next|skip) (?:this )?reel", c):
        return go([S("scroll", dir="down")], "")
    if re.fullmatch(r"(?:previous|last|go back to the previous|prev)(?: (?:reel|video|one))?", c):
        return go([S("scroll", dir="up")], "")
    if re.fullmatch(r"(?:pause|resume|play|hold)(?: (?:this )?(?:reel|video))?|(?:pause|resume|play) (?:the )?reel", c):
        return go([S("tap_at", x=0.5, y=0.45)], "")
    if re.fullmatch(r"(?:mute|unmute)(?: (?:the )?(?:reel|sound|audio|video))?|turn (?:the )?(?:sound|audio) (?:on|off)(?: on (?:the )?reel)?", c):
        return go([tap("Audio is muted", "Audio is playing", "Mute", "Unmute", "Sound", "Audio", exact=False)], "")
    if re.fullmatch(r"(?:open |show |what is )?(?:the )?(?:song|audio|music|sound)(?: name| page)?(?: of (?:this )?reel)?|which song is this", c):
        return go([tap("Original audio", "Audio", "Music", exact=False, wait=1800), S("screen_text", kind="post", n=3)], "")
    if re.fullmatch(r"use (?:this )?(?:audio|sound|song)(?: for (?:a |my )?(?:new )?reel)?", c):
        return go([tap("Original audio", "Audio", exact=False, wait=2000, optional=True), tap("Use audio", wait=1500)], "Preparing a reel with that sound.")
    if re.fullmatch(r"(?:remix|react to) (?:this )?reel", c):
        return go([tap("More", "Options", "More options", exact=True), tap("Remix", wait=1500)], "Starting a remix.")
    if re.fullmatch(r"(?:download|save to (?:the )?(?:phone|gallery)) (?:this )?(?:reel|video)", c):
        return go([tap("More", "Options", "More options", exact=True), tap("Download", "Save video", wait=1500)], "Downloading if Instagram allows it for this reel.")
    if re.fullmatch(r"report (?:this )?(?:reel|post|account)(?: as)? (?:spam|scam)|report (?:this )?(?:spam|scam)(?: (?:reel|post))?", c):
        return go([tap("More", "Options", "More options", exact=True), tap("Report", wait=1500), tap("Spam", "It's spam", "Scam or fraud", wait=1500, optional=True)], "Reporting it. Check the last screen.")
    m = re.fullmatch(r"(?:share|send)(?: (?:this )?(?:reel|post|it))? (?:to|with) (.+)", c)
    if m:
        people = [p.strip() for p in re.split(r",| and ", m.group(1)) if p.strip()]
        st = [tap("Share", "Send", exact=True, wait=1800)]
        for p in people:
            st += [tap("Search", exact=False, wait=800, optional=True, region="top"), typ(p), pause(1500), tap(p, wait=900)]
        st += [tap("Send", "Send separately", exact=False, wait=1500)]
        return go(st, "Sharing with %s." % ", ".join(people))
    if re.fullmatch(r"(?:copy )?(?:the )?(?:reel|post) link", c):
        return go([tap("Share", "Send", exact=True, wait=1800), tap("Copy link", "Link", wait=1000)], "Copied the link.")
    if re.fullmatch(r"(?:open )?(?:the )?comments?(?: section)?|comment(?:s)? (?:on )?(?:this )?(?:reel|post)?", c):
        return go([tap("Comment", "Comments", exact=False)], "Comments.")

    # stories
    if re.fullmatch(r"(?:open|play|watch|show)(?: (?:the )?(?:first|next|an?))?(?: unread| unseen| new)? stor(?:y|ies)(?: tray)?", c):
        return go([TABS["home"], tap("unseen", "Your story", "story", exact=False, wait=2000)], "Opening a story.")
    if re.fullmatch(r"(?:pause|hold) (?:the |this )?stor(?:y|ies)(?: slide)?", c):
        return go([S("hold", ms=3500, x=0.5, y=0.5)], "")
    if re.fullmatch(r"(?:next|skip)(?: (?:story|slide))?(?: slide)?|next story slide", c) and "reel" not in c and "story" in t:
        return go([S("tap_at", x=0.92, y=0.5)], "")
    if re.fullmatch(r"(?:previous|go back|back) (?:story )?slide|previous story slide", c):
        return go([S("tap_at", x=0.08, y=0.5)], "")
    if re.fullmatch(r"(?:next|skip)(?: (?:person|user|account))'?s? stor(?:y|ies)|next person|next user|skip (?:this )?person", c):
        return go([S("swipe_h", dir="left")], "")
    m = re.fullmatch(r"(?:react|reply)(?: to (?:the |this )?story)? (?:with )?(?:a |an )?(heart|love|fire|laugh|laughing|clap|wow|sad|cry|hundred)(?: emoji)?", c)
    if m:
        em = {"heart": "❤", "love": "❤", "fire": "🔥", "laugh": "😂", "laughing": "😂", "clap": "👏", "wow": "😮", "sad": "😢", "cry": "😢", "hundred": "💯"}[m.group(1)]
        return go([tap(em, exact=False, wait=1200)], "Sent a reaction.")
    m = re.fullmatch(r"(?:reply|respond|send)(?: (?:to|on) (?:the |this )?stor(?:y|ies))? (?:with |saying |message )?(.+)", c)
    if m and "story" in c:
        txt = m.group(1)
        return go([tap("Send message", "Message", "Reply", exact=False, wait=1000), typ(txt), tap("Send", exact=True, wait=1200)], "Replying to the story.")
    m = re.fullmatch(r"(?:vote|choose|pick|answer|select) (?:on |in )?(?:the )?(?:poll|quiz)?(?: with| for)? ?(?:option )?(.+)", c)
    if m and re.search(r"poll|quiz|slider|vote", t):
        return go([tap(m.group(1), exact=False, wait=1200)], "Voted.")
    if re.fullmatch(r"(?:see|show|tap) translation|translate (?:this )?(?:story|post|caption|comment)", c):
        return go([tap("See translation", exact=False)], "Translating.")
    if re.fullmatch(r"(?:who (?:has )?(?:seen|watched|viewed) my stor(?:y|ies)|(?:see|show|open) (?:my )?story (?:viewers|views|seen by))", c):
        return go([tap("Seen by", "Viewers", "Activity", "Views", exact=False, wait=1800), S("screen_text", kind="dm", n=6)], "")
    if re.fullmatch(r"delete (?:this |the |my )?(?:story|story slide)(?: slide)?", c):
        r = go([tap("More", "Options", "More options", exact=True), tap("Delete", wait=1000), tap("Delete", exact=True, wait=1200, optional=True)], "Deleting the story slide.")
        r["confirm"] = "I'll delete this story slide. Say yes to continue, or no to cancel."
        return r

    # messages
    if re.fullmatch(r"(?:show|open|filter)(?: (?:my )?(?:dms|messages|inbox|chats))?(?: to)? unread(?: (?:messages|chats|dms))?|only unread", c):
        return go([TABS["messages"], tap("Unread", exact=True, wait=1500)], "Unread messages.")
    m = re.fullmatch(r"(?:open|show|switch to|go to) (?:the |my )?(primary|general|requests?)(?: (?:folder|tab|messages|inbox))?", c)
    if m:
        f = m.group(1).capitalize().rstrip("s") + ("s" if m.group(1).startswith("request") else "")
        return go([TABS["messages"], tap(f, exact=False, wait=1500)], "%s." % f)
    if re.fullmatch(r"(?:read|tell me)(?: (?:my |the )?(?:latest|last|new|unread))? (?:message|messages|dm|dms)(?: aloud)?|who (?:messaged|sent a message)(?: me)?|read (?:the )?(?:last |latest )?unread(?: messages?)?", c):
        return go([TABS["messages"], S("screen_text", kind="dm", n=4)], "")
    m = re.fullmatch(r"(?:open|show) (?:the )?(?:chat|conversation|messages?) (?:with|from) (.+)", c) or re.fullmatch(r"(?:message|chat with|dm|text) (.+)", c)
    if m and ig and not re.search(r"\bsaying\b", c):
        nm = _name(m.group(1))
        return go([TABS["messages"], tap("Search", exact=False, wait=900, region="top"), typ(nm), pause(1500), tap(nm, wait=1800)], "Opening the chat with %s." % nm)
    m = re.fullmatch(r"(?:send|type|dictate|write)(?: (?:a )?(?:message|dm|text))? (?:saying |that says |to this chat )?(.+)", c) or re.fullmatch(r"(?:send|message)(?: (?:him|her|them))? (.+)", c)
    if m and ig:
        txt = m.group(1)
        return go([tap("Message", "Message…", "Message...", exact=False, wait=900), typ(txt), tap("Send", exact=True, wait=1200)], "Sent.")
    m = re.fullmatch(r"(?:send|record)(?: (?:a )?)?voice (?:note|message)(?: for (\w+) seconds?)?", c)
    if m:
        secs = _num(m.group(1), 5) or 5
        return go([tap("Voice message", "Microphone", "Record", exact=False, hold=secs * 1000 + 500, wait=1500)], "Voice note sent.")
    m = re.fullmatch(r"pin (?:the )?(?:chat|conversation)(?: with)? (.+)", c)
    if m:
        nm = _name(m.group(1))
        return go([TABS["messages"], tap(nm, exact=False, hold=900, wait=1500), tap("Pin", exact=False, wait=1200)], "Pinned %s." % nm)
    if re.fullmatch(r"(?:edit|improve|rewrite) (?:the |this )?(?:message|reply) with meta ai|edit with meta ai", c):
        return go([tap("Edit with Meta AI", exact=False, wait=1500)], "Opening Meta AI editing.")
    m = re.fullmatch(r"(?:ask|tag) meta ai(?: to| about)? ?(.*)", c)
    if m:
        q = m.group(1)
        return go([tap("Message", "Message…", exact=False, wait=800), typ("@Meta AI " + q), tap("Send", exact=True, wait=1500)], "Asking Meta AI.")
    if re.fullmatch(r"(?:delete|clear) (?:all )?(?:the )?(?:my )?message requests?(?: at once)?", c):
        r = go([TABS["messages"], tap("Requests", exact=False, wait=1500), tap("Delete all", wait=1200), tap("Delete", exact=True, wait=1200, optional=True)], "Deleting message requests.")
        r["confirm"] = "I'll delete all your message requests. Say yes to start, or no to cancel."
        return r

    # search
    m = re.fullmatch(r"(?:search|find|look up|look for|search for) (?:for )?(#?[a-z0-9 ._]+?)(?: (?:in|under) (accounts|audio|tags|places|reels|top))?", c)
    if m and ig and not trailing and not re.match(r"^(?:my|the web|google|youtube)", m.group(1)):
        q = _name(m.group(1)) if not m.group(1).startswith("#") else m.group(1).replace(" ", "")
        st = [TABS["search"], tap("Search", exact=False, wait=900, region="top"), typ(q), pause(1200), S("enter")]
        if m.group(2):
            st.append(tap(m.group(2).capitalize(), exact=True, wait=1500))
        return go(st, "Searching for %s." % q)
    m = re.fullmatch(r"(?:show|switch to|open|go to|filter(?: by)?) (?:the )?(top|accounts|audio|tags|places)(?: results| tab)?", c)
    if m:
        return go([tap(m.group(1).capitalize(), exact=True, wait=1500)], "%s." % m.group(1).capitalize())
    m = re.fullmatch(r"ask meta ai (?:in search )?(.+)", c)
    if m:
        return go([TABS["search"], tap("Search", exact=False, wait=900, region="top"), typ(m.group(1)), tap("Ask Meta AI", exact=False, wait=1500)], "Asking Meta AI.")
    m = re.fullmatch(r"(?:open )?(?:the )?(?:top|trending) (?:reel|post)(?: under| for| of)? #?(.+)", c)
    if m:
        tag = "#" + m.group(1).replace(" ", "")
        return go([TABS["search"], tap("Search", exact=False, wait=900, region="top"), typ(tag), pause(1200), S("enter"), tap("Tags", exact=True, wait=1500), tap(tag.lstrip("#"), exact=False, wait=2200), tap("Row 1, Column 1", exact=False, wait=2000)], "Opening the top post of %s." % tag)
    if re.fullmatch(r"clear (?:my )?(?:recent )?search(?:es)?(?: history)?", c):
        return go([TABS["search"], tap("Search", exact=False, wait=900, region="top"), tap("See all", exact=False, wait=1200, optional=True), tap("Clear all", exact=False, wait=1200)], "Clearing search history.")
    m = re.fullmatch(r"follow (?:the )?hashtag #?(.+)", c)
    if m:
        tag = "#" + m.group(1).replace(" ", "")
        return go([TABS["search"], tap("Search", exact=False, wait=900, region="top"), typ(tag), pause(1200), S("enter"), tap("Tags", exact=True, wait=1500), tap(tag.lstrip("#"), exact=False, wait=2200), tap("Follow", exact=True, wait=1200)], "Following %s." % tag)
    if re.fullmatch(r"unfollow (?:the )?hashtag", c):
        return go([tap("Following", exact=True, wait=1200), tap("Unfollow", exact=False, wait=1200)], "Unfollowed the hashtag.")
    m = re.fullmatch(r"(?:open|go to|show|visit)(?: the)?(?: profile of| account of)? (@?[a-z0-9._ ]+?)(?:'s)?(?: profile| account)?", c)
    if m and (ig or re.match(r"(?:open|show|visit|go to) (?:the )?(?:profile|account)", c) or re.search(r"'s (?:profile|account)$", c)) and \
            not re.match(r"^(?:my|the|home|feed|reels?|messages?|search|explore|notifications?|create|app)\b", m.group(1)):
        nm = _name(m.group(1))
        return go([TABS["search"], tap("Search", exact=False, wait=900, region="top"), typ(nm), pause(1500), S("enter"), tap("Accounts", exact=True, wait=1500, optional=True), tap(nm, exact=False, wait=2200)], "Opening %s." % nm)
    m = re.fullmatch(r"(?:do i follow|am i following|is) (@?[a-z0-9._ ]+?)(?: followed)?(?: followed by me)?", c) if ig else None
    if m:
        nm = _name(m.group(1))
        return go([S("ig_followcheck", name=nm)], "")
    if re.fullmatch(r"(?:am i following|do i follow|check if i follow)(?: (?:them|this account|this person|him|her))?|is (?:this account|he|she|this person) followed", c):
        return go([S("ig_followcheck", name="them")], "")
    m = re.fullmatch(r"unfollow (@?[a-z0-9._ ]+)", c)
    if m and ig:
        nm = _name(m.group(1))
        return go([TABS["search"], tap("Search", exact=False, wait=900, region="top"), typ(nm), pause(1500), S("enter"), tap("Accounts", exact=True, wait=1500, optional=True), tap(nm, exact=False, wait=2200),
                   tap("Following", exact=True, wait=1200), tap("Unfollow", exact=False, wait=1200)], "Unfollowed %s." % nm)
    m = re.fullmatch(r"follow (@?[a-z0-9._ ]+)", c)
    if m and ig and m.group(1) not in ("all", "everyone", "everybody"):
        nm = _name(m.group(1))
        return go([TABS["search"], tap("Search", exact=False, wait=900, region="top"), typ(nm), pause(1500), S("enter"), tap("Accounts", exact=True, wait=1500, optional=True), tap(nm, exact=False, wait=2200),
                   tap("Follow", exact=True, wait=1200)], "Followed %s." % nm)

    # create a post
    if re.fullmatch(r"(?:create|make|start|new) (?:a |an )?(?:new )?(post|story|reel|live)", c):
        k = re.search(r"(post|story|reel|live)", c).group(1)
        return go([TABS["create"], tap(k.capitalize(), exact=True, wait=1800, optional=True)], "Creating a %s." % k)
    if re.fullmatch(r"(?:select|pick|choose|use) (?:the )?(?:latest|newest|most recent|last) (?:photo|picture|video|one)", c):
        return go([tap("Photo thumbnail", "Video thumbnail", "Gallery", exact=False, wait=1500)], "Selected the newest.")
    if re.fullmatch(r"(?:select|pick|choose) multiple(?: (?:photos|pictures|videos))?|make (?:it )?a carousel", c):
        return go([tap("Select multiple", "Select multiple photos", exact=False, wait=1200)], "Pick the photos now.")
    m = re.fullmatch(r"(?:crop|resize|set (?:the )?(?:ratio|crop))(?: (?:it|the image|image))?(?: to)? (1:1|4:5|16:9|square|portrait|landscape)", c)
    if m:
        r_ = {"square": "1:1", "portrait": "4:5", "landscape": "16:9"}.get(m.group(1), m.group(1))
        return go([tap("Crop", "Expand", "Select crop", exact=False, wait=1200, optional=True), tap(r_, exact=False, wait=1000)], "Set the shape to %s." % r_)
    m = re.fullmatch(r"(?:write|make|generate|create)(?: me)? (?:a )?caption(?: and hashtags)?(?: (?:for|about|on)) (.+)", c)
    if m:
        desc = m.group(1)
        txt = caption(desc) + ("\n\n" + hashtags(desc) if "hashtag" in c else "")
        return go([tap("Write a caption", "Add a caption", "Caption", exact=False, wait=900, optional=True), typ(txt)], "Typed a caption for %s." % desc)
    m = re.fullmatch(r"(?:write|make|generate|create|give me|add)(?: me)? (?:some )?hashtags(?: (?:for|about|on))? ?(.*)", c)
    if m:
        niche = m.group(1) or "tech"
        tags = hashtags(niche)
        return go([typ(tags)], "Typed hashtags for %s." % niche)
    m = re.fullmatch(r"(?:tag|mention) (?:people |user |username )?(@?[a-z0-9._]+)(?: (?:on|in) (?:the )?post)?", c)
    if m and re.search(r"tag", c):
        nm = _name(m.group(1))
        return go([tap("Tag people", exact=False, wait=1500), tap("Search", exact=False, wait=800, region="top"), typ(nm), pause(1500), tap(nm, wait=1200)], "Tagging %s." % nm)
    m = re.fullmatch(r"add (?:a )?location(?: tag)?(?: (.+))?", c)
    if m:
        loc = m.group(1)
        st = [tap("Add location", exact=False, wait=1500)]
        if loc:
            st += [typ(loc), pause(1500), tap(loc, exact=False, wait=1200)]
        return go(st, "Adding location.")
    if re.fullmatch(r"(?:add|turn on) (?:the )?ai label|(?:add|write) alt text|turn on alt text", c):
        return go([tap("Advanced settings", exact=False, wait=1500), tap("Add AI label", "Write alt text", exact=False, wait=1200)], "Opened it.")
    if re.fullmatch(r"turn off comment(?:s|ing)(?: (?:on|for) (?:this|the) post)?(?: before (?:posting|publishing))?", c):
        return go([tap("Advanced settings", exact=False, wait=1500), tap("Turn off commenting", exact=False, wait=1200)], "Commenting turned off.")
    if re.fullmatch(r"save (?:the |this )?(?:post )?as (?:a )?draft|save (?:a )?draft", c):
        return go([S("back"), tap("Save draft", exact=False, wait=1500)], "Saved as a draft.")
    if re.fullmatch(r"schedule (?:this |the |a )?(?:post|reel)", c):
        return go([tap("Advanced settings", "Schedule", exact=False, wait=1500), tap("Schedule this post", "Schedule", exact=False, wait=1200)], "Pick the date and time now.")
    if re.fullmatch(r"(?:make|create|generate) (?:an? )?(?:ai )?sticker|(?:ai )?(?:story )?background", c):
        return go([tap("Stickers", "Sticker", exact=False, wait=1500), tap("AI", exact=False, wait=1200)], "Opened the sticker tools. Type your idea.")

    # profile and account
    if re.fullmatch(r"(?:edit|update|change) (?:my )?(?:profile|bio|name|link)|edit profile", c):
        return go([TABS["profile"], tap("Edit profile", exact=False, wait=1500)], "Edit profile.")
    m = re.fullmatch(r"(?:switch|change|go) (?:to |my )?(?:the )?(?:account|profile)(?: to)? (.+)|(?:switch|change) account", c)
    if m:
        nm = m.group(1) if m.lastindex else ""
        st = [TABS["profile"], tap("Profile", exact=True, hold=900, wait=1500)]
        if nm:
            st.append(tap(_name(nm), exact=False, wait=2500))
        return go(st, "Account switcher." if not nm else "Switching to %s." % nm)
    if re.fullmatch(r"(?:open |show )?(?:my )?followers(?: list)?", c):
        return go([TABS["profile"], tap("followers", exact=False, wait=1800)], "Your followers.")
    if re.fullmatch(r"(?:open |show )?(?:my )?following(?: list)?|who (?:am i|do i) follow(?:ing)?", c):
        return go([TABS["profile"], tap("following", exact=False, wait=1800)], "Who you follow.")
    if re.fullmatch(r"(?:open |show )?(?:my )?archive", c):
        return go([TABS["profile"], tap("Options", "Menu", "Settings and activity", exact=False, wait=1500), tap("Archive", exact=False, wait=1500)], "Archive.")
    if re.fullmatch(r"(?:open |show )?(?:my )?(?:your )?activity|how much time (?:did i|have i) spen[dt]|(?:my )?(?:daily )?time spent(?: today)?", c):
        st = [TABS["profile"], tap("Options", "Menu", "Settings and activity", exact=False, wait=1500), tap("Your activity", "Time spent", exact=False, wait=1800)]
        if re.search(r"time|spent|spend", c):
            st.append(tap("Time", "Time spent", exact=False, wait=1800, optional=True))
            st.append(S("screen_text", kind="dm", n=4))
        return go(st, "Your activity." if "spent" not in c and "time" not in c else "")
    if re.fullmatch(r"(?:set|change|add) (?:a |my )?(?:daily )?(?:time limit|limit|reminder)(?: reminder)?", c):
        return go([TABS["profile"], tap("Options", "Menu", "Settings and activity", exact=False, wait=1500), tap("Time spent", "Your activity", exact=False, wait=1800), tap("Set daily limit", "Daily limit", "Reminder", exact=False, wait=1500)], "Opened the daily limit.")
    if re.fullmatch(r"(?:block|restrict) (?:this |the )?(?:account|user|person|profile)|(?:block|restrict) (?:him|her|them)", c):
        what = "Block" if c.startswith("block") else "Restrict"
        r = go([tap("Options", "More", exact=False, wait=1200), tap(what, exact=False, wait=1200), tap(what, exact=True, wait=1200, optional=True)], "%s done." % what)
        r["confirm"] = "I'll %s this account. Say yes to continue, or no to cancel." % what.lower()
        return r
    if re.fullmatch(r"(?:open |show )?(?:my )?saved(?: posts| items)?", c):
        return go([TABS["profile"], tap("Options", "Menu", "Settings and activity", exact=False, wait=1500), tap("Saved", exact=False, wait=1500)], "Saved posts.")
    if re.fullmatch(r"(?:open |show )?(?:the |my )?(?:professional )?dashboard|insights", c):
        return go([TABS["profile"], tap("Professional dashboard", exact=False, wait=2200)], "Professional dashboard.")
    if re.fullmatch(r"(?:read|tell me|what(?:'s| is)|show me)(?: out)?(?: today'?s?)? (?:my )?(?:reach|views|insights|new followers?|followers? (?:count|today)|stats|numbers)(?: (?:today|aloud))?", c):
        return go([TABS["profile"], tap("Professional dashboard", exact=False, wait=2500), S("screen_text", kind="dm", n=8)], "")
    if re.fullmatch(r"(?:compare|show) (?:my )?(?:top |best )?(?:performing )?reels(?: (?:from|of) (?:the )?last (?:7|30|seven|thirty) days)?", c):
        return go([TABS["profile"], tap("Professional dashboard", exact=False, wait=2500), tap("Reels", exact=False, wait=1800, optional=True), S("screen_text", kind="dm", n=8)], "")
    if re.fullmatch(r"(?:check |show |open )?(?:brand )?mentions(?: and (?:story )?tags)?|(?:check|show) (?:my )?tags", c):
        return go([TABS["profile"], tap("Tagged", "Mentions", exact=False, wait=1800)], "Your tags and mentions.")
    return None
