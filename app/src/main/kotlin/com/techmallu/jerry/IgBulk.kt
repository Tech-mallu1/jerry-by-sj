package com.techmallu.jerry

import android.content.Context
import android.os.SystemClock
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.Random

/**
 * Instagram bulk actions done through screen access: follow all, unfollow, like, accept, decline and so on.
 * Safety built in: human-like random pauses, a cap per session, a rest after every batch, a kill switch that
 * stops at Instagram's "Try again later" warnings, a dry run that only lists what it would do, and a log of
 * who was already handled so nobody is followed or unfollowed twice.
 * Instagram's rules forbid automation, and too much of it can get an account limited. The caps are there for that.
 */
object IgBulk {
    @Volatile var active = false
    @Volatile private var cancelled = false
    private val rnd = Random()

    fun cancel() { if (active) cancelled = true }

    private class Mode(val labels: List<String>, val confirm: List<String>, val persist: Boolean, val verb: String, val inDesc: Boolean = false)

    private val MODES = mapOf(
        "follow" to Mode(listOf("follow", "follow back"), emptyList(), true, "Followed"),
        "followback" to Mode(listOf("follow back"), emptyList(), true, "Followed back"),
        "unfollow" to Mode(listOf("following"), listOf("unfollow"), true, "Unfollowed"),
        "cancel_requests" to Mode(listOf("requested"), listOf("unfollow", "cancel request", "yes"), true, "Cancelled"),
        "accept" to Mode(listOf("confirm"), emptyList(), true, "Accepted"),
        "decline" to Mode(listOf("delete"), emptyList(), true, "Declined"),
        "like" to Mode(listOf("like"), emptyList(), false, "Liked", true),
        "unsave" to Mode(listOf("remove from saved", "saved"), emptyList(), false, "Unsaved", true),
    )

    private val KILL = listOf("try again later", "we restrict certain activity", "action blocked", "temporarily blocked",
        "we limit how often", "we've limited", "we have limited", "suspicious activity", "confirm it's you", "your account has been temporarily")
    private val UI_WORDS = setOf("like", "comment", "share", "save", "more", "follow", "following", "reels", "home", "profile", "search", "message", "messages", "send", "reply", "verified", "story", "instagram", "requested", "remove", "confirm", "delete", "unfollow")
    private val NAME = Regex("^[A-Za-z0-9._]{2,30}$")

    private fun file(ctx: Context, n: String) = File(ctx.filesDir, n)
    private fun readSet(f: File): MutableSet<String> = try { if (f.exists()) f.readLines().map { it.trim() }.filter { it.isNotEmpty() }.toMutableSet() else mutableSetOf() } catch (_: Throwable) { mutableSetOf() }
    /** Every text on the screen (for telling whether a tap moved us to another screen). */
    private fun textSet(arr: JSONArray): Set<String> {
        val out = HashSet<String>()
        for (k in 0 until arr.length()) { val t = arr.getJSONObject(k).optString("t").trim(); if (t.length in 3..40) out.add(t) }
        return out
    }
    private fun posSig(arr: JSONArray): String {
        val sb = StringBuilder()
        for (k in 0 until minOf(arr.length(), 60)) { val o = arr.getJSONObject(k); val b = o.optJSONArray("b"); sb.append(o.optString("t")).append('@').append(b?.optInt(0) ?: 0).append(',').append(b?.optInt(1) ?: 0).append(';') }
        return sb.toString()
    }
    /** After a scroll, wait until two reads of the screen agree, so a tap does not land on a row that is still moving. */
    private fun settled(svc: JerryAccessibilityService): JSONArray? {
        var prev: JSONArray? = null; var prevSig = ""
        for (i in 0 until 6) {
            if (!sleepMs(350)) return null
            val cur = nodes(svc) ?: continue
            val sig = posSig(cur)
            if (prev != null && sig == prevSig) return cur
            prev = cur; prevSig = sig
        }
        return prev
    }
    /** The height of a row of buttons that runs off the right edge of the screen (a sideways list), or -1. */
    private fun sidewaysRow(arr: JSONArray, labels: List<String>, w: Int, h: Int): Int {
        for (k in 0 until arr.length()) {
            val o = arr.getJSONObject(k); val b = box(o) ?: continue
            val t = o.optString("t").trim().lowercase(); val d = o.optString("d").trim().lowercase()
            if ((t in labels || d in labels) && b[2] > w + 4 && b[0] < w) { val cy = (b[1] + b[3]) / 2; if (cy > h * 0.07 && cy < h * 0.93) return cy }
        }
        return -1
    }
    private fun numPref(ctx: Context, k: String, def: Int) = Prefs.str(ctx, k, "").trim().toIntOrNull()?.takeIf { it >= 0 } ?: def
    private fun screenSig(arr: JSONArray): String {
        val sb = StringBuilder()
        for (k in 0 until minOf(arr.length(), 40)) { val o = arr.getJSONObject(k); sb.append(o.optString("t")).append('|').append(o.optString("d")).append(';') }
        return sb.toString()
    }
    private fun intPref(ctx: Context, k: String, def: Int) = Prefs.str(ctx, k, "").trim().toIntOrNull()?.takeIf { it > 0 } ?: def

