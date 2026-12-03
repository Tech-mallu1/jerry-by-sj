package com.techmallu.jerry

import android.content.Context
import android.content.Intent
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
 * Asks Google's AI Mode in the Google app, through the screen: opens a new AI Mode chat with the question (or types a follow-up in the
 * chat that is already open), waits until the answer has finished being written, scrolls through it and collects every line.
 * The screen reading rules are in aimode.py. No API and no key are used.
 * Blocking: always call from a worker thread.
 */
object GoogleAi {
    const val PKG = "com.google.android.googlequicksearchbox"
    private val ui = Handler(Looper.getMainLooper())

    /** (text for the screen, text to speak). The screen text is empty when there was no answer. */
    fun ask(ctx: Context, question: String): Pair<String, String> {
        val svc = JerryAccessibilityService.instance ?: return Pair("", "Turn on Jerry's accessibility service first.")
        val h = ctx.resources.displayMetrics.heightPixels
        var follow = ChatWindow.isOpen() && ChatWindow.hasAnswer() && bringBack(ctx, svc)
        if (follow) {
            if (!typeFollowUp(svc, question)) follow = false
        }
        if (!follow && !openNew(ctx, svc, question)) return Pair("", "I couldn't open AI Mode in the Google app.")
        if (!waitForQuestion(svc, question, 18_000)) return Pair("", "I couldn't send the question in AI Mode.")
        val lines = collect(svc, question, h) ?: return Pair("", "Google AI Mode didn't answer in time.")
        val j = try { JSONObject(Brain.aiModeFinish(question, lines)) } catch (_: Throwable) { return Pair("", "I couldn't read the answer.") }
        return Pair(j.optString("show"), j.optString("say"))
    }

    private fun enc(s: String) = URLEncoder.encode(s, "UTF-8")

    private fun foreground(svc: JerryAccessibilityService) = try { svc.foregroundPkg() } catch (_: Throwable) { "" }

    private fun onAiModeScreen(svc: JerryAccessibilityService): Boolean {
        val s = try { svc.snapshot() } catch (_: Throwable) { null } ?: return false
        return s.pkg == PKG && s.json.contains("ask anything", ignoreCase = true)
    }

    /** The AI Mode chat from earlier: bring the Google app forward and check it is still on that screen. */
    private fun bringBack(ctx: Context, svc: JerryAccessibilityService): Boolean {
        if (foreground(svc) != PKG) {
            val i = ctx.packageManager.getLaunchIntentForPackage(PKG) ?: return false
            try { ctx.startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) } catch (_: Throwable) { return false }
            SystemClock.sleep(1800)
        }
        return onAiModeScreen(svc)
    }

    private fun openNew(ctx: Context, svc: JerryAccessibilityService, q: String): Boolean {
        val uri = Uri.parse("https://www.google.com/search?udm=50&q=" + enc(q))
        val tries = listOf(Intent(Intent.ACTION_VIEW, uri).setPackage(PKG), Intent(Intent.ACTION_VIEW, uri))
        for (i in tries) {
            try { ctx.startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP)) } catch (_: Throwable) { continue }
            val end = SystemClock.uptimeMillis() + 9000
            while (SystemClock.uptimeMillis() < end) {
                SystemClock.sleep(700)
                if (foreground(svc) == PKG) return true
            }
            if (i.`package` == null) break
        }
        return false
    }

    private fun awaitMain(block: ((Boolean) -> Unit) -> Unit): Boolean {
        val latch = CountDownLatch(1)
        var r = false
        ui.post { block { ok -> r = ok; latch.countDown() } }
        latch.await(20, TimeUnit.SECONDS)
        return r
    }

    private fun typeFollowUp(svc: JerryAccessibilityService, q: String): Boolean {
        var has = awaitMain { cb -> svc.awaitEditable(1500, cb) }
        if (!has) {
            awaitMain { cb -> svc.waitAndClick(listOf("Ask anything"), setOf(PKG), false, 3000, 0, cb) }
            has = awaitMain { cb -> svc.awaitEditable(4000, cb) }
        }
        if (!has) return false
        if (!svc.typeText(q, true)) return false
        SystemClock.sleep(500)
        if (!svc.imeEnter()) awaitMain { cb -> svc.waitAndClick(listOf("Submit", "Send", "Search"), setOf(PKG), true, 3000, 0, cb) }
        if (waitForQuestion(svc, q, 5000)) return true
        awaitMain { cb -> svc.waitAndClick(listOf("Submit", "Send"), setOf(PKG), true, 3000, 0, cb) }
        return true                                   // the caller checks again with a longer wait
    }

    /** The question shows as a bubble (not as text still in the box): the answer that follows is the new one. */
    private fun waitForQuestion(svc: JerryAccessibilityService, q: String, ms: Long): Boolean {
        val key = q.lowercase().filter { it.isLetterOrDigit() || it == ' ' }.trim().take(24)
        if (key.length < 3) return true
        val end = SystemClock.uptimeMillis() + ms
        while (SystemClock.uptimeMillis() < end) {
            val s = try { svc.snapshot() } catch (_: Throwable) { null }
            if (s != null && s.pkg == PKG) {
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

    private fun lines(svc: JerryAccessibilityService, q: String, h: Int): Pair<String, Int>? {
        val s = try { svc.snapshot() } catch (_: Throwable) { null } ?: return null
        if (s.pkg != PKG) return null
        val l = Brain.aiModeExtract(s.json, q, h)
        var len = 0
        try { val a = JSONArray(l); for (i in 0 until a.length()) len += a.getString(i).length } catch (_: Throwable) {}
        return Pair(l, len)
    }

    /** Waits for the answer to stop growing, then scrolls through it collecting new lines. Returns the lines as JSON, or null on timeout. */
    private fun collect(svc: JerryAccessibilityService, q: String, h: Int): String? {
        val start = SystemClock.uptimeMillis()
        var last = -1; var stable = 0; var lost = 0
        while (SystemClock.uptimeMillis() - start < 70_000) {
            SystemClock.sleep(1500)
            val r = lines(svc, q, h)
            if (r == null) { if (++lost > 8) return null; continue }
            lost = 0
            if (r.second > 40 && r.second == last) stable++ else stable = 0
            last = r.second
            if (stable >= 3) break
        }
        if (stable < 3) return null
        var acc = "[]"
        fun take(): Int {
            val r = lines(svc, q, h) ?: return 0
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
