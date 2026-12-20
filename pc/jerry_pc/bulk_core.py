"""The Instagram bulk engine, the same rules as the phone's IgBulk.kt, but talking to a page through a small adapter so it can be
tested without a browser.

Adapter (what igweb.PwPage and the test fake provide):
  buttons(labels, in_aria) -> [Btn]   buttons on screen whose text (or aria-label if in_aria) equals a label, top to bottom, left to right
  click(btn) -> bool                   press it
  confirm(labels) -> bool              press a confirm button of a dialog if one is there
  scroll() -> None                     a short, slow scroll of the list or page
  text() -> str                        all visible text, lower case
  url() -> str ; back() -> None
  signature() -> str                   something that changes when the list moves
  settle() -> None                     wait until the page stops moving
  sleep(seconds) -> bool               False when the job was stopped
"""
import os
import time
import random

KILL = ["try again later", "we restrict certain activity", "action blocked", "temporarily blocked", "we limit how often", "we've limited",
        "we have limited", "suspicious activity", "confirm it's you", "your account has been temporarily"]

# mode: (button labels, confirm labels, remember who was done, verb, labels are aria-labels)
MODES = {
    "follow": (["follow", "follow back"], [], True, "Followed", False),
    "followback": (["follow back"], [], True, "Followed back", False),
    "unfollow": (["following"], ["unfollow"], True, "Unfollowed", False),
    "cancel_requests": (["requested"], ["unfollow", "cancel request", "yes"], True, "Cancelled", False),
    "accept": (["confirm"], [], True, "Accepted", False),
    "decline": (["delete"], [], True, "Declined", False),
    "like": (["like"], [], False, "Liked", True),
}


class Btn:
    def __init__(self, ref, label, name="", x=0, y=0, row=""):
        self.ref, self.label, self.name, self.x, self.y, self.row = ref, label, name, x, y, row


class Store:
    """Who was already handled (so nobody is followed twice) and the log. Files in the Jerry PC folder; a test passes a folder."""
    def __init__(self, folder):
        self.done_f = os.path.join(folder, "ig_done.txt"); self.log_f = os.path.join(folder, "ig_log.txt")
        self.done = self._read(self.done_f)

    @staticmethod
    def _read(p):
        try:
            with open(p, encoding="utf-8") as f: return {x.strip() for x in f if x.strip()}
        except Exception:
            return set()

    def mark(self, mode, name):
        if name:
            self.done.add("%s:%s" % (mode, name.lower()))
            try:
                with open(self.done_f, "a", encoding="utf-8") as f: f.write("%s:%s\n" % (mode, name.lower()))
            except Exception: pass
        try:
            with open(self.log_f, "a", encoding="utf-8") as f: f.write("%s %s %s\n" % (time.strftime("%Y-%m-%d %H:%M"), mode, name or "-"))
        except Exception: pass

    def seen(self, mode, name):
        return bool(name) and ("%s:%s" % (mode, name.lower())) in self.done

    def log_text(self):
        try:
            with open(self.log_f, encoding="utf-8") as f: lines = [x.rstrip("\n") for x in f if x.strip()]
        except Exception:
            return "Nothing is logged yet."
        if not lines: return "Nothing is logged yet."
        follows = sum(1 for x in lines if " follow " in x or " followback " in x)
        unf = sum(1 for x in lines if " unfollow " in x)
        likes = sum(1 for x in lines if " like " in x)
        last = "; ".join(" ".join(x.split(" ")[2:]) for x in lines[-3:])
        return "I have logged %d actions: %d follows, %d unfollows, %d likes. The newest: %s." % (len(lines), follows, unf, likes, last)

    def clear(self):
        self.done = set()
        for p in (self.done_f, self.log_f):
            try: os.remove(p)
            except Exception: pass


def killed(text):
    text = (text or "").lower().replace("\u2019", "'")
    for w in KILL:
        if w in text: return w
    return ""


