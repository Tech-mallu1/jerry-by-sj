package com.techmallu.jerry

import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.GestureDescription
import android.content.Intent
import android.graphics.Path
import android.graphics.Rect
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo
import org.json.JSONArray
import org.json.JSONObject

/**
 * Jerry's eyes and hands. It does nothing on its own: it only reads the screen or taps when
 * the voice service asks it to, after you confirmed.
 */
class JerryAccessibilityService : AccessibilityService() {

    companion object {
        @Volatile var instance: JerryAccessibilityService? = null
        val SEND_LABELS = listOf("send", "അയയ്ക്കുക", "അയക്കുക", "भेजें", "send message")
        private const val MAX_NODES = 350
    }

    private val main = Handler(Looper.getMainLooper())

    override fun onServiceConnected() { instance = this }
    override fun onUnbind(intent: Intent?): Boolean { instance = null; return super.onUnbind(intent) }
    override fun onDestroy() { instance = null; super.onDestroy() }
    override fun onAccessibilityEvent(event: AccessibilityEvent?) {}
    override fun onInterrupt() {}

    // ------------------------------------------------------------ reading
    class Snapshot(val pkg: String, val json: String)

    /** Everything visible on screen as [{i,t,d,c,e}] for the Python brain. */
    fun snapshot(): Snapshot? {
        val root = rootInActiveWindow ?: return null
        return try {
            val arr = JSONArray()
            walk(root, false, arr, 0)
            Snapshot(root.packageName?.toString() ?: "", arr.toString())
        } finally {
            recycle(root)
        }
    }

    private fun walk(n: AccessibilityNodeInfo, clickableAbove: Boolean, out: JSONArray, depth: Int) {
        if (out.length() >= MAX_NODES || depth > 40 || !n.isVisibleToUser) return
        val t = n.text?.toString()?.trim().orEmpty()
        val d = n.contentDescription?.toString()?.trim().orEmpty()
        val clickable = clickableAbove || n.isClickable
        if (t.isNotEmpty() || d.isNotEmpty()) {
            out.put(
                JSONObject().put("i", out.length()).put("t", t.take(120)).put("d", d.take(120))
                    .put("c", clickable).put("e", n.isEditable)
            )
        }
        for (i in 0 until n.childCount) {
            val ch = n.getChild(i) ?: continue
            try { walk(ch, clickable, out, depth + 1) } finally { recycle(ch) }
        }
    }

    // ------------------------------------------------------------ finding + clicking
    private fun matches(s: String?, label: String, exact: Boolean): Boolean {
        if (s.isNullOrBlank()) return false
        val a = s.trim()
        return if (exact) a.equals(label, true) || a.take(120).equals(label, true) else a.contains(label, true)
    }

    private fun find(n: AccessibilityNodeInfo, label: String, exact: Boolean, depth: Int = 0): AccessibilityNodeInfo? {
        if (depth > 40) return null
        if (n.isVisibleToUser &&
            (matches(n.text?.toString(), label, exact) || matches(n.contentDescription?.toString(), label, exact))
        ) return n
        for (i in 0 until n.childCount) {
            val ch = n.getChild(i) ?: continue
            val r = find(ch, label, exact, depth + 1)
            if (r != null) return r
            recycle(ch)
        }
        return null
    }

    private fun findEditable(n: AccessibilityNodeInfo, depth: Int = 0): AccessibilityNodeInfo? {
        if (depth > 40) return null
        if (n.isEditable && n.isVisibleToUser) return n
        for (i in 0 until n.childCount) {
            val ch = n.getChild(i) ?: continue
            val r = findEditable(ch, depth + 1)
            if (r != null) return r
            recycle(ch)
        }
        return null
    }

    private fun clickNode(node: AccessibilityNodeInfo): Boolean {
        var cur: AccessibilityNodeInfo? = node
        var hops = 0
        while (cur != null && hops < 8) {
            if (cur.isClickable && cur.isEnabled && cur.performAction(AccessibilityNodeInfo.ACTION_CLICK)) return true
            cur = cur.parent
            hops++
        }
        val r = Rect()
        node.getBoundsInScreen(r)
        return r.width() > 0 && r.height() > 0 && tap(r.exactCenterX(), r.exactCenterY())
    }

    /** Click the on-screen element called [label] (exact first, then partial). */
    fun clickByLabel(label: String): Boolean {
        val root = rootInActiveWindow ?: return false
        return try {
            val n = find(root, label, true) ?: find(root, label, false)
            n != null && clickNode(n)
        } finally {
            recycle(root)
        }
    }

    /** Wait (polling) until one of [labels] shows up in an allowed app window, then click it. */
    fun waitAndClick(
        labels: List<String>, pkgs: Collection<String>?, exact: Boolean,
        timeoutMs: Long, initialDelayMs: Long, done: (Boolean) -> Unit
    ) {
        val start = SystemClock.uptimeMillis()
        val step = object : Runnable {
            override fun run() {
                var ok = false
                val root = rootInActiveWindow
                if (root != null) {
                    try {
                        val pkg = root.packageName?.toString()
                        if (pkgs == null || (pkg != null && pkg in pkgs)) {
                            for (l in labels) {
                                val n = find(root, l, exact)
                                if (n != null && clickNode(n)) { ok = true; break }
                            }
                        }
                    } finally {
                        recycle(root)
                    }
                }
                when {
                    ok -> done(true)
                    SystemClock.uptimeMillis() - start > timeoutMs -> done(false)
                    else -> main.postDelayed(this, 350)
                }
            }
        }
        main.postDelayed(step, initialDelayMs)
    }

    /** Type [text] into the first editable field on screen. */
    fun typeText(text: String): Boolean {
        val root = rootInActiveWindow ?: return false
        return try {
            val n = findEditable(root) ?: return false
            val args = Bundle().apply {
                putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, text)
            }
            n.performAction(AccessibilityNodeInfo.ACTION_FOCUS)
            n.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, args)
        } finally {
            recycle(root)
        }
    }

    // ------------------------------------------------------------ gestures
    private fun stroke(x1: Float, y1: Float, x2: Float, y2: Float, ms: Long): Boolean {
        val p = Path().apply { moveTo(x1, y1); if (x1 != x2 || y1 != y2) lineTo(x2, y2) }
        val g = GestureDescription.Builder()
            .addStroke(GestureDescription.StrokeDescription(p, 0, ms.coerceAtLeast(1)))
            .build()
        return dispatchGesture(g, null, null)
    }

    private fun tap(x: Float, y: Float) = stroke(x, y, x, y, 60)

    /** dir = the way the content should move into view: "down" scrolls the page down. */
    fun swipe(dir: String): Boolean {
        val dm = resources.displayMetrics
        val w = dm.widthPixels.toFloat()
        val h = dm.heightPixels.toFloat()
        return when (dir) {
            "down" -> stroke(w / 2, h * 0.72f, w / 2, h * 0.28f, 280)
            "up" -> stroke(w / 2, h * 0.28f, w / 2, h * 0.72f, 280)
            "left" -> stroke(w * 0.8f, h / 2, w * 0.2f, h / 2, 280)
            "right" -> stroke(w * 0.2f, h / 2, w * 0.8f, h / 2, 280)
            else -> false
        }
    }

    fun back() = performGlobalAction(GLOBAL_ACTION_BACK)
    fun home() = performGlobalAction(GLOBAL_ACTION_HOME)

    @Suppress("DEPRECATION")
    private fun recycle(n: AccessibilityNodeInfo?) {
        try { n?.recycle() } catch (_: Exception) {}
    }
}
