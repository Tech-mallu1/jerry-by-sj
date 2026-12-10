package com.techmallu.jerry

import android.os.Handler
import android.os.Looper
import org.json.JSONArray

/** "find <words> on this screen": looks for the words on screen (scrolling down, then back up) and reads out the text around them. */
object ScreenFind {
    private val ui = Handler(Looper.getMainLooper())

    private fun lines(svc: JerryAccessibilityService): List<String> {
        val out = ArrayList<String>()
        try {
            val arr = JSONArray(svc.snapshot()?.json ?: return out)
            for (k in 0 until arr.length()) {
                val o = arr.getJSONObject(k)
                for (t in listOf(o.optString("t"), o.optString("d"))) { val x = t.trim(); if (x.isNotEmpty() && x !in out) out.add(x) }
            }
        } catch (_: Throwable) {}
        return out
    }

    fun run(svc: JerryAccessibilityService, kw: String, done: (String) -> Unit) {
        val words = Regex("[a-z0-9]+").findAll(kw.lowercase()).map { it.value }.toList()
        if (words.isEmpty()) return done("What should I look for?")
        fun hit(ls: List<String>): String? {
            val i = ls.indexOfFirst { l -> val x = l.lowercase(); words.all { it in x } }
            if (i < 0) return null
            val body = ls.subList(i, minOf(ls.size, i + 5)).joinToString(". ").take(400)
            return "Found it. $body"
        }
        fun step(n: Int, phase: Int, lastSig: Int, unchanged: Int) {
            val ls = lines(svc)
            hit(ls)?.let { return done(it) }
            val sig = ls.joinToString("|").hashCode()
            val un = if (sig == lastSig) unchanged + 1 else 0
            if (n >= 40) return done("I couldn't find $kw on this screen.")
            if (un >= 2) {                                   // end of the page in this direction
                if (phase == 0) { ui.postDelayed({ step(n + 1, 1, 0, 0) }, 100); return }
                return done("I couldn't find $kw on this screen.")
            }
            svc.swipe(if (phase == 0) "down" else "up")
            ui.postDelayed({ step(n + 1, phase, sig, un) }, 900)
        }
        step(0, 0, 0, 0)
    }
}