    private class Target(val box: IntArray, val name: String, val row: String, val label: String)

    private fun sleepMs(ms: Long): Boolean {                         // false when cancelled
        val end = SystemClock.uptimeMillis() + ms
        while (SystemClock.uptimeMillis() < end) {
            if (cancelled) return false
            try { Thread.sleep(minOf(250L, maxOf(1L, end - SystemClock.uptimeMillis()))) } catch (_: Throwable) {}
        }
        return !cancelled
    }

    private fun nodes(svc: JerryAccessibilityService): JSONArray? =
        try { svc.snapshot()?.json?.let { JSONArray(it) } } catch (_: Throwable) { null }

    private fun killed(arr: JSONArray?): String? {
        if (arr == null) return null
        for (k in 0 until arr.length()) {
            val o = arr.getJSONObject(k)
            val t = (o.optString("t") + " " + o.optString("d")).lowercase()
            if (t.length < 6) continue
            for (w in KILL) if (t.contains(w)) return w
        }
        return null
    }

    private fun box(o: JSONObject): IntArray? { val b = o.optJSONArray("b") ?: return null; return if (b.length() == 4) intArrayOf(b.getInt(0), b.getInt(1), b.getInt(2), b.getInt(3)) else null }

    private fun find(arr: JSONArray, m: Mode, h: Int, w: Int, kw: List<String>): List<Target> {
        val out = ArrayList<Target>()
        val texts = ArrayList<Pair<IntArray, String>>()
        for (k in 0 until arr.length()) {
            val o = arr.getJSONObject(k); val b = box(o) ?: continue
            val t = o.optString("t").trim(); if (t.isNotEmpty()) texts.add(b to t)
        }
        for (k in 0 until arr.length()) {
            val o = arr.getJSONObject(k); val b = box(o) ?: continue
            val t = o.optString("t").trim().lowercase(); val d = o.optString("d").trim().lowercase()
            val hit = m.labels.firstOrNull { l -> (if (m.inDesc) d == l else (t == l || d == l)) } ?: continue
            val cy = (b[1] + b[3]) / 2
            if (cy < h * 0.07 || cy > h * 0.93 || b[2] <= b[0]) continue
            if (b[0] < 0 || b[2] > w + 4) continue                   // cut off at the screen edge: wait until a sideways scroll brings it fully in
            if (out.any { Math.abs((it.box[1] + it.box[3]) / 2 - cy) < 24 && Math.abs((it.box[0] + it.box[2]) / 2 - (b[0] + b[2]) / 2) < 24 }) continue
            var name = ""
            if (m.inDesc) {                                          // a post: the closest user name above the button
                var bestTop = -1
                for ((tb, tt) in texts) if (tb[3] <= b[1] && NAME.matches(tt) && tt.lowercase() !in UI_WORDS && tb[1] > bestTop) { bestTop = tb[1]; name = tt }
            } else {                                                 // a list row: the top-most user name on the same row, left of the button
                var bestTop = Int.MAX_VALUE
                for ((tb, tt) in texts) if (Math.abs((tb[1] + tb[3]) / 2 - cy) < 80 && tb[2] <= b[0] + 4 && NAME.matches(tt) && tt.lowercase() !in UI_WORDS && tb[1] < bestTop) { bestTop = tb[1]; name = tt }
            }
            if (name.isEmpty() && !m.inDesc) {                       // a card (like "Discover people"): the name sits above the button
                var bestBottom = -1
                for ((tb, tt) in texts) if (tb[3] <= b[1] && b[1] - tb[3] < 260 && tb[0] < b[2] && tb[2] > b[0] && tt.length in 2..40 &&
                    tt.lowercase() !in UI_WORDS && !tt.lowercase().contains("mutual") && !tt.all { it.isDigit() } && tb[3] > bestBottom) { bestBottom = tb[3]; name = tt }
            }
            val row = texts.filter { Math.abs((it.first[1] + it.first[3]) / 2 - cy) < 90 }.joinToString(" ") { it.second }.lowercase()
            out.add(Target(b, name, row, m.labels.first { it == t || it == d }))
        }
        out.sortWith(compareBy({ ((it.box[1] + it.box[3]) / 2) / 40 }, { it.box[0] }))      // top to bottom, left to right
        return out
    }

