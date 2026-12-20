package com.techmallu.jerry

import android.content.ClipboardManager
import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.util.Random
import java.util.concurrent.CountDownLatch

/** Small Instagram steps used by flowcharts and voice commands (called from Teach.run on a worker thread). */
object IgSteps {
    class Res(val ok: Boolean, val msg: String = "", val retry: Boolean = false, val waitMs: Long = 1300)

    private val rnd = Random()
    private val SKIP = setOf("like", "comment", "share", "save", "more", "reply", "see translation", "view replies", "follow", "following", "send",
        "add a comment", "add a comment…", "reels", "home", "search and explore", "profile", "messages", "instagram", "verified", "hide replies",
        "view all comments", "message", "back", "audio", "options", "create")

    private fun nodes(svc: JerryAccessibilityService): List<JSONObject> {
        val out = ArrayList<JSONObject>()
        try { val a = JSONArray(svc.snapshot()?.json ?: "[]"); for (k in 0 until a.length()) out.add(a.getJSONObject(k)) } catch (_: Throwable) {}
        return out
    }

    private fun box(o: JSONObject): IntArray? { val b = o.optJSONArray("b") ?: return null; return if (b.length() == 4) intArrayOf(b.getInt(0), b.getInt(1), b.getInt(2), b.getInt(3)) else null }

    /** Bounds of the first node whose text or description equals (exact) or contains one of [labels]. */
    private fun locate(svc: JerryAccessibilityService, labels: List<String>, exactOnly: Boolean, region: String = "", h: Int = 0): IntArray? {
        val ns = nodes(svc).filter { o ->
            if (region.isEmpty() || h == 0) true else { val b = box(o); val cy = if (b == null) 0 else (b[1] + b[3]) / 2; if (region == "bottom") cy > h * 0.85 else cy < h * 0.25 }
        }
        val want = labels.map { it.lowercase().trim() }
        for (w in want) for (o in ns) {
            val b = box(o) ?: continue
            if (o.optString("t").trim().lowercase() == w || o.optString("d").trim().lowercase() == w) return b
        }
        if (exactOnly) return null
        for (w in want) for (o in ns) {
            val b = box(o) ?: continue
            if (o.optString("t").lowercase().contains(w) || o.optString("d").lowercase().contains(w)) return b
        }
        return null
    }

    fun exec(ctx: Context, svc: JerryAccessibilityService, st: JSONObject): Res {
        val dm = ctx.resources.displayMetrics
        val w = dm.widthPixels; val h = dm.heightPixels
        when (st.optString("k")) {
            "click_any" -> {
                val arr = st.optJSONArray("labels") ?: JSONArray()
                val labels = (0 until arr.length()).map { arr.getString(it) }
                val exact = st.optBoolean("exact", false)
                val hold = st.optLong("hold", 0L)
                val region = st.optString("region")
                val b = locate(svc, labels, exact, region, h)
                if (b != null) {
                    val ok = if (hold > 0) svc.holdAt((b[0] + b[2]) / 2f, (b[1] + b[3]) / 2f, hold) else svc.tapRect(b)
                    return if (ok) Res(true, "", false, st.optLong("wait", 1400)) else Res(false, "", true)
                }
                if (!exact && hold == 0L && region.isEmpty()) for (l in labels) if (svc.clickByLabel(l) || svc.clickIme(listOf(l))) return Res(true, "", false, st.optLong("wait", 1400))
                return Res(false, "I couldn't find ${labels.firstOrNull() ?: "that"} in Instagram. The button may have a different name in your version.", true)
            }
            "dtap" -> { svc.doubleTap(); return Res(true, "", false, 900) }
            "hold" -> { val ok = svc.holdAt(w * st.optDouble("x", 0.5).toFloat(), h * st.optDouble("y", 0.5).toFloat(), st.optLong("ms", 2500)); return Res(ok, "", false, 600) }
            "tap_at" -> { val ok = svc.tapAt(w * st.optDouble("x", 0.5).toFloat(), h * st.optDouble("y", 0.5).toFloat()); return Res(ok, "", false, 900) }
            "swipe_h" -> { svc.swipeRow(0.5f, st.optString("dir", "left") == "left"); return Res(true, "", false, 1000) }
            "enter" -> { svc.imeEnter(); return Res(true, "", false, 1500) }
            "pace" -> { return Res(true, "", false, 2500L + rnd.nextInt(3500)) }
            "screen_text" -> {
                val n = st.optInt("n", 4)
                val kind = st.optString("kind", "post")
                val lines = ArrayList<Pair<Int, String>>()
                for (o in nodes(svc)) {
                    val b = box(o) ?: continue
                    val cy = (b[1] + b[3]) / 2
                    if (cy < h * 0.08 || cy > h * 0.92) continue
                    val t = o.optString("t").trim().ifEmpty { if (kind == "post") o.optString("d").trim() else "" }
                    if (t.length < 3 || t.length > 400) continue
                    if (t.lowercase() in SKIP || t.all { it.isDigit() || it in ",.: KkMm" }) continue
                    if (lines.none { it.second == t }) lines.add(cy to t)
                }
                lines.sortBy { it.first }
                var picked = lines.map { it.second }
                if (kind == "comments") picked = picked.filter { !it.lowercase().startsWith("comments") }
                if (picked.isEmpty()) return Res(false, "I couldn't read any text on this screen.")
                return Res(true, picked.take(n).joinToString(". "), false, 300)
            }
            "save_clip" -> {
                val cm = ctx.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
                val t = try { cm.primaryClip?.getItemAt(0)?.text?.toString()?.trim().orEmpty() } catch (_: Throwable) { "" }
                if (t.isEmpty()) return Res(false, "I couldn't read the copied link. Android may block clipboard reading in the background.")
                try { File(ctx.filesDir, "ig_links.txt").appendText(t + "\n") } catch (_: Throwable) {}
                return Res(true, "Saved the link to your Instagram links list.", false, 300)
            }
            "ig_followcheck" -> {
                val who = st.optString("name").ifBlank { "them" }
                val tx = nodes(svc).flatMap { listOf(it.optString("t").trim().lowercase(), it.optString("d").trim().lowercase()) }
                val m = when {
                    "following" in tx -> "You follow $who."
                    "requested" in tx -> "You asked to follow $who. They haven't accepted yet."
                    "follow back" in tx -> "You don't follow $who, but they follow you."
                    "follow" in tx -> "You don't follow $who."
                    else -> return Res(false, "I can't see a follow button. Open their profile first.")
                }
                return Res(true, m, false, 300)
            }
            "ig_bulk" -> {
                var out = Res(false, "The Instagram job didn't finish.")
                val latch = CountDownLatch(1)
                IgBulk.run(ctx, st) { ok, msg -> out = Res(ok, msg, false, 500); latch.countDown() }
                latch.await()
                return out
            }
        }
        return Res(false, "Unknown Instagram step.")
    }
}
