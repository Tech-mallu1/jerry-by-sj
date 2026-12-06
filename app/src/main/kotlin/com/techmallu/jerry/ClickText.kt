package com.techmallu.jerry

import android.content.Context
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/** "Click 256GB": read the words on the screen picture (live frame when the live screen is on) and tap the text you said.
 *  Works for words drawn on thumbnails and in apps whose buttons have no readable labels. */
object ClickText {
    private fun norm(s: String) = s.lowercase().replace(Regex("[^\\p{L}\\p{N}]+"), " ").trim()
    private class Cand(val text: String, val b: IntArray)

    private fun score(q: List<String>, line: String): Double {
        val l = norm(line)
        if (q.isEmpty() || l.isEmpty()) return 0.0
        if (l.contains(q.joinToString(" "))) return 1.0
        val toks = l.split(" ")
        val hit = q.count { w -> toks.any { it == w || (w.length >= 4 && (it.startsWith(w) || w.startsWith(it) && it.length >= 4 || near(it, w))) } }
        return hit.toDouble() / q.size
    }

    private fun near(a: String, b: String): Boolean {            // one letter off ("henri" / "henry")
        if (kotlin.math.abs(a.length - b.length) > 1 || a.length < 4) return false
        var i = 0; var j = 0; var miss = 0
        while (i < a.length && j < b.length) {
            if (a[i] == b[j]) { i++; j++ } else { miss++; if (miss > 1) return false; if (a.length > b.length) i++ else if (b.length > a.length) j++ else { i++; j++ } }
        }
        return miss + (a.length - i) + (b.length - j) <= 1
    }

    fun run(ctx: Context, query: String): Boolean {
        val svc = JerryAccessibilityService.instance ?: return false
        val q = norm(query.replace(Regex("(?i)\\s*-?\\s*(play video|button|icon)\\s*$"), "")).split(" ").filter { it.isNotEmpty() }.take(6)
        if (q.isEmpty()) return false
        val shot = CountDownLatch(1); var bmp: android.graphics.Bitmap? = null
        svc.screenshot { bmp = it; shot.countDown() }
        shot.await(5, TimeUnit.SECONDS)
        val b = bmp ?: return false
        val done = CountDownLatch(1); var lines: List<Ocr.Line> = emptyList()
        Ocr.lines(b) { lines = it; done.countDown() }
        done.await(7, TimeUnit.SECONDS)
        if (lines.isEmpty()) return false
        val cands = ArrayList<Cand>()
        val sorted = lines.sortedBy { it.b[1] }
        for ((i, l) in sorted.withIndex()) {
            cands.add(Cand(l.text, l.b))
            val n = sorted.getOrNull(i + 1) ?: continue
            val h = (l.b[3] - l.b[1]).coerceAtLeast(1)
            if (n.b[1] - l.b[3] < h && kotlin.math.abs(n.b[0] - l.b[0]) < b.width / 4)      // a wrapped second line of the same title
                cands.add(Cand(l.text + " " + n.text, intArrayOf(minOf(l.b[0], n.b[0]), l.b[1], maxOf(l.b[2], n.b[2]), n.b[3])))
        }
        var best: Cand? = null; var bs = 0.0
        for (c in cands) { val s = score(q, c.text); if (s > bs + 1e-9 || (s == bs && best != null && s > 0 && (c.b[3] - c.b[1]) < (best.b[3] - best.b[1]))) { best = c; bs = s } }
        val t = best ?: return false
        if (bs < (if (q.size == 1) 0.99 else 0.6)) return false
        return Vision.tapChecked((t.b[0] + t.b[2]) / 2, (t.b[1] + t.b[3]) / 2) || true
    }
}