    /** args: mode, cap, dry, kw (array), only (array of names), label for messages. Runs on a worker thread; [finished] is called from it. */
    fun run(ctx: Context, args: JSONObject, finished: (Boolean, String) -> Unit) {
        val svc = JerryAccessibilityService.instance
        if (svc == null) { finished(false, "Turn on Jerry's screen access first."); return }
        if (active) { finished(false, "An Instagram job is already running. Say stop instagram first."); return }
        active = true; cancelled = false
        Thread {
            var msg = ""; var ok = true
            try { msg = work(ctx, svc, args) } catch (e: Throwable) { ok = false; msg = "The Instagram job stopped: ${e.message ?: "something went wrong"}." }
            active = false
            finished(ok, msg)
        }.start()
    }

    private fun work(ctx: Context, svc: JerryAccessibilityService, a: JSONObject): String {
        val mode = a.optString("mode", "follow")
        if (mode == "collect") return collect(ctx, svc, a)
        val m = MODES[mode] ?: return "I don't know the Instagram action $mode."
        val dm = ctx.resources.displayMetrics
        val cap = (a.optInt("cap", 0).takeIf { it > 0 } ?: intPref(ctx, Prefs.IG_CAP, 200)).coerceAtMost(1000)
        val minS = numPref(ctx, Prefs.IG_MIN, 0); val maxS = maxOf(minS, numPref(ctx, Prefs.IG_MAX, 0))   // pause between taps, seconds (0 = as fast as it can)
        val batch = numPref(ctx, Prefs.IG_BATCH, 0); val restMin = intPref(ctx, Prefs.IG_REST, 5)          // 0 = no rest between batches
        val dry = a.optBoolean("dry")
        val scroll = a.optBoolean("scroll", true)             // false = only the buttons on this screen, no scrolling
        val untilLiked = a.optBoolean("until_liked")            // like: stop at the first post that is already liked (older ones below were seen)
        var reachedOld = false
        val kw = a.optJSONArray("kw")?.let { j -> (0 until j.length()).map { j.getString(it).lowercase() } } ?: emptyList()
        val only = a.optJSONArray("only")?.let { j -> (0 until j.length()).map { j.getString(it).lowercase() }.toSet() }
        val doneF = file(ctx, "ig_done.txt"); val doneSet = readSet(doneF)
        val logF = file(ctx, "ig_log.txt")
        val stamp = SimpleDateFormat("yyyy-MM-dd HH:mm", Locale.US)
        val seen = HashMap<String, Int>()
        val names = ArrayList<String>()
        var backs = 0; var count = 0; var skippedDone = 0; var skippedFilter = 0; var noNew = 0; var guard = 0
        var stop = ""
        Teach.markSelf(10 * 60_000L)
        var lastSig = ""; var sameSig = 0
        var carry: JSONArray? = null                       // the screen as read right after the last tap (saves a second read)
        var hSwipes = 0; var hSig = ""; var hSame = 0
        val sideLabels = if (mode == "like") emptyList() else m.labels + listOf("following", "requested")
        val w = dm.widthPixels
        while (!cancelled && count < cap && guard++ < 3000) {
            val arr = carry ?: nodes(svc)
            carry = null
            if (arr == null) { if (!sleepMs(1200)) break; continue }
            val hitWord = killed(arr)
            if (hitWord != null) { stop = "Instagram showed \"$hitWord\". I stopped to protect your account. Wait a few hours before trying again."; break }
            if (untilLiked) for (k in 0 until arr.length()) { val o = arr.getJSONObject(k); val d = o.optString("d").trim().lowercase(); if (d == "unlike" || d == "liked") { reachedOld = true; break } }
            // the top-most button on the screen that has not been handled yet; the screen is read again after every tap, so nothing is skipped when rows move
            var pick: Target? = null; var pickKey = ""
            for (t in find(arr, m, dm.heightPixels, w, kw)) {
                val key = if (t.name.isNotEmpty()) t.name.lowercase() else "pos${t.box[1] / 60}"
                if ((seen[key] ?: 0) >= 2) continue
                if (only != null && t.name.lowercase() !in only) { seen[key] = 9; skippedFilter++; continue }
                if (m.persist && t.name.isNotEmpty() && "$mode:${t.name.lowercase()}" in doneSet) { seen[key] = 9; skippedDone++; continue }
                if (kw.isNotEmpty() && kw.none { t.row.contains(it) }) { seen[key] = 9; skippedFilter++; continue }
                pick = t; pickKey = key; break
            }
            if (pick == null) {
                if (!scroll || reachedOld) break
                // a row that runs off the right edge ("Discover people" cards): scroll it sideways, slowly, until its end
                val sideY = if (sideLabels.isEmpty() || hSwipes >= 80) -1 else sidewaysRow(arr, sideLabels, w, dm.heightPixels)
                if (sideY > 0) {
                    val hs = posSig(arr)
                    if (hs == hSig) hSame++ else hSame = 0
                    hSig = hs
                    if (hSame < 2) { hSwipes++; svc.scrollRow(sideY, true); if (settled(svc) == null) break; continue }
                }
                hSwipes = 0; hSig = ""; hSame = 0
                val sig = screenSig(arr)
                if (sig == lastSig) sameSig++ else sameSig = 0
                if (sameSig >= 2) break                                  // the list stopped moving: this is the end
                lastSig = sig
                svc.scrollSlow("down"); if (settled(svc) == null) break    // a short, slow scroll so no row is jumped over
                continue
            }
            val t = pick
            seen[pickKey] = (seen[pickKey] ?: 0) + 1
            lastSig = ""; sameSig = 0
            if (dry) { seen[pickKey] = 9; names.add(t.name.ifEmpty { "someone" }); count++; continue }
            val before = textSet(arr)
            svc.tapRect(t.box)
            if (!sleepMs(if (m.confirm.isEmpty()) 250L else 900L)) break
            for (c in m.confirm) { if (svc.clickByLabel(c)) { sleepMs(600); break } }
            seen[pickKey] = 9
            val afterNodes = nodes(svc)
            if (afterNodes != null && before.size >= 6) {
                val keep = textSet(afterNodes).count { it in before }
                if (keep < before.size * 0.4) {                    // the tap opened something else (a profile, say): go back and do not count it
                    svc.back(); if (!sleepMs(900)) break
                    backs++
                    if (backs > 12) { stop = "Too many taps opened other screens, so I stopped."; break }
                    continue
                }
            }
            carry = afterNodes
            if (m.persist && t.name.isNotEmpty()) { doneSet.add("$mode:${t.name.lowercase()}"); try { doneF.appendText("$mode:${t.name.lowercase()}\n") } catch (_: Throwable) {} }
            try { logF.appendText("${stamp.format(Date())} $mode ${t.name.ifEmpty { "-" }}\n") } catch (_: Throwable) {}
            names.add(t.name.ifEmpty { "someone" }); count++
            if (count < cap && batch > 0 && count % batch == 0) { if (!sleepMs(restMin * 60_000L)) break }
            else if (maxS > 0) {
                var ms = (minS + rnd.nextInt(maxS - minS + 1)) * 1000L + rnd.nextInt(900)
                if (rnd.nextInt(100) < 15) ms += 2000L + rnd.nextInt(3000)
                if (!sleepMs(ms)) break
            }
        }
        Teach.selfUntilClear()
        val shown = names.take(8).joinToString(", ") + if (names.size > 8) " and ${names.size - 8} more" else ""
        val extra = (if (skippedDone > 0) " $skippedDone were already done before." else "") + (if (skippedFilter > 0) " $skippedFilter skipped by your filter." else "") + (if (backs > 0) " $backs taps opened another screen, so I went back." else "")
        val head = when {
            dry -> if (count == 0) "Nothing to do on this screen." else "Preview only, nothing was tapped. I would act on $count (${m.verb.lowercase()}): $shown."
            count == 0 && stop.isEmpty() -> "I didn't find anything to tap on this screen."
            else -> "${m.verb} $count." + (if (names.isNotEmpty() && count <= 8) " $shown." else "")
        }
        val why = when {
            stop.isNotEmpty() -> " $stop"
            cancelled -> " Stopped when you said stop."
            reachedOld -> " I stopped at the first post you had already liked."
            count >= cap && !dry -> " I stopped at your limit of $cap for this session."
            else -> ""
        }
        return head + extra + why
    }

