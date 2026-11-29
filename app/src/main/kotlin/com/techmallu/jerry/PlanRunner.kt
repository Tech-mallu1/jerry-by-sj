package com.techmallu.jerry

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Handler
import android.os.Looper
import org.json.JSONArray
import org.json.JSONObject

/**
 * Layer 4 of Jerry's brain: runs the steps the Python planner made, one after another.
 *
 * Step ops: open, url, wait, click, type, enter, await_edit, back, scroll, first_result, first_video.
 * A click tries every label in the list (exact match first, then "contains"); a step marked retry_scroll
 * scrolls once and tries again. A step marked optional is skipped when it fails; otherwise the plan stops
 * and reports failure.
 */
object PlanRunner {
    private val ui = Handler(Looper.getMainLooper())
    @Volatile private var generation = 0

    /** Stop whatever plan is running (the next step will not start). */
    fun cancel() { generation++ }

    fun run(ctx: Context, a: JSONObject, done: (Boolean) -> Unit) {
        val steps = a.optJSONArray("steps") ?: JSONArray()
        val pkg = a.optString("pkg")
        val svc = JerryAccessibilityService.instance
        val gen = ++generation
        if (pkg.isNotEmpty() && !Actions.openApp(ctx, pkg)) { done(false); return }
        val needsScreen = (0 until steps.length()).any { steps.getJSONObject(it).optString("op") !in setOf("open", "url", "wait") }
        if (needsScreen && svc == null) { done(false); return }
        next(ctx, steps, 0, pkg, gen, done)
    }

    /** Layer 2 repairing itself: the button wasn't found, so press the closest-looking visible one and remember it. */
    private fun selfHeal(svc: JerryAccessibilityService, labels: List<String>, allowed: Collection<String>?, go: (Boolean) -> Unit) {
        val snap = try { svc.snapshot() } catch (_: Exception) { null }
        if (snap == null) { go(false); return }
        val key = Brain.appKey(snap.pkg)
        val found = if (key.isNotEmpty()) Brain.heal(key, JSONArray(labels).toString(), snap.json) else ""
        if (found.isEmpty() || found == "None") { go(false); return }
        svc.waitAndClick(listOf(found), allowed, true, 1_500, 0) { ok ->
            if (ok) Brain.learnAlias(key, labels.firstOrNull { !it.startsWith("id:") } ?: labels[0], found)
            go(ok)
        }
    }

    private fun next(ctx: Context, steps: JSONArray, i: Int, pkg: String, gen: Int, done: (Boolean) -> Unit) {
        if (gen != generation) { done(false); return }
        if (i >= steps.length()) { done(true); return }
        val st = steps.getJSONObject(i)
        val svc = JerryAccessibilityService.instance
        val go = { ok: Boolean ->
            if (gen != generation) done(false)
            else if (ok && st.optBoolean("done_on_success")) done(true)      // e.g. a Downloads tab that was already on screen
            else if (ok || st.optBoolean("optional")) next(ctx, steps, i + 1, st.optString("pkg").ifEmpty { pkg }, gen, done)
            else done(false)
        }
        val allowed: Collection<String>? = if (pkg.isNotEmpty()) setOf(pkg) else null
        when (st.optString("op")) {
            "open" -> go(Actions.openApp(ctx, st.getString("pkg")))
            "url" -> {
                val u = Intent(Intent.ACTION_VIEW, Uri.parse(st.getString("url")))
                val p = st.optString("pkg")
                if (p.isNotEmpty()) u.setPackage(p)
                u.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                go(try { ctx.startActivity(u); true } catch (_: Exception) {
                    try { u.setPackage(null); ctx.startActivity(u); true } catch (_: Exception) { false }
                })
            }
            "wait" -> ui.postDelayed({ go(true) }, st.optLong("ms", 500))
            "click" -> {
                if (svc == null) { go(false); return }
                val labels = ArrayList<String>()
                val arr = st.getJSONArray("labels")
                for (k in 0 until arr.length()) labels.add(arr.getString(k))
                val t = st.optLong("timeout", 6_000)
                // exact first (so "Like" doesn't hit "Dislike"), then anything that contains the label
                svc.waitAndClick(labels, allowed, true, t / 2, 0) { ok1 ->
                    if (ok1) go(true)
                    else svc.waitAndClick(labels, allowed, false, t / 2, 0) { ok2 ->
                        if (ok2) go(true)
                        else if (st.optBoolean("retry_scroll")) {
                            svc.swipe("down")
                            svc.waitAndClick(labels, allowed, false, 2_500, 600) { ok3 -> if (ok3) go(true) else selfHeal(svc, labels, allowed, go) }
                        } else selfHeal(svc, labels, allowed, go)
                    }
                }
            }
            "type" -> go(svc?.typeText(st.getString("text"), true) ?: false)
            "enter" -> go(svc?.imeEnter() ?: false)
            "await_edit" -> { if (svc == null) go(false) else svc.awaitEditable(st.optLong("timeout", 6_000)) { go(it) } }
            "back" -> go(svc?.back() ?: false)
            "scroll" -> go(svc?.swipe(st.optString("dir", "down")) ?: false)
            "first_result" -> { if (svc == null) go(false) else svc.tapFirstResult(st.optLong("timeout", 9_000), 1_200) { go(it) } }
            "first_video" -> { if (svc == null) go(false) else svc.playFirstVideo(allowed, st.optLong("timeout", 12_000), 1_500) { go(it) } }
            else -> go(true)
        }
    }
}
