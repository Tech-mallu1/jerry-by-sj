package com.techmallu.jerry

import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import org.json.JSONArray
import org.json.JSONObject
import java.net.URLEncoder
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/**
 * Asks Google's AI Mode in the background: a picture of your screen is laid over everything (see [Curtain]), a new AI Mode page is opened
 * with the question in Chrome (or the Google app if it takes the link), the answer is read from the page as it finishes and scrolled through,
 * and then your own app is brought back. Only the chat panel changes on your screen. No API and no key.
 * The screen reading rules are in aimode.py. Blocking: always call from a worker thread.
 */
object GoogleAi {
    const val GOOGLE_APP = "com.google.android.googlequicksearchbox"
    private val ui = Handler(Looper.getMainLooper())

    /** [question] is what you said (saved and shown); [prompt] is what is typed into AI Mode (it carries the earlier chat as context).
     *  Returns (text for the screen, text to speak); the screen text is empty when there was no answer. */
    fun ask(ctx: Context, question: String, prompt: String): Pair<String, String> {
        // 1) Jerry's own hidden browser: nothing visible, no accessibility needed
        if (Prefs.flag(ctx, Prefs.AI_WEB, true)) {
            val web = AiWeb.ask(ctx, prompt)
            if (web != null) {
                val j = try { JSONObject(Brain.aiModeFinish(question, web)) } catch (_: Throwable) { null }
                if (j != null && j.optBoolean("ok")) return Pair(j.optString("show"), j.optString("say"))
            }
            // blocked, never answered or unreadable: use Chrome / the Google app on screen instead
        }
        // 2) the on-screen way (a picture of your screen covers it)
        val svc = JerryAccessibilityService.instance ?: return Pair("", "I couldn't reach AI Mode in the background, and the accessibility service is off for the on-screen way.")
        val h = ctx.resources.displayMetrics.heightPixels
        val prev = try { svc.foregroundPkg() } catch (_: Throwable) { "" }
        curtainUp(ctx, svc)
        try {
            val page = openNew(ctx, svc, prompt) ?: return Pair("", "I couldn't open AI Mode.")
            if (!waitForQuestion(svc, page, prompt, 20_000)) return Pair("", "I couldn't send the question to AI Mode.")
            val lines = collect(svc, page, prompt, h) ?: return Pair("", "Google AI Mode didn't answer in time.")
            val j = try { JSONObject(Brain.aiModeFinish(question, lines)) } catch (_: Throwable) { return Pair("", "I couldn't read the answer.") }
            return Pair(j.optString("show"), j.optString("say"))
        } finally {
            restore(ctx, svc, prev)
            SystemClock.sleep(700)
            Curtain.hide()
        }
    }

    private fun enc(s: String) = URLEncoder.encode(s, "UTF-8")

    private fun foreground(svc: JerryAccessibilityService) = try { svc.foregroundPkg() } catch (_: Throwable) { "" }

    /** Lays a picture of the current screen over everything, and keeps the chat panel above it. */
    private fun curtainUp(ctx: Context, svc: JerryAccessibilityService) {
        ChatWindow.setVisible(false)
        SystemClock.sleep(160)
        val latch = CountDownLatch(1)
        var bmp: Bitmap? = null
        ui.post { svc.screenshot { b -> bmp = b; latch.countDown() } }
        latch.await(3, TimeUnit.SECONDS)
        Curtain.show(ctx, bmp)
        SystemClock.sleep(200)
        ChatWindow.raise()
        ChatWindow.setVisible(true)
        SystemClock.sleep(150)
    }