    /** Save the user names of a Followers or Following list to a file (so "unfollow non followers" can compare them). */
    private fun collect(ctx: Context, svc: JerryAccessibilityService, a: JSONObject): String {
        val which = a.optString("which", "followers")
        val h = ctx.resources.displayMetrics.heightPixels
        val all = LinkedHashSet<String>()
        val btn = setOf("follow", "following", "remove", "follow back", "requested", "message")
        var noNew = 0; var guard = 0
        Teach.markSelf(10 * 60_000L)
        while (!cancelled && noNew < 3 && guard++ < 400) {
            val arr = nodes(svc)
            if (arr == null) { if (!sleepMs(1500)) break; continue }
            killed(arr)?.let { Teach.selfUntilClear(); return "Instagram showed \"$it\". I stopped." }
            val before = all.size
            val texts = ArrayList<Pair<IntArray, String>>()
            val btns = ArrayList<IntArray>()
            for (k in 0 until arr.length()) {
                val o = arr.getJSONObject(k); val b = box(o) ?: continue
                val t = o.optString("t").trim()
                if (t.isNotEmpty()) texts.add(b to t)
                if (t.lowercase() in btn || o.optString("d").trim().lowercase() in btn) btns.add(b)
            }
            for (b in btns) {
                val cy = (b[1] + b[3]) / 2
                if (cy < h * 0.07 || cy > h * 0.95) continue
                var name = ""; var top = Int.MAX_VALUE
                for ((tb, tt) in texts) if (Math.abs((tb[1] + tb[3]) / 2 - cy) < 80 && tb[2] <= b[0] + 4 && NAME.matches(tt) && tt.lowercase() !in UI_WORDS && tb[1] < top) { top = tb[1]; name = tt }
                if (name.isNotEmpty()) all.add(name.lowercase())
            }
            noNew = if (all.size == before) noNew + 1 else 0
            svc.swipe("down"); if (!sleepMs(1300)) break
        }
        Teach.selfUntilClear()
        try { file(ctx, "ig_$which.txt").writeText(all.joinToString("\n") + "\n") } catch (_: Throwable) {}
        return "Saved ${all.size} names from your $which list." + if (cancelled) " Stopped early." else ""
    }

    /** Users you follow who are not in the saved followers list (needs both lists saved first), or null with the reason. */
    fun nonFollowers(ctx: Context): Pair<List<String>?, String> {
        val fo = file(ctx, "ig_followers.txt"); val fi = file(ctx, "ig_following.txt")
        if (!fo.exists() || !fi.exists()) return null to "Save both lists first: say \"save my followers list\" on your followers page, then \"save my following list\" on your following page."
        val followers = readSet(fo); val following = readSet(fi)
        return following.filter { it !in followers } to ""
    }

    fun logText(ctx: Context): String {
        val f = file(ctx, "ig_log.txt")
        if (!f.exists()) return "Nothing is logged yet."
        val lines = f.readLines()
        val follows = lines.count { " follow " in it || " followback " in it }
        val unf = lines.count { " unfollow " in it }
        val likes = lines.count { " like " in it }
        return "I have logged ${lines.size} actions: $follows follows, $unf unfollows, $likes likes. The newest: ${lines.takeLast(3).joinToString("; ") { it.substringAfter(' ', it).substringAfter(' ') }}."
    }

    fun clearMemory(ctx: Context) { for (n in listOf("ig_done.txt", "ig_log.txt")) try { file(ctx, n).delete() } catch (_: Throwable) {} }
}
