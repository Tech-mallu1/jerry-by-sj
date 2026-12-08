package com.techmallu.jerry

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.graphics.Rect
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.Executors

/**
 * Teach mode. The accessibility service reports your taps and scrolls here while Jerry is learning
 * (or waiting for you to show him a button). The Python side (teach.py) keeps the steps, names and matching.
 * Typed text, passwords and keyboard taps are never sent.
 */
object Teach {
    @Volatile var wants = false
    @Volatile var selfUntil = 0L                      // Jerry's own taps must not be recorded
    @Volatile var running = false
    private val worker = Executors.newSingleThreadExecutor()
    private val main = Handler(Looper.getMainLooper())

    fun markSelf(ms: Long = 1300L) { selfUntil = maxOf(selfUntil, SystemClock.uptimeMillis() + ms) }

    @Suppress("DEPRECATION")
    fun onClick(svc: JerryAccessibilityService, e: AccessibilityEvent) {
        if (!wants || running || TouchWatch.active || SystemClock.uptimeMillis() < selfUntil) return
        val pkg = e.packageName?.toString() ?: return
        if (pkg == svc.packageName) return
        val n = e.source ?: return
        try {
            if (n.isPassword || n.isEditable) return
            val r = Rect(); n.getBoundsInScreen(r)
            if (r.width() <= 0 || r.height() <= 0) return
            var t = n.text?.toString()?.trim().orEmpty()
            var d = n.contentDescription?.toString()?.trim().orEmpty()
            if (t.isEmpty() && d.isEmpty()) {              // the words are often on a child of the tapped box
                for (i in 0 until minOf(n.childCount, 4)) {
                    val c = n.getChild(i) ?: continue
                    try {
                        if (t.isEmpty()) t = c.text?.toString()?.trim().orEmpty()
                        if (d.isEmpty()) d = c.contentDescription?.toString()?.trim().orEmpty()
                    } finally { c.recycle() }
                }
            }
            val dm = svc.resources.displayMetrics
            val ev = JSONObject().put("pkg", pkg)
                .put("r", (n.viewIdResourceName ?: "").substringAfterLast('/'))
                .put("t", t.take(60)).put("d", d.take(100))
                .put("cl", (n.className?.toString() ?: "").substringAfterLast('.'))
                .put("b", JSONArray().put(r.left).put(r.top).put(r.right).put(r.bottom))
                .put("sw", dm.widthPixels).put("sh", dm.heightPixels)
            val ctx = svc.applicationContext
            worker.execute {
                val out = try { JSONObject(Brain.teachEvent(ev.toString())) } catch (_: Throwable) { JSONObject() }
                val say = out.optString("say")
                if (say.isNotBlank()) main.post { Speaker.speak(ctx, say, "en") }
            }
        } finally { n.recycle() }
    }

    fun onScroll(svc: JerryAccessibilityService, e: AccessibilityEvent) {
        if (!wants || running || TouchWatch.active || SystemClock.uptimeMillis() < selfUntil) return
        if (Build.VERSION.SDK_INT < 28) return
        val pkg = e.packageName?.toString() ?: return
        if (pkg == svc.packageName) return
        val dy = e.scrollDeltaY; val dx = e.scrollDeltaX
        val dir = when {
            Math.abs(dy) >= Math.abs(dx) && dy > 0 -> "down"
            Math.abs(dy) >= Math.abs(dx) && dy < 0 -> "up"
            dx > 0 -> "right"
            dx < 0 -> "left"
            else -> return
        }
        worker.execute { try { Brain.teachScroll(pkg, dir) } catch (_: Throwable) {} }
    }

    /** Replay a saved workflow: open its app, then tap/scroll each step, waiting for each button to show up. */
    fun run(ctx: Context, flow: JSONObject, finished: (Boolean, String) -> Unit) {
        val svc = JerryAccessibilityService.instance
        if (svc == null) { finished(false, "Turn on Jerry's screen access first."); return }
        val steps = flow.optJSONArray("steps") ?: JSONArray()
        val pkg = flow.optString("pkg")
        running = true
        markSelf(120_000L)
        if (pkg.isNotBlank()) {
            ctx.packageManager.getLaunchIntentForPackage(pkg)?.let {
                it.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP)
                try { ctx.startActivity(it) } catch (_: Throwable) {}
            }
        }
        var i = 0
        var tries = 0
        fun end(ok: Boolean, msg: String) { running = false; selfUntil = 0L; finished(ok, msg) }
        lateinit var step: Runnable
        step = Runnable {
            if (i >= steps.length()) { end(true, "Done."); return@Runnable }
            val st = steps.getJSONObject(i)
            when (st.optString("k")) {
                "scroll" -> { svc.swipe(st.optString("dir", "down")); i++; tries = 0; main.postDelayed(step, 1000); return@Runnable }
                // flowchart blocks
                "open" -> { Actions.openApp(ctx, st.optString("pkg")); i++; tries = 0; main.postDelayed(step, 2200); return@Runnable }
                "close" -> { Actions.closeApp(ctx, st.optString("pkg")); i++; tries = 0; main.postDelayed(step, 900); return@Runnable }
                "wait" -> { i++; tries = 0; main.postDelayed(step, st.optLong("ms", 1000)); return@Runnable }
                "type" -> {
                    if (!svc.typeText(st.optString("text"), true) && ++tries <= 6) { main.postDelayed(step, 600); return@Runnable }
                    i++; tries = 0; main.postDelayed(step, 600); return@Runnable
                }
                "url" -> {
                    val u = Uri.parse(st.optString("url"))
                    val it = Intent(Intent.ACTION_VIEW, u).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                    try { ctx.startActivity(Intent(it).setPackage("com.android.chrome")) } catch (_: Throwable) { try { ctx.startActivity(it) } catch (_: Throwable) {} }
                    i++; tries = 0; main.postDelayed(step, 3800); return@Runnable
                }
                "click_text" -> {
                    val want = st.optString("text")
                    Thread {
                        val ok = try { svc.clickByLabel(want) || ClickText.run(ctx, want) } catch (_: Throwable) { false }
                        main.post {
                            if (ok) { i++; tries = 0; main.postDelayed(step, 3000) }
                            else if (++tries > 8) end(false, "I couldn't find $want on the screen.")
                            else { svc.swipe("down"); main.postDelayed(step, 1200) }
                        }
                    }.start()
                    return@Runnable
                }
                "search" -> { Actions.pressSearch(); i++; tries = 0; main.postDelayed(step, 1200); return@Runnable }
                "back" -> { svc.back(); i++; tries = 0; main.postDelayed(step, 800); return@Runnable }
                "home" -> { svc.home(); i++; tries = 0; main.postDelayed(step, 800); return@Runnable }
            }
            val sample = st.optJSONObject("s")
            val snap = try { svc.snapshot() } catch (_: Throwable) { null }
            val b = if (sample != null && snap != null) Brain.teachMatch(sample.toString(), snap.json, snap.pkg, tries > 8) else ""
            if (b.isNotBlank()) {
                val a = JSONArray(b)
                svc.tapRect(intArrayOf(a.getInt(0), a.getInt(1), a.getInt(2), a.getInt(3)))
                i++; tries = 0
                main.postDelayed(step, 1400)
            } else if (++tries > 14) {
                val name = st.optString("l").ifBlank { "step ${i + 1}" }
                end(false, "I got stuck at $name. I couldn't find it on the screen.")
            } else main.postDelayed(step, 600)
        }
        main.postDelayed(step, if (pkg.isBlank()) 200 else 2000)
    }
}