    /** Back to the app you were in (or the home screen). */
    private fun restore(ctx: Context, svc: JerryAccessibilityService, prev: String) {
        val home = try {
            ctx.packageManager.resolveActivity(Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME), 0)?.activityInfo?.packageName ?: ""
        } catch (_: Throwable) { "" }
        val i = if (prev.isEmpty() || prev == home) null else ctx.packageManager.getLaunchIntentForPackage(prev)
        if (i == null) { svc.home(); return }
        try { ctx.startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) } catch (_: Throwable) { svc.home() }
    }

    /** Opens the AI Mode page; returns the package that shows it (Chrome, or the Google app). */
    private fun openNew(ctx: Context, svc: JerryAccessibilityService, q: String): String? {
        val uri = Uri.parse("https://www.google.com/search?udm=50&q=" + enc(q))
        val tries = listOf(Intent(Intent.ACTION_VIEW, uri).setPackage(GOOGLE_APP), Intent(Intent.ACTION_VIEW, uri))
        for (i in tries) {
            try { ctx.startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP)) } catch (_: Throwable) { continue }
            val end = SystemClock.uptimeMillis() + 14_000
            while (SystemClock.uptimeMillis() < end) {
                SystemClock.sleep(700)
                val s = try { svc.snapshot() } catch (_: Throwable) { null } ?: continue
                if (s.pkg != ctx.packageName && s.json.contains("ai mode", ignoreCase = true)) return s.pkg
            }
        }
        return null
    }

    /** The question shows as a bubble on the page: the answer that follows is the new one. */
    private fun waitForQuestion(svc: JerryAccessibilityService, page: String, q: String, ms: Long): Boolean {
        val key = q.lowercase().filter { it.isLetterOrDigit() || it == ' ' }.trim().take(24)
        if (key.length < 3) return true
        val end = SystemClock.uptimeMillis() + ms
        while (SystemClock.uptimeMillis() < end) {
            val s = try { svc.snapshot() } catch (_: Throwable) { null }
            if (s != null && s.pkg == page) {
                try {
                    val arr = JSONArray(s.json)
                    for (i in 0 until arr.length()) {
                        val o = arr.getJSONObject(i)
                        if (o.optBoolean("e")) continue
                        val t = (o.optString("t") + " " + o.optString("d")).lowercase().filter { it.isLetterOrDigit() || it == ' ' }
                        if (t.contains(key)) return true
                    }
                } catch (_: Throwable) {}
            }
            SystemClock.sleep(800)
        }
        return false
    }

    private fun lines(svc: JerryAccessibilityService, page: String, q: String, h: Int): Pair<String, Int>? {
        val s = try { svc.snapshot() } catch (_: Throwable) { null } ?: return null
        if (s.pkg != page) return null
        val l = Brain.aiModeExtract(s.json, q, h)
        var len = 0
        try { val a = JSONArray(l); for (i in 0 until a.length()) len += a.getString(i).length } catch (_: Throwable) {}
        return Pair(l, len)
    }

    /** Waits for the answer to stop growing, then scrolls through it collecting new lines. Returns the lines as JSON, or null on timeout. */
    private fun collect(svc: JerryAccessibilityService, page: String, q: String, h: Int): String? {
        val start = SystemClock.uptimeMillis()
        var last = -1; var stable = 0; var lost = 0
        while (SystemClock.uptimeMillis() - start < 70_000) {
            SystemClock.sleep(1500)
            val r = lines(svc, page, q, h)
            if (r == null) { if (++lost > 8) return null; continue }
            lost = 0
            if (r.second > 40 && r.second == last) stable++ else stable = 0
            last = r.second
            if (stable >= 3) break
        }
        if (stable < 3) return null
        var acc = "[]"
        fun take(): Int {
            val r = lines(svc, page, q, h) ?: return 0
            val m = JSONObject(Brain.aiModeMerge(acc, r.first))
            acc = m.getJSONArray("acc").toString()
            return m.optInt("new")
        }
        take()
        var idle = 0; var rounds = 0
        while (idle < 3 && rounds++ < 30) {
            svc.swipe("down")
            SystemClock.sleep(if (idle == 2) 2500 else 1000)       // at the end, wait a little in case the last lines are still being written
            if (take() == 0) idle++ else idle = 0
        }
        return acc
    }
}
