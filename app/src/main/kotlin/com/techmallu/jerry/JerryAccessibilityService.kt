package com.techmallu.jerry

import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.GestureDescription
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.graphics.Path
import android.graphics.Rect
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo
import android.view.accessibility.AccessibilityWindowInfo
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
        val ENTER_LABELS = listOf("search", "go", "done", "send", "enter", "next", "തിരയുക")
        private const val MAX_NODES = 400
        const val TILE_OK = 1
        const val TILE_ALREADY = 2
        const val TILE_FAIL = 0
    }

    private val main = Handler(Looper.getMainLooper())

    override fun onServiceConnected() { instance = this }
    override fun onUnbind(intent: Intent?): Boolean { instance = null; return super.onUnbind(intent) }
    override fun onDestroy() { instance = null; super.onDestroy() }
    override fun onAccessibilityEvent(event: AccessibilityEvent?) {}
    override fun onInterrupt() {}

    // ------------------------------------------------------------ which window?
    /**
     * The window the user is really looking at. Jerry's own overlay/app must not win, and some
     * phones return null or a system window from rootInActiveWindow, so we also look at all windows.
     */
    private fun targetRoot(): AccessibilityNodeInfo? {
        val active = try { rootInActiveWindow } catch (_: Exception) { null }
        if (active != null && active.packageName?.toString() != packageName) return active
        try {
            val ws = windows
            if (ws != null) {
                for (w in ws.sortedByDescending { it.layer }) {
                    if (w.type != AccessibilityWindowInfo.TYPE_APPLICATION &&
                        w.type != AccessibilityWindowInfo.TYPE_SYSTEM
                    ) continue
                    val r = w.root ?: continue
                    if (r.packageName?.toString() == packageName) { recycle(r); continue }
                    return r
                }
            }
        } catch (_: Exception) {}
        return active
    }

    // ------------------------------------------------------------ reading
    class Snapshot(val pkg: String, val json: String)

    /** Everything on screen as [{i,t,d,r,c,e}] for the Python brain. */
    fun snapshot(): Snapshot? {
        val root = targetRoot() ?: return null
        return try {
            var arr = JSONArray()
            walk(root, false, arr, 0, true)
            if (arr.length() == 0) {        // some apps report nothing as "visible": try again without that filter
                arr = JSONArray()
                walk(root, false, arr, 0, false)
            }
            Snapshot(root.packageName?.toString() ?: "", arr.toString())
        } finally {
            recycle(root)
        }
    }

    private fun idTail(n: AccessibilityNodeInfo): String {
        val id = try { n.viewIdResourceName } catch (_: Exception) { null } ?: return ""
        return id.substringAfter('/', id)
    }

    private fun walk(n: AccessibilityNodeInfo, clickableAbove: Boolean, out: JSONArray, depth: Int, visibleOnly: Boolean) {
        if (out.length() >= MAX_NODES || depth > 45) return
        if (visibleOnly && !n.isVisibleToUser) return
        val t = n.text?.toString()?.trim().orEmpty()
        val d = n.contentDescription?.toString()?.trim().orEmpty()
        val r = idTail(n)
        val clickable = clickableAbove || n.isClickable
        // icon-only buttons often have no text at all, only an id like "like_button"
        val keep = t.isNotEmpty() || d.isNotEmpty() || (r.isNotEmpty() && n.isClickable)
        if (keep) {
            out.put(
                JSONObject().put("i", out.length()).put("t", t.take(120)).put("d", d.take(120))
                    .put("r", r).put("c", clickable).put("e", n.isEditable)
            )
        }
        for (i in 0 until n.childCount) {
            val ch = n.getChild(i) ?: continue
            try { walk(ch, clickable, out, depth + 1, visibleOnly) } finally { recycle(ch) }
        }
    }

    // ------------------------------------------------------------ finding + clicking
    private fun matches(s: String?, label: String, exact: Boolean): Boolean {
        if (s.isNullOrBlank()) return false
        val a = s.trim()
        return if (exact) a.equals(label, true) || a.take(120).equals(label, true) else a.contains(label, true)
    }

    private fun find(n: AccessibilityNodeInfo, label: String, exact: Boolean, depth: Int = 0, visibleOnly: Boolean = true): AccessibilityNodeInfo? {
        if (depth > 45) return null
        if (visibleOnly && !n.isVisibleToUser) return null
        val hit = if (label.startsWith("id:")) {
            val want = label.substring(3)
            val tail = idTail(n)
            want.isNotEmpty() && tail.isNotEmpty() && (if (exact) tail.equals(want, true) else tail.contains(want, true))
        } else {
            matches(n.text?.toString(), label, exact) || matches(n.contentDescription?.toString(), label, exact)
        }
        if (hit) return n
        for (i in 0 until n.childCount) {
            val ch = n.getChild(i) ?: continue
            val r = find(ch, label, exact, depth + 1, visibleOnly)
            if (r != null) return r
            recycle(ch)
        }
        return null
    }

    private fun findEditable(n: AccessibilityNodeInfo, depth: Int = 0): AccessibilityNodeInfo? {
        if (depth > 45) return null
        if (n.isEditable && n.isVisibleToUser) return n
        for (i in 0 until n.childCount) {
            val ch = n.getChild(i) ?: continue
            val r = findEditable(ch, depth + 1)
            if (r != null) return r
            recycle(ch)
        }
        return null
    }

    private fun clickableAncestor(node: AccessibilityNodeInfo): AccessibilityNodeInfo? {
        var cur: AccessibilityNodeInfo? = node
        var hops = 0
        while (cur != null && hops < 8) {
            if (cur.isClickable && cur.isEnabled) return cur
            cur = cur.parent
            hops++
        }
        return null
    }

    private fun clickNode(node: AccessibilityNodeInfo): Boolean {
        val c = clickableAncestor(node)
        if (c != null && c.performAction(AccessibilityNodeInfo.ACTION_CLICK)) return true
        val r = Rect()
        node.getBoundsInScreen(r)
        return r.width() > 0 && r.height() > 0 && tap(r.exactCenterX(), r.exactCenterY())
    }

    /** Click the on-screen element called [label] ("id:name" matches a view id). Exact first, then partial. */
    fun clickByLabel(label: String): Boolean {
        val root = targetRoot() ?: return false
        return try {
            val n = find(root, label, true) ?: find(root, label, false) ?: find(root, label, false, 0, false)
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
                val root = targetRoot()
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

    // ------------------------------------------------------------ typing
    private fun focusedEditable(root: AccessibilityNodeInfo): AccessibilityNodeInfo? {
        val f = try { root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT) } catch (_: Exception) { null }
        if (f != null && f.isEditable) return f
        return findEditable(root)
    }

    private fun currentText(n: AccessibilityNodeInfo): String {
        val t = n.text?.toString().orEmpty()
        if (Build.VERSION.SDK_INT >= 26 && n.isShowingHintText) return ""
        return t
    }

    private fun setText(n: AccessibilityNodeInfo, text: String): Boolean {
        val args = Bundle().apply {
            putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, text)
        }
        return n.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, args)
    }

    /** Type [text] at the end of what is already in the focused (or first) text box. */
    fun typeText(text: String): Boolean {
        val root = targetRoot() ?: return false
        return try {
            val n = focusedEditable(root) ?: return false
            n.performAction(AccessibilityNodeInfo.ACTION_FOCUS)
            val cur = currentText(n)
            val joined = if (cur.isEmpty()) text else if (cur.endsWith(" ")) cur + text else "$cur $text"
            if (setText(n, joined)) return true
            // fallback: paste through the clipboard
            val cm = getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
            cm.setPrimaryClip(ClipData.newPlainText("jerry", text))
            n.performAction(AccessibilityNodeInfo.ACTION_PASTE)
        } catch (_: Exception) {
            false
        } finally {
            recycle(root)
        }
    }

    fun clearText(): Boolean {
        val root = targetRoot() ?: return false
        return try {
            val n = focusedEditable(root) ?: return false
            setText(n, "")
        } catch (_: Exception) {
            false
        } finally {
            recycle(root)
        }
    }

    /** Press the keyboard's Enter / Search / Go. */
    fun imeEnter(): Boolean {
        val root = targetRoot() ?: return false
        try {
            if (Build.VERSION.SDK_INT >= 30) {
                val n = focusedEditable(root)
                if (n != null && n.performAction(AccessibilityNodeInfo.AccessibilityAction.ACTION_IME_ENTER.id)) return true
            }
            for (l in ENTER_LABELS) {
                val n = find(root, l, true)
                if (n != null && clickNode(n)) return true
            }
        } catch (_: Exception) {
        } finally {
            recycle(root)
        }
        return false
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

    /** Two quick taps in the middle of the screen (like a video / photo). */
    fun doubleTap(): Boolean {
        val dm = resources.displayMetrics
        val x = dm.widthPixels / 2f
        val y = dm.heightPixels / 2f
        val first = tap(x, y)
        main.postDelayed({ tap(x, y) }, 140)
        return first
    }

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

    fun globalOp(op: String): Boolean = when (op) {
        "recents" -> performGlobalAction(GLOBAL_ACTION_RECENTS)
        "notifications" -> performGlobalAction(GLOBAL_ACTION_NOTIFICATIONS)
        "quick_settings" -> performGlobalAction(GLOBAL_ACTION_QUICK_SETTINGS)
        else -> false
    }

    // ------------------------------------------------------------ quick settings tiles
    private val ON_RE = Regex("(^|[^a-z])on($|[^a-z])")
    private val OFF_RE = Regex("(^|[^a-z])off($|[^a-z])")

    /** true = on, false = off, null = unknown. */
    private fun tileIsOn(node: AccessibilityNodeInfo): Boolean? {
        var cur: AccessibilityNodeInfo? = node
        var hops = 0
        while (cur != null && hops < 5) {
            if (cur.isCheckable) return cur.isChecked
            cur = cur.parent
            hops++
        }
        val sb = StringBuilder()
        sb.append(node.text ?: "").append(' ').append(node.contentDescription ?: "")
        val anc = clickableAncestor(node)
        if (anc != null) sb.append(' ').append(anc.contentDescription ?: "").append(' ').append(anc.text ?: "")
        val s = sb.toString().lowercase()
        return when {
            OFF_RE.containsMatchIn(s) -> false
            ON_RE.containsMatchIn(s) -> true
            anc != null && anc.isSelected -> true
            else -> null
        }
    }

    /**
     * Open the quick-settings panel, find the tile called one of [names] and switch it to [want]
     * ("on" / "off" / "toggle"). [cb] gets TILE_OK, TILE_ALREADY or TILE_FAIL.
     */
    fun toggleTile(names: List<String>, want: String, cb: (Int) -> Unit) {
        if (!performGlobalAction(GLOBAL_ACTION_QUICK_SETTINGS)) { cb(TILE_FAIL); return }
        val start = SystemClock.uptimeMillis()
        var pulled = false
        var paged = false
        val step = object : Runnable {
            override fun run() {
                var result = -1
                val root = try { rootInActiveWindow } catch (_: Exception) { null }
                if (root != null) {
                    try {
                        var tile: AccessibilityNodeInfo? = null
                        for (nm in names) { tile = find(root, nm, false); if (tile != null) break }
                        if (tile != null) {
                            val st = tileIsOn(tile)
                            val skip = (want == "on" && st == true) || (want == "off" && st == false)
                            result = if (skip) TILE_ALREADY else if (clickNode(tile)) TILE_OK else TILE_FAIL
                        }
                    } finally {
                        recycle(root)
                    }
                }
                val elapsed = SystemClock.uptimeMillis() - start
                if (result >= 0) {
                    main.postDelayed({ performGlobalAction(GLOBAL_ACTION_BACK); cb(result) }, 500)
                    return
                }
                val dm = resources.displayMetrics
                if (!pulled && elapsed > 1500) {      // the panel may be half open: pull it fully down
                    pulled = true
                    stroke(dm.widthPixels / 2f, 8f, dm.widthPixels / 2f, dm.heightPixels * 0.7f, 250)
                } else if (!paged && elapsed > 3000) { // tile may be on the second page
                    paged = true
                    stroke(dm.widthPixels * 0.85f, dm.heightPixels * 0.3f, dm.widthPixels * 0.15f, dm.heightPixels * 0.3f, 250)
                }
                if (elapsed > 6000) {
                    performGlobalAction(GLOBAL_ACTION_BACK)
                    cb(TILE_FAIL)
                } else {
                    main.postDelayed(this, 400)
                }
            }
        }
        main.postDelayed(step, 900)
    }

    @Suppress("DEPRECATION")
    private fun recycle(n: AccessibilityNodeInfo?) {
        try { n?.recycle() } catch (_: Exception) {}
    }
}
