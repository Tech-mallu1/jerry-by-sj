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

    /** Cast button -> "Select a device" sheet -> the TV. True when YouTube says it is playing on the TV. */
    private fun castToTv(tv: String): Boolean {
        val cast = waitFor(5_000) { ns -> ns.firstOrNull { Regex("^cast|cast\\.|connect to a device", RegexOption.IGNORE_CASE).containsMatchIn(it.text) && it.b[1] < 400 && it.b[2] - it.b[0] > 20 } }
            ?: return (nodes()?.second?.let { anyText(it, "playing on") } ?: false)
        tap(cast)
        val dev = waitFor(6_000) { ns -> ns.firstOrNull { it.text.contains(tv, true) } }
            ?: waitFor(1_500) { ns -> ns.firstOrNull { Regex("living room|android tv|google tv", RegexOption.IGNORE_CASE).containsMatchIn(it.text) } }
            ?: return false
        tap(dev)
        return waitFor(8_000) { ns -> ns.firstOrNull { Regex("playing on|connected to", RegexOption.IGNORE_CASE).containsMatchIn(it.text) } } != null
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
        // 2. connect to the TV from the results page, so the next video opens on it
        var casting = castToTv(tv)
        nap(800)
        // 3. the first real video: skip sponsored cards
        var vid = waitFor(6_000) { ns -> ns.firstOrNull { it.text.contains("play video", true) && !Regex("sponsored|\\bad\\b|install|shorts", RegexOption.IGNORE_CASE).containsMatchIn(it.text) } }
        if (vid == null) { svc()?.swipe("down"); nap(900); vid = waitFor(4_000) { ns -> ns.firstOrNull { it.text.contains("play video", true) } } }
        if (vid == null) return false to "I couldn't find a video to play."
        tap(vid)
        // 4. if it is playing on the phone instead, cast it from the player
        nap(3_500)
        val on = waitFor(6_000) { ns -> ns.firstOrNull { it.text.contains("Playing on", true) } }
        if (on == null) casting = castToTv(tv)
        else casting = true
        return if (casting) true to "" else false to "The video is playing on the phone; I couldn't connect to $tv."
    }
}