def run(page, mode, opts, store):
    """Returns the sentence Jerry says. opts: cap, min_s, max_s, batch, rest_min, dry, kw, only, scroll, until_liked."""
    if mode not in MODES: return "I don't know the Instagram action %s." % mode
    labels, confirm, persist, verb, aria = MODES[mode]
    cap = int(opts.get("cap") or 200)
    min_s, max_s = float(opts.get("min_s", 0)), float(opts.get("max_s", 0))
    max_s = max(min_s, max_s)
    batch, rest = int(opts.get("batch", 0)), float(opts.get("rest_min", 5))
    dry, scroll, until_liked = bool(opts.get("dry")), opts.get("scroll", True), bool(opts.get("until_liked"))
    kw = [k.lower() for k in (opts.get("kw") or [])]
    only = {n.lower() for n in opts["only"]} if opts.get("only") else None
    seen, names = {}, []
    count = skipped_done = skipped_filter = backs = 0
    stop = ""
    last_sig, same = "", 0
    reached_old = False
    guard = 0
    while count < cap and guard < 3000:
        guard += 1
        txt = page.text()
        w = killed(txt)
        if w:
            stop = 'Instagram showed "%s". I stopped to protect your account. Wait a few hours before trying again.' % w
            break
        if until_liked and page.has_liked():
            reached_old = True
        pick = None
        for b in page.buttons(labels, aria):
            key = b.name.lower() if b.name else "pos%d" % (b.y // 60)
            if seen.get(key, 0) >= 2: continue
            if only is not None and b.name.lower() not in only:
                seen[key] = 9; skipped_filter += 1; continue
            if persist and store.seen(mode, b.name):
                seen[key] = 9; skipped_done += 1; continue
            if kw and not any(k in b.row.lower() for k in kw):
                seen[key] = 9; skipped_filter += 1; continue
            pick, pick_key = b, key
            break
        if pick is None:
            if not scroll or reached_old: break
            sig = page.signature()
            same = same + 1 if sig == last_sig else 0
            if same >= 2: break                                   # the list stopped moving: the end
            last_sig = sig
            page.scroll()
            page.settle()
            continue
        seen[pick_key] = seen.get(pick_key, 0) + 1
        last_sig, same = "", 0
        if dry:
            seen[pick_key] = 9; names.append(pick.name or "someone"); count += 1
            continue
        url0 = page.url()
        if not page.click(pick):
            continue
        if not page.sleep(0.25 if not confirm else 0.9): break
        for c in confirm:
            if page.confirm([c]):
                page.sleep(0.6); break
        seen[pick_key] = 9
        if page.url() != url0 and mode != "accept":               # the click opened another page (a profile, say): go back, do not count it
            page.back(); page.settle(); backs += 1
            if backs > 12:
                stop = "Too many clicks opened other pages, so I stopped."; break
            continue
        store.mark(mode, pick.name)
        names.append(pick.name or "someone"); count += 1
        if count < cap and batch > 0 and count % batch == 0:
            if not page.sleep(rest * 60): break
        elif max_s > 0:
            ms = random.uniform(min_s, max_s) + random.random() * 0.9
            if random.random() < 0.15: ms += 2 + random.random() * 3
            if not page.sleep(ms): break
    shown = ", ".join(names[:8]) + (" and %d more" % (len(names) - 8) if len(names) > 8 else "")
    extra = (" %d were already done before." % skipped_done if skipped_done else "") + (" %d skipped by your filter." % skipped_filter if skipped_filter else "") + \
            (" %d clicks opened another page, so I went back." % backs if backs else "")
    if dry:
        head = "Nothing to do on this page." if count == 0 else "Preview only, nothing was clicked. I would act on %d (%s): %s." % (count, verb.lower(), shown)
    elif count == 0 and not stop:
        head = "I didn't find anything to click on this page."
    else:
        head = "%s %d." % (verb, count) + (" %s." % shown if names and count <= 8 else "")
    if stop: why = " " + stop
    elif page.cancelled(): why = " Stopped when you said stop."
    elif reached_old: why = " I stopped at the first post you had already liked."
    elif count >= cap and not dry: why = " I stopped at your limit of %d for this session." % cap
    else: why = ""
    return head + extra + why


def collect(page, which, store_dir):
    """Save the user names of an open Followers / Following list to a file (for 'unfollow non followers')."""
    names, last_sig, same = [], "", 0
    for _ in range(400):
        if page.cancelled(): break
        w = killed(page.text())
        if w: return 'Instagram showed "%s". I stopped.' % w
        for n in page.row_names():
            if n.lower() not in names: names.append(n.lower())
        sig = page.signature()
        same = same + 1 if sig == last_sig else 0
        if same >= 2: break
        last_sig = sig
        page.scroll(); page.settle()
    try:
        with open(os.path.join(store_dir, "ig_%s.txt" % which), "w", encoding="utf-8") as f: f.write("\n".join(names) + "\n")
    except Exception: pass
    return "Saved %d names from your %s list." % (len(names), which) + (" Stopped early." if page.cancelled() else "")


def non_followers(store_dir):
    fo, fi = os.path.join(store_dir, "ig_followers.txt"), os.path.join(store_dir, "ig_following.txt")
    if not (os.path.exists(fo) and os.path.exists(fi)):
        return None, 'Save both lists first: say "save my followers list" on your followers list, then "save my following list" on your following list.'
    followers = Store._read(fo); following = Store._read(fi)
    return sorted(x for x in following if x not in followers), ""
