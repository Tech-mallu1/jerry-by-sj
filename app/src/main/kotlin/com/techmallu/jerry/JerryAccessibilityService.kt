package com.techmallu.jerry

import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.GestureDescription
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.Path
import android.graphics.Rect
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.view.Display
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo
import android.view.accessibility.AccessibilityWindowInfo
import androidx.core.content.ContextCompat
import org.json.JSONArray
import org.json.JSONObject

/**
 * Jerry's eyes and hands. It does nothing on its own: it only reads the screen or taps when
 * the voice service asks it to, after you confirmed.
 */
class JerryAccessibilityService : AccessibilityService() {

    companion object {
        @Volatile var instance: JerryAccessibilityService? = null
        val SEND_LABELS = listOf("send", "അയയ്ക്കുക", "അയക്കുക", "भेजें", "send message", "submit", "post", "reply")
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
    override fun onAccessibilityEvent(event: AccessibilityEvent?) {
        if (!recording || event == null) return
        try { record(event) } catch (_: Exception) {}
    }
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

    private fun allRoots(): List<AccessibilityNodeInfo> {
        val out = ArrayList<AccessibilityNodeInfo>()
        try {
            val ws = windows
            if (ws != null) for (w in ws.sortedByDescending { it.layer }) {
                val r = w.root ?: continue
                if (r.packageName?.toString() == packageName) recycle(r) else out.add(r)
            }
        } catch (_: Exception) {}
        if (out.isEmpty()) {
            try { rootInActiveWindow?.let { out.add(it) } } catch (_: Exception) {}
        }
        return out
    }

    // ------------------------------------------------------------ reading
    class Snapshot(val pkg: String, val json: String, val ctx: String = "")

    /** Everything on screen as [{i,t,d,r,c,e}] for the Python brain. */
    fun snapshot(): Snapshot? {
        val root = targetRoot() ?: return null
        return try {
            var arr = JSONArray()
            walk(root, false, arr, 0, true, null)
            if (arr.length() == 0) {        // some apps report nothing as "visible": try again without that filter
                arr = JSONArray()
                walk(root, false, arr, 0, false, null)
            }
            Snapshot(root.packageName?.toString() ?: "", arr.toString(), classify(arr))
        } finally {
            recycle(root)
        }
    }

    /** Which YouTube-style screen is this: "watch" (player controls), "shorts" or "feed" (cards) or "". */
    private fun classify(arr: JSONArray): String {
        var watch = false; var shorts = 0; var cards = 0
        val watchWords = listOf("pause video", "play video", "minimize", "enter fullscreen", "captions")
        val shortWords = listOf("like this video", "dislike this video", "remix", "sound")
        for (i in 0 until arr.length()) {
            val o = arr.optJSONObject(i) ?: continue
            val d = o.optString("d").lowercase()
            val t = o.optString("t").lowercase()
            if (o.optString("cl") == "SeekBar") watch = true
            if (o.optBoolean("v")) cards++
            if (d.isNotEmpty() && (d.length < 40) && watchWords.any { d == it || d.startsWith(it) } && !o.optBoolean("v")) watch = true
            if (shortWords.any { d == it || d.startsWith(it) } || t == "shorts") shorts++
        }
        return when {
            shorts >= 2 && cards == 0 -> "shorts"
            cards > 0 -> "feed"
            watch -> "watch"
            else -> ""
        }
    }

    private fun idTail(n: AccessibilityNodeInfo): String {
        val id = try { n.viewIdResourceName } catch (_: Exception) { null } ?: return ""
        return id.substringAfter('/', id)
    }

    private fun walk(
        n: AccessibilityNodeInfo, clickableAbove: Boolean, out: JSONArray, depth: Int, visibleOnly: Boolean,
        parentRect: Rect?
    ) {
        if (out.length() >= MAX_NODES || depth > 45) return
        if (visibleOnly && !n.isVisibleToUser) return
        val t = n.text?.toString()?.trim().orEmpty()
        val d = n.contentDescription?.toString()?.trim().orEmpty()
        val r = idTail(n)
        val clickable = clickableAbove || n.isClickable
        val own = Rect()
        n.getBoundsInScreen(own)
        // the rectangle of the tappable thing this text belongs to (a whole video card, say)
        val rect = if (n.isClickable) own else (parentRect ?: own)
        // icon-only buttons often have no text at all, only an id like "like_button"
        val keep = t.isNotEmpty() || d.isNotEmpty() || (r.isNotEmpty() && n.isClickable)
        if (keep) {
            val o = JSONObject().put("i", out.length()).put("t", t.take(120)).put("d", d.take(160))
                .put("r", r).put("c", clickable).put("e", n.isEditable)
            val cls = (n.className?.toString() ?: "").substringAfterLast('.')
            if (cls.isNotEmpty()) o.put("cl", cls)
            val dm = resources.displayMetrics
            // a whole video card: big clickable ViewGroup/FrameLayout whose description reads like a video
            if (n.isClickable && (cls == "ViewGroup" || cls == "FrameLayout" || cls == "ConstraintLayout") && d.length >= 12) {
                val low = d.lowercase()
                val rich = low.contains("go to channel") || low.contains("play video") ||
                    Regex("\\d+\\s*(minute|second|hour)").containsMatchIn(low) || Regex("\\d\\s*views?").containsMatchIn(low)
                val w = own.width(); val hFull = own.height()
                val hVis = minOf(own.bottom, dm.heightPixels) - maxOf(own.top, 0)
                if (rich && hFull > 0 && w >= dm.widthPixels * 0.55 && w.toFloat() / hFull >= 1.15f &&
                    hVis >= hFull * 0.6 && !low.contains("shorts")) {
                    o.put("v", true).put("lb", d.take(160))
                }
            }
            val l = rect.left.coerceAtLeast(0); val tp = rect.top.coerceAtLeast(0)
            val rr = rect.right.coerceAtMost(dm.widthPixels); val bb = rect.bottom.coerceAtMost(dm.heightPixels)
            if (rr > l && bb > tp) o.put("b", JSONArray().put(l).put(tp).put(rr).put(bb))
            out.put(o)
        }
        for (i in 0 until n.childCount) {
            val ch = n.getChild(i) ?: continue
            try { walk(ch, clickable, out, depth + 1, visibleOnly, rect) } finally { recycle(ch) }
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

    /** Wait for video cards (or a "play video" label) in an allowed app, then open the first one. */
    fun playFirstVideo(pkgs: Collection<String>?, timeoutMs: Long, initialDelayMs: Long, done: (Boolean) -> Unit) {
        val start = SystemClock.uptimeMillis()
        val step = object : Runnable {
            override fun run() {
                var ok = false
                val snap = try { snapshot() } catch (_: Exception) { null }
                if (snap != null && (pkgs == null || snap.pkg in pkgs)) {
                    try {
                        val arr = JSONArray(snap.json)
                        var best: IntArray? = null
                        for (i in 0 until arr.length()) {
                            val o = arr.getJSONObject(i)
                            if (!o.optBoolean("v")) continue
                            val b = o.optJSONArray("b") ?: continue
                            val r = intArrayOf(b.getInt(0), b.getInt(1), b.getInt(2), b.getInt(3))
                            if (best == null || r[1] < best[1]) best = r
                        }
                        if (best != null) ok = tapRect(best)
                    } catch (_: Exception) {}
                    if (!ok) {
                        val root = targetRoot()
                        if (root != null) {
                            try {
                                val n = find(root, "play video", false)
                                if (n != null && clickNode(n)) ok = true
                            } finally { recycle(root) }
                        }
                    }
                }
                when {
                    ok -> done(true)
                    SystemClock.uptimeMillis() - start > timeoutMs -> done(false)
                    else -> main.postDelayed(this, 500)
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
    fun typeText(text: String, replace: Boolean = false): Boolean {
        val root = targetRoot() ?: return false
        return try {
            val n = focusedEditable(root) ?: return false
            n.performAction(AccessibilityNodeInfo.ACTION_FOCUS)
            val cur = currentText(n)
            val joined = if (replace || cur.isEmpty()) text else if (cur.endsWith(" ")) cur + text else "$cur $text"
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

    /** Press the Send button of whatever app is open (falls back to the keyboard's Enter). */
    fun sendTyped(cb: (Boolean) -> Unit) {
        waitAndClick(SEND_LABELS, null, true, 1_800, 0) { ok ->
            if (ok) cb(true) else cb(imeEnter())
        }
    }

    /** Wait until some text box is on screen. */
    fun awaitEditable(timeoutMs: Long, cb: (Boolean) -> Unit) {
        val start = SystemClock.uptimeMillis()
        val step = object : Runnable {
            override fun run() {
                var found = false
                val root = targetRoot()
                if (root != null) {
                    try { found = findEditable(root) != null } finally { recycle(root) }
                }
                when {
                    found -> cb(true)
                    SystemClock.uptimeMillis() - start > timeoutMs -> cb(false)
                    else -> main.postDelayed(this, 400)
                }
            }
        }
        main.postDelayed(step, 600)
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

    /** Tap the middle of a screen rectangle [l, t, r, b]. */
    fun tapRect(b: IntArray): Boolean = b.size == 4 && tap((b[0] + b[2]) / 2f, (b[1] + b[3]) / 2f)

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

    private fun swipeBy(dir: String, frac: Float, ms: Long): Boolean {
        val dm = resources.displayMetrics
        val w = dm.widthPixels.toFloat()
        val h = dm.heightPixels.toFloat()
        val half = frac / 2f
        return when (dir) {
            "down" -> stroke(w / 2, h * (0.5f + half), w / 2, h * (0.5f - half), ms)
            "up" -> stroke(w / 2, h * (0.5f - half), w / 2, h * (0.5f + half), ms)
            "left" -> stroke(w * (0.5f + half), h / 2, w * (0.5f - half), h / 2, ms)
            "right" -> stroke(w * (0.5f - half), h / 2, w * (0.5f + half), h / 2, ms)
            else -> false
        }
    }

    // ------------------------------------------------------------ continuous scrolling
    @Volatile var autoScrolling = false
        private set
    private var autoTask: Runnable? = null

    /** Keep scrolling until [stopAutoScroll]. speed = slow | normal | fast. */
    fun startAutoScroll(dir: String, speed: String): Boolean {
        stopAutoScroll()
        val (interval, dur, frac) = when (speed) {
            "slow" -> Triple(2800L, 1000L, 0.20f)
            "fast" -> Triple(900L, 350L, 0.46f)
            else -> Triple(1600L, 650L, 0.33f)
        }
        val began = SystemClock.uptimeMillis()
        autoScrolling = true
        val task = object : Runnable {
            override fun run() {
                if (!autoScrolling) return
                if (SystemClock.uptimeMillis() - began > 10 * 60_000L) { stopAutoScroll(); return }
                swipeBy(dir, frac, dur)
                main.postDelayed(this, interval)
            }
        }
        autoTask = task
        main.post(task)
        return true
    }

    fun stopAutoScroll() {
        autoScrolling = false
        autoTask?.let { main.removeCallbacks(it) }
        autoTask = null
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
        var pulledAgain = false
        val step = object : Runnable {
            override fun run() {
                var result = -1
                // the Control Center is often not the "active" window, so look in every window
                val roots = allRoots()
                for (root in roots) {
                    if (result >= 0) break
                    var tile: AccessibilityNodeInfo? = null
                    for (nm in names) { tile = find(root, nm, false); if (tile != null) break }
                    if (tile != null) {
                        val st = tileIsOn(tile)
                        val skip = (want == "on" && st == true) || (want == "off" && st == false)
                        result = if (skip) TILE_ALREADY else if (clickNode(tile)) TILE_OK else TILE_FAIL
                    }
                }
                for (root in roots) recycle(root)
                val elapsed = SystemClock.uptimeMillis() - start
                if (result >= 0) {
                    main.postDelayed({ performGlobalAction(GLOBAL_ACTION_BACK); cb(result) }, 500)
                    return
                }
                val dm = resources.displayMetrics
                val w = dm.widthPixels.toFloat()
                val h = dm.heightPixels.toFloat()
                if (!pulled && elapsed > 1300) {
                    // HyperOS / MIUI: Control Center comes from the top-RIGHT edge (top-left is notifications)
                    pulled = true
                    stroke(w * 0.88f, 6f, w * 0.88f, h * 0.7f, 280)
                } else if (!paged && elapsed > 3200) {
                    paged = true
                    stroke(w * 0.85f, h * 0.3f, w * 0.15f, h * 0.3f, 250)     // tile may be on page 2
                } else if (!pulledAgain && elapsed > 4800) {
                    pulledAgain = true
                    performGlobalAction(GLOBAL_ACTION_NOTIFICATIONS)
                    main.postDelayed({ stroke(w * 0.88f, 6f, w * 0.88f, h * 0.7f, 280) }, 700)
                }
                if (elapsed > 8000) {
                    performGlobalAction(GLOBAL_ACTION_BACK)
                    cb(TILE_FAIL)
                } else {
                    main.postDelayed(this, 400)
                }
            }
        }
        main.postDelayed(step, 900)
    }

    // ------------------------------------------------------------ switch on a Settings page
    private fun findCheckable(n: AccessibilityNodeInfo, depth: Int = 0): AccessibilityNodeInfo? {
        if (depth > 45) return null
        if (n.isVisibleToUser && n.isCheckable && n.isEnabled) return n
        for (i in 0 until n.childCount) {
            val ch = n.getChild(i) ?: continue
            val r = findCheckable(ch, depth + 1)
            if (r != null) return r
            recycle(ch)
        }
        return null
    }

    /**
     * A Settings page (Wi-Fi, Bluetooth, Location...) is already open: flip its main switch to [want].
     * More reliable than the Control Center, whose layout differs on every Xiaomi version.
     */
    fun toggleSettingsSwitch(want: String, cb: (Int) -> Unit) {
        val start = SystemClock.uptimeMillis()
        val step = object : Runnable {
            override fun run() {
                var result = -1
                val root = targetRoot()
                if (root != null) {
                    try {
                        val sw = findCheckable(root)
                        if (sw != null) {
                            val on = sw.isChecked
                            result = if ((want == "on" && on) || (want == "off" && !on)) TILE_ALREADY
                            else if (clickNode(sw)) TILE_OK else TILE_FAIL
                        }
                    } finally {
                        recycle(root)
                    }
                }
                if (result >= 0) {
                    main.postDelayed({ performGlobalAction(GLOBAL_ACTION_BACK); cb(result) }, 800)
                } else if (SystemClock.uptimeMillis() - start > 8000) {
                    performGlobalAction(GLOBAL_ACTION_BACK)
                    cb(TILE_FAIL)
                } else {
                    main.postDelayed(this, 400)
                }
            }
        }
        main.postDelayed(step, 1400)
    }

    // ------------------------------------------------------------ learning mode (recording)
    @Volatile var recording = false
        private set
    private val steps = ArrayList<JSONObject>()
    private var lastStepAt = 0L
    private var lastPkg = ""
    private var launcherPkgs: Set<String>? = null

    fun startRecording() {
        steps.clear(); lastPkg = ""; lastStepAt = SystemClock.uptimeMillis(); recording = true
    }

    /** Stop and return the steps you showed. */
    fun stopRecording(): JSONArray {
        recording = false
        val arr = JSONArray()
        for (s in steps) arr.put(s)
        steps.clear()
        return arr
    }

    private fun launchers(): Set<String> {
        launcherPkgs?.let { return it }
        val set = HashSet<String>()
        try {
            val i = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME)
            for (r in packageManager.queryIntentActivities(i, 0)) set.add(r.activityInfo.packageName)
        } catch (_: Exception) {}
        launcherPkgs = set
        return set
    }

    private fun skipPkg(pkg: String) =
        pkg == packageName || pkg.contains("inputmethod") || pkg.contains("keyboard") ||
            pkg == "com.android.systemui" || pkg in launchers()

    private fun addStep(o: JSONObject) {
        val now = SystemClock.uptimeMillis()
        o.put("d", now - lastStepAt)
        lastStepAt = now
        steps.add(o)
    }

    private fun firstText(n: AccessibilityNodeInfo, depth: Int = 0): String {
        if (depth > 3) return ""
        val t = n.text?.toString()?.trim().orEmpty()
        if (t.isNotEmpty()) return t
        val d = n.contentDescription?.toString()?.trim().orEmpty()
        if (d.isNotEmpty()) return d
        for (i in 0 until n.childCount) {
            val ch = n.getChild(i) ?: continue
            val r = try { firstText(ch, depth + 1) } finally { recycle(ch) }
            if (r.isNotEmpty()) return r
        }
        return ""
    }

    private fun record(e: AccessibilityEvent) {
        val pkg = e.packageName?.toString() ?: return
        if (skipPkg(pkg)) return
        when (e.eventType) {
            AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED -> {
                if (pkg == lastPkg) return
                lastPkg = pkg
                addStep(JSONObject().put("t", "open").put("pkg", pkg))
            }
            AccessibilityEvent.TYPE_VIEW_CLICKED -> {
                val src = e.source
                var label = e.text?.joinToString(" ")?.trim().orEmpty()
                var rid = ""
                var b: JSONArray? = null
                if (src != null) {
                    try {
                        val own = firstText(src)
                        if (own.isNotEmpty()) label = own
                        rid = idTail(src)
                        val r = Rect(); src.getBoundsInScreen(r)
                        if (r.width() > 0) b = JSONArray().put(r.left).put(r.top).put(r.right).put(r.bottom)
                    } finally { recycle(src) }
                }
                if (label.isEmpty() && rid.isEmpty() && b == null) return
                val o = JSONObject().put("t", "click").put("pkg", pkg).put("label", label.take(100)).put("rid", rid)
                if (b != null) o.put("b", b)
                addStep(o)
            }
            AccessibilityEvent.TYPE_VIEW_TEXT_CHANGED -> {
                val src = e.source
                try {
                    if (src != null && src.isPassword) return
                    val text = e.text?.joinToString("") ?: return
                    val last = steps.lastOrNull()
                    if (last != null && last.optString("t") == "text" && SystemClock.uptimeMillis() - lastStepAt < 8_000) {
                        last.put("text", text)               // still typing in the same box
                        lastStepAt = SystemClock.uptimeMillis()
                    } else addStep(JSONObject().put("t", "text").put("text", text))
                } finally { recycle(src) }
            }
            AccessibilityEvent.TYPE_VIEW_SCROLLED -> {
                var dir = "down"
                if (Build.VERSION.SDK_INT >= 28) {
                    if (e.scrollDeltaY < 0) dir = "up" else if (e.scrollDeltaY == 0 && e.scrollDeltaX != 0) dir = if (e.scrollDeltaX < 0) "right" else "left"
                } else if (e.toIndex < e.fromIndex) dir = "up"
                val last = steps.lastOrNull()
                if (last != null && last.optString("t") == "scroll" && last.optString("dir") == dir &&
                    SystemClock.uptimeMillis() - lastStepAt < 1_200
                ) { lastStepAt = SystemClock.uptimeMillis(); return }
                addStep(JSONObject().put("t", "scroll").put("dir", dir))
            }
        }
    }

    /** Replay one recorded click: by label, then by view id, then by where you tapped. */
    fun replayClick(label: String, rid: String, b: IntArray?): Boolean {
        if (label.isNotBlank() && clickByLabel(label)) return true
        if (rid.isNotBlank() && clickByLabel("id:$rid")) return true
        return b != null && tapRect(b)
    }

    // ------------------------------------------------------------ colours
    /** Takes a screenshot (Android 11+) and returns {"grid":[[r,g,b]..],"center":[r,g,b]} or null. */
    fun sampleColors(cb: (String?) -> Unit) {
        if (Build.VERSION.SDK_INT < 30) { cb(null); return }
        try {
            takeScreenshot(Display.DEFAULT_DISPLAY, ContextCompat.getMainExecutor(this),
                object : AccessibilityService.TakeScreenshotCallback {
                    override fun onSuccess(r: AccessibilityService.ScreenshotResult) {
                        var out: String? = null
                        try {
                            val hw = Bitmap.wrapHardwareBuffer(r.hardwareBuffer, r.colorSpace)
                            val bmp = hw?.copy(Bitmap.Config.ARGB_8888, false)
                            try { r.hardwareBuffer.close() } catch (_: Exception) {}
                            if (bmp != null) {
                                val grid = JSONArray()
                                val cols = 20; val rows = 36
                                for (yy in 0 until rows) for (xx in 0 until cols) {
                                    val px = bmp.getPixel(((xx + 0.5f) * bmp.width / cols).toInt(), ((yy + 0.5f) * bmp.height / rows).toInt())
                                    grid.put(JSONArray().put((px shr 16) and 255).put((px shr 8) and 255).put(px and 255))
                                }
                                val c = bmp.getPixel(bmp.width / 2, bmp.height / 2)
                                out = JSONObject().put("grid", grid)
                                    .put("center", JSONArray().put((c shr 16) and 255).put((c shr 8) and 255).put(c and 255))
                                    .toString()
                                bmp.recycle()
                            }
                        } catch (_: Exception) {}
                        cb(out)
                    }
                    override fun onFailure(errorCode: Int) { cb(null) }
                })
        } catch (_: Exception) { cb(null) }
    }

    @Suppress("DEPRECATION")
    private fun recycle(n: AccessibilityNodeInfo?) {
        try { n?.recycle() } catch (_: Exception) {}
    }
}
