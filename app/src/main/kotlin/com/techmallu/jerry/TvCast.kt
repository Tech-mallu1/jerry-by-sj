package com.techmallu.jerry

import android.content.Context
import android.content.Intent
import android.net.Uri
import org.json.JSONArray

/** "play khali bali on tv": YouTube search results -> cast to the TV -> first real video (not an ad). Follows the manual steps you recorded. */
object TvCast {
    private const val YT = "com.google.android.youtube"
    private fun svc() = JerryAccessibilityService.instance
    private fun nap(ms: Long) { try { Thread.sleep(ms) } catch (_: InterruptedException) {} }

    private class N(val text: String, val b: IntArray)

    private fun nodes(): Pair<String, List<N>>? {
        val sn = try { svc()?.snapshot() } catch (_: Exception) { null } ?: return null
        val a = try { JSONArray(sn.json) } catch (_: Exception) { return null }
        val out = ArrayList<N>()
        for (i in 0 until a.length()) {
            val o = a.getJSONObject(i)
            val b = o.optJSONArray("b") ?: continue
            val t = listOf(o.optString("t"), o.optString("d")).filter { it.isNotBlank() }.joinToString(" | ")
            if (t.isNotEmpty()) out.add(N(t, intArrayOf(b.getInt(0), b.getInt(1), b.getInt(2), b.getInt(3))))
        }
        return sn.pkg to out
    }

    private fun tap(n: N) { svc()?.pressAt((n.b[0] + n.b[2]) / 2, (n.b[1] + n.b[3]) / 2, 90) }

    private fun waitFor(ms: Long, test: (List<N>) -> N?): N? {
        val end = System.currentTimeMillis() + ms
        while (System.currentTimeMillis() < end) {
            val (pkg, ns) = nodes() ?: (null to emptyList())
            if (pkg == YT || pkg == "com.google.android.gms") test(ns)?.let { return it }
            nap(600)
        }
        return null
    }

    private fun anyText(ns: List<N>, vararg rx: String) = ns.any { n -> rx.any { Regex(it, RegexOption.IGNORE_CASE).containsMatchIn(n.text) } }

    private fun h() = svc()?.resources?.displayMetrics?.heightPixels ?: 2400
    private fun w() = svc()?.resources?.displayMetrics?.widthPixels ?: 1080

    private fun castNode(ns: List<N>): N? = ns.firstOrNull {
        Regex("^cast|cast\\.|cast button|connect to a device", RegexOption.IGNORE_CASE).containsMatchIn(it.text) && it.b[1] < h() * 0.4 && it.b[2] - it.b[0] > 20
    }

    /** Is a video open in the player (not just the results list)? */
    private fun inPlayer(ns: List<N>) = anyText(ns, "pause video", "play video\\b.*(?:minimi|expand)", "minimi[sz]e", "seek bar", "video player", "playing on", "subscribe") &&
        !ns.any { it.text.contains("Search YouTube", true) } || ns.any { Regex("^(?:pause|play) video$|^pause$|^replay$", RegexOption.IGNORE_CASE).containsMatchIn(it.text.trim()) }

    /** The first real result that is properly on screen. The results page starts with a huge sponsored video ad that pushes the real
     *  videos to the bottom edge, so scroll until one is fully visible (your recording stopped right there). */
    private fun realVideo(): N? {
        val ban = Regex("sponsored|\\bad\\b|install|shorts", RegexOption.IGNORE_CASE)
        repeat(6) {
            val ns = nodes()?.second ?: emptyList()
            val v = ns.firstOrNull { it.text.contains("play video", true) && !ban.containsMatchIn(it.text) && it.b[1] > h() * 0.08 && it.b[3] < h() * 0.9 && it.b[3] - it.b[1] > h() * 0.08 }
            if (v != null) return v
            svc()?.swipe("down"); nap(1_100)
        }
        return null
    }

    /** Open the first real video and make sure it is playing in the player. */
    private fun openFirstVideo(): Boolean {
        repeat(3) { attempt ->
            val vid = realVideo() ?: return@repeat
            if (attempt % 2 == 0) tap(vid)
            else svc()?.pressAt(vid.b[0] + (vid.b[2] - vid.b[0]) / 3, vid.b[1] + (vid.b[3] - vid.b[1]) / 3, 90)
            nap(2_500)
            if (waitFor(7_000) { ns -> if (inPlayer(ns)) ns.firstOrNull() else null } != null) return true
        }
        return false
    }

    /** One tap on the video shows its controls (cast button at the top); tap the cast button; pick the TV; wait for "Playing on". */
    private fun castFromPlayer(tv: String): Boolean {
        var cast: N? = null
        repeat(4) {
            if (cast != null) return@repeat
            cast = nodes()?.second?.let { castNode(it) }
            if (cast == null) {
                svc()?.pressAt((w() * 0.5f).toInt(), (h() * 0.12f).toInt(), 80)               // single tap on the player: controls appear
                cast = waitFor(2_500) { ns -> castNode(ns) }
            }
        }
        val c = cast ?: return false
        tap(c)
        val dev = waitFor(6_000) { ns -> ns.firstOrNull { it.text.contains(tv, true) } }
            ?: waitFor(1_500) { ns -> ns.firstOrNull { Regex("living room|android tv|google tv", RegexOption.IGNORE_CASE).containsMatchIn(it.text) } }
            ?: return false
        tap(dev)
        return waitFor(10_000) { ns -> ns.firstOrNull { Regex("playing on|connected to", RegexOption.IGNORE_CASE).containsMatchIn(it.text) } } != null
    }

    /** Blocking. Returns what to say ("" = nothing more). */
    fun run(ctx: Context, query: String): Pair<Boolean, String> {
        if (svc() == null) return false to "Turn on Jerry's accessibility service first."
        if (!Apps.installed(ctx, YT)) return false to "YouTube isn't installed."
        val tv = Prefs.str(ctx, Prefs.TV_NAME, "Living Room TV").ifBlank { "Living Room TV" }
        try {
            ctx.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("https://www.youtube.com/results?search_query=" + Uri.encode(query)))
                .setPackage(YT).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP))
        } catch (_: Throwable) { return false to "I couldn't open YouTube." }

        // 1. results on screen
        waitFor(15_000) { ns -> ns.firstOrNull { it.text.contains("play video", true) } } ?: run {
            nap(2_000)
            return false to "YouTube didn't show any results for $query."
        }
        nap(1_000)
        // 2. play the first real video on the phone first (skipping sponsored cards)
        if (!openFirstVideo()) return false to "I couldn't open a video for $query."
        // 3. tap the player once, press the cast button, choose the TV
        val ok = castFromPlayer(tv)
        return if (ok) true to "" else false to "The video is playing on the phone; I couldn't cast it to $tv."
    }
}
