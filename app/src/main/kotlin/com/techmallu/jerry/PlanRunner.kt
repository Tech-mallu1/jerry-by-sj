package com.techmallu.jerry

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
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
    @Volatile private var deadline = 0L

    /** Why the last plan stopped, in plain words ("" if it did not fail). Jerry says it instead of a vague "I couldn't". */
    @Volatile var lastError = ""

    /** Stop whatever plan is running (the next step will not start). */
    fun cancel() { generation++ }

    fun run(ctx: Context, a: JSONObject, done: (Boolean) -> Unit) {
        val steps = a.optJSONArray("steps") ?: JSONArray()
        val pkg = a.optString("pkg")
        val svc = JerryAccessibilityService.instance
        val gen = ++generation
        lastError = ""
        deadline = a.optLong("deadline_ms", 0L).let { if (it > 0) System.currentTimeMillis() + it else 0L }
        if (pkg.isNotEmpty() && !Actions.openApp(ctx, pkg)) { done(false); return }
        val needsScreen = (0 until steps.length()).any { steps.getJSONObject(it).optString("op") !in setOf("open", "url", "wait") }
        if (needsScreen && svc == null) { done(false); return }
        next(ctx, steps, 0, pkg, gen, done)
    }

    /** Layer 3: nothing on the screen tree matched, so read the screen as a picture and tap the words. */
    private fun ocrThenHeal(svc: JerryAccessibilityService, labels: List<String>, ocr: List<String>, allowed: Collection<String>?, go: (Boolean) -> Unit) {
        val words = ocr.filter { !it.startsWith("id:") && it.isNotBlank() }
        if (words.isEmpty() || Build.VERSION.SDK_INT < 30) { selfHeal(svc, labels, allowed, go); return }
        svc.screenshot { bmp ->
            if (bmp == null) { selfHeal(svc, labels, allowed, go); return@screenshot }
            Ocr.find(bmp, words) { r ->
                if (r != null && svc.tapRect(r)) go(true) else selfHeal(svc, labels, allowed, go)
            }
        }
    }

    /** Press a safe "Not now / Skip / Don't allow" button if a pop-up is in the way. done(true) if something was dismissed. */
    private fun clearBlocker(svc: JerryAccessibilityService, expectedPkg: String, labels: List<String>, left: Int, cleared: Boolean, done: (Boolean) -> Unit) {
        if (left <= 0) { done(cleared); return }
        val snap = try { svc.snapshot() } catch (_: Exception) { null }
        if (snap == null) { done(cleared); return }
        val lab = try { Brain.screenBlocker(snap.json, snap.pkg, expectedPkg, JSONArray(labels).toString()) } catch (_: Throwable) { "" }
        if (lab.isEmpty() || lab == "None") { done(cleared); return }
        svc.waitAndClick(listOf(lab), null, true, 1_200, 0) { ok ->
            if (!ok) done(cleared) else ui.postDelayed({ clearBlocker(svc, expectedPkg, labels, left - 1, true, done) }, 500)
        }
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
        if (deadline > 0 && System.currentTimeMillis() > deadline) { lastError = "I ran out of time at step ${i + 1}."; done(false); return }
        val st = steps.getJSONObject(i)
        val svc = JerryAccessibilityService.instance
        val go = { ok: Boolean ->
            if (gen != generation) done(false)
            else if (ok && st.optBoolean("done_on_success")) done(true)      // e.g. a Downloads tab that was already on screen
            else if (ok || st.optBoolean("optional")) next(ctx, steps, i + 1, st.optString("pkg").ifEmpty { pkg }, gen, done)
            else {
                val what = st.optJSONArray("labels")?.optString(0)?.removePrefix("id:") ?: st.optString("op")
                if (lastError.isEmpty()) lastError = "I got stuck at step ${i + 1}, $what."
                done(false)
            }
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
                val ocr = ArrayList<String>()
                st.optJSONArray("ocr")?.let { o -> for (k in 0 until o.length()) ocr.add(o.getString(k)) }
                if (ocr.isEmpty()) ocr.addAll(labels)
                val t = st.optLong("timeout", 6_000)
                val verify = st.optDouble("verify", 0.0)
                // exact first (so "Like" doesn't hit "Dislike"), then anything that contains the label, then a scroll, then the picture (OCR), then the closest look-alike
                fun tryClick(cb: (Boolean) -> Unit) {
                    svc.waitAndClick(labels, allowed, true, t / 2, 0) { ok1 ->
                        if (ok1) cb(true)
                        else svc.waitAndClick(labels, allowed, false, t / 2, 0) { ok2 ->
                            if (ok2) cb(true)
                            else if (st.optBoolean("retry_scroll")) {
                                svc.swipe("down")
                                svc.waitAndClick(labels, allowed, false, 2_500, 600) { ok3 -> if (ok3) cb(true) else ocrThenHeal(svc, labels, ocr, allowed, cb) }
                            } else ocrThenHeal(svc, labels, ocr, allowed, cb)
                        }
                    }
                }
                val begin = {
                    val pre = if (verify > 0) try { svc.snapshot()?.json } catch (_: Exception) { null } else null
                    tryClick { ok ->
                        if (!ok || pre == null) go(ok)
                        else ui.postDelayed({
                            // closed loop: did the screen really change? if not, a pop-up probably took the tap
                            val post = try { svc.snapshot()?.json } catch (_: Exception) { null }
                            val d = if (post != null) Brain.screenDiff(pre, post) else 100.0
                            if (d >= verify) go(true)
                            else clearBlocker(svc, pkg, labels, 2, false) { cleared ->
                                if (!cleared) { lastError = "The screen did not change after step ${i + 1}, ${labels.firstOrNull()?.removePrefix("id:") ?: ""}."; go(false) }
                                else tryClick { ok2 -> if (!ok2) lastError = "Step ${i + 1} failed after closing a pop-up."; go(ok2) }
                            }
                        }, 700)
                    }
                }
                if (st.optBoolean("clear_blocker", true)) clearBlocker(svc, pkg, labels, 2, false) { begin() } else begin()
            }
            "mark" -> {
                if (svc == null) { go(false); return }
                val ok = svc.tapMark(st.optInt("x"), st.optInt("y"), st.optInt("sw"), st.optInt("sh"))
                ui.postDelayed({ go(ok) }, 600)
            }
            "ocr_click" -> {
                if (svc == null) { go(false); return }
                val words = ArrayList<String>()
                val arr = st.getJSONArray("labels")
                for (k in 0 until arr.length()) words.add(arr.getString(k))
                ocrThenHeal(svc, words, words, allowed) { go(it) }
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
