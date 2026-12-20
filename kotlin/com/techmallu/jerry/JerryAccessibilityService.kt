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

    override fun onServiceConnected() { instance = this; PaymentPause.connected(this) }
    override fun onUnbind(intent: Intent?): Boolean { instance = null; return super.onUnbind(intent) }
    override fun onDestroy() { instance = null; super.onDestroy() }
    override fun onAccessibilityEvent(event: AccessibilityEvent?) {
        if (event == null) return
        if (FlowRecorder.active) FlowRecorder.onEvent(this, event)
        if (event.eventType == AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED) PaymentPause.onWindow(this, event.packageName?.toString() ?: "")
        if (autoScrolling && SystemClock.uptimeMillis() > selfUntil &&
            (event.eventType == AccessibilityEvent.TYPE_TOUCH_INTERACTION_START || event.eventType == AccessibilityEvent.TYPE_VIEW_CLICKED ||
             event.eventType == AccessibilityEvent.TYPE_VIEW_LONG_CLICKED)) {
            stopAutoScroll()      // the finger touched the screen: stop scrolling
        }
        if (event.eventType == AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED || event.eventType == AccessibilityEvent.TYPE_VIEW_SCROLLED ||
            event.eventType == AccessibilityEvent.TYPE_VIEW_CLICKED) {
            VideoNumbers.onEvent(this, event.packageName?.toString() ?: "")
            AdSkipper.onEvent(this, event.packageName?.toString() ?: "")
        }
        if (!Teach.wants) return
        when (event.eventType) {
            AccessibilityEvent.TYPE_VIEW_CLICKED, AccessibilityEvent.TYPE_VIEW_LONG_CLICKED -> Teach.onClick(this, event)
            AccessibilityEvent.TYPE_VIEW_SCROLLED -> Teach.onScroll(this, event)
        }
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

    /** Clicks a key in the on-screen keyboard's own window (its description or text contains one of [labels], ignoring case). */
    fun clickIme(labels: List<String>): Boolean {
        val ws = try { windows } catch (_: Exception) { null } ?: return false
        for (w in ws) {
            if (w.type != AccessibilityWindowInfo.TYPE_INPUT_METHOD) continue
            val r = try { w.root } catch (_: Exception) { null } ?: continue
            try {
                val stack = ArrayDeque<AccessibilityNodeInfo>(); stack.add(r)
                var guard = 0
                while (stack.isNotEmpty() && guard++ < 600) {
                    val n = stack.removeLast()
                    val txt = ((n.contentDescription?.toString() ?: "") + " " + (n.text?.toString() ?: "")).lowercase()
                    if (labels.any { txt.contains(it.lowercase()) }) {
                        var c: AccessibilityNodeInfo? = n
                        var hops = 0
                        while (c != null && hops++ < 4) {
                            if (c.isClickable && c.performAction(AccessibilityNodeInfo.ACTION_CLICK)) return true
                            c = c.parent
                        }
                        val b = Rect(); n.getBoundsInScreen(b)
                        if (!b.isEmpty && tap(b.centerX().toFloat(), b.centerY().toFloat())) return true
                    }
                    for (i in 0 until n.childCount) n.getChild(i)?.let { stack.add(it) }
                }
            } catch (_: Exception) {}
        }
        return false
    }

    /** Where the on-screen keyboard is, if it is showing (taps there are never recorded). */
    fun imeRect(): Rect? {
        for (w in windows) {
            if (w.type == android.view.accessibility.AccessibilityWindowInfo.TYPE_INPUT_METHOD) {
                val r = Rect(); w.getBoundsInScreen(r); return r
            }
        }
        return null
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
        val cls0 = (n.className?.toString() ?: "").substringAfterLast('.')
        // pictures and videos are views of their own: keep the big ones even though they have no text
        val mediaKind = when {
            cls0 == "ImageView" -> "image"
            cls0.contains("VideoView") || cls0 == "SurfaceView" || cls0 == "TextureView" || cls0.contains("PlayerView") -> "video"
            else -> ""
        }
        val isMedia = mediaKind.isNotEmpty() && own.width() >= 80 && own.height() >= 80
        val keep = t.isNotEmpty() || d.isNotEmpty() || (r.isNotEmpty() && n.isClickable) || isMedia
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
            if (isMedia) {
                // the picture's own rectangle, not the card it sits in
                val ml = own.left.coerceAtLeast(0); val mt = own.top.coerceAtLeast(0)
                val mr = own.right.coerceAtMost(dm.widthPixels); val mb = own.bottom.coerceAtMost(dm.heightPixels)
                if (mr > ml && mb > mt) o.put("b", JSONArray().put(ml).put(mt).put(mr).put(mb)).put("m", mediaKind)
            }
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
        Teach.markSelf()
        val c = clickableAncestor(node)
        if (c != null && c.performAction(AccessibilityNodeInfo.ACTION_CLICK)) return true
        val r = Rect()
        node.getBoundsInScreen(r)
        return r.width() > 0 && r.height() > 0 && tap(r.exactCenterX(), r.exactCenterY())
    }

    /**
     * Presses a "Skip" / "Skip ad(s)" button of a video ad. Plain "Skip" counts only when the screen also says
     * Sponsored / Ad, so "Skip intro" and sign-up "Skip" buttons are left alone. Returns true when it pressed one.
     */
    fun skipAd(): Boolean {
        val root = targetRoot() ?: return false
        try {
            val skipRx = Regex("^skip( ads?)?[\\s▶►▸⏭>|]*$")
            val adRx = Regex("sponsored|advert|\\bad\\b|\\bads\\b|visit advertiser|ad ·")
            var skip: AccessibilityNodeInfo? = null; var adSeen = false; var plain = false
            val stack = ArrayDeque<AccessibilityNodeInfo>(); stack.add(root)
            var guard = 0
            while (stack.isNotEmpty() && guard++ < 900) {
                val n = stack.removeLast()
                val label = ((n.text?.toString() ?: "") + " " + (n.contentDescription?.toString() ?: "")).trim().lowercase()
                if (label.isNotEmpty()) {
                    if (adRx.containsMatchIn(label)) adSeen = true
                    if (skip == null && skipRx.matches(label)) { skip = n; plain = !label.startsWith("skip ad") }
                }
                for (i in 0 until n.childCount) n.getChild(i)?.let { stack.add(it) }
            }
            val k = skip ?: return false
            if (plain && !adSeen) return false
            return clickNode(k)
        } finally {
            recycle(root)
        }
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
                    // apps whose cards don't say "play video" (Meow Ultimate, newer YouTube): after a few seconds
                    // open the first big tappable item under the search box
                    if (!ok && SystemClock.uptimeMillis() - start > 4_500) ok = tapFirstBigItem(snap.json)
                }
                // last resort: the first result sits in the upper middle of the list
                if (!ok && snap != null && (pkgs == null || snap.pkg in pkgs) && SystemClock.uptimeMillis() - start > timeoutMs * 0.7) {
                    ok = tapNorm(0.5f, 0.33f)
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

    /** The first large tappable item below the search box (a result card), from a snapshot's JSON. */
    private fun tapFirstBigItem(json: String): Boolean {
        return try {
            val arr = JSONArray(json)
            val dm = resources.displayMetrics
            val skip = listOf("search", "clear", "voice", "back", "close", "cancel", "filter", "all", "navigate up", "more options",
                "shorts", "home", "subscriptions", "library", "you", "explore", "create", "cast")
            var editBottom = 0
            for (i in 0 until arr.length()) {
                val o = arr.getJSONObject(i)
                if (o.optBoolean("e")) { val b = o.optJSONArray("b"); if (b != null) editBottom = maxOf(editBottom, b.getInt(3)) }
            }
            var best: IntArray? = null
            for (i in 0 until arr.length()) {
                val o = arr.getJSONObject(i)
                if (o.optBoolean("e")) continue
                val b = o.optJSONArray("b") ?: continue
                val r = intArrayOf(b.getInt(0), b.getInt(1), b.getInt(2), b.getInt(3))
                val label = o.optString("d").ifEmpty { o.optString("t") }.lowercase()
                if (label.length < 6 || skip.any { label == it || label.startsWith("$it ") }) continue
                if (r[1] < editBottom || r[1] < dm.heightPixels * 0.15) continue
                if (r[2] - r[0] < dm.widthPixels * 0.4 || r[3] - r[1] < dm.heightPixels * 0.06) continue
                if (r[3] > dm.heightPixels * 0.92) continue
                if (best == null || r[1] < best[1]) best = r
            }
            best != null && tapRect(best)
        } catch (_: Exception) { false }
    }

    /** Does any visible text or description on screen contain one of [words]? (used to check a press worked) */
    fun screenHas(words: List<String>): Boolean {
        val snap = try { snapshot() } catch (_: Exception) { null } ?: return false
        val arr = try { JSONArray(snap.json) } catch (_: Exception) { return false }
        for (i in 0 until arr.length()) {
            val o = arr.optJSONObject(i) ?: continue
            val txt = (o.optString("t") + " " + o.optString("d")).lowercase()
            if (words.any { txt.contains(it.lowercase()) }) return true
        }
        return false
    }

    /** Open the first search result: the first tappable item below the search box. */
    fun tapFirstResult(timeoutMs: Long, initialDelayMs: Long, done: (Boolean) -> Unit) {
        val start = SystemClock.uptimeMillis()
        val skip = listOf("search", "clear", "voice", "back", "close", "cancel", "filter", "all", "navigate up", "more options")
        val step = object : Runnable {
            override fun run() {
                var ok = false
                try {
                    val snap = snapshot()
                    if (snap != null) {
                        val arr = JSONArray(snap.json)
                        var editBottom = 0
                        for (i in 0 until arr.length()) {
                            val o = arr.getJSONObject(i)
                            if (o.optBoolean("e")) { val b = o.optJSONArray("b"); if (b != null) editBottom = maxOf(editBottom, b.getInt(3)) }
                        }
                        val dm = resources.displayMetrics
                        var best: IntArray? = null
                        for (i in 0 until arr.length()) {
                            val o = arr.getJSONObject(i)
                            if (!o.optBoolean("c") || o.optBoolean("e")) continue
                            val label = o.optString("d").ifEmpty { o.optString("t") }.lowercase()
                            if (label.length < 3 || skip.any { label == it || label.startsWith("$it ") }) continue
                            val b = o.optJSONArray("b") ?: continue
                            val r = intArrayOf(b.getInt(0), b.getInt(1), b.getInt(2), b.getInt(3))
                            if (r[1] < editBottom || r[1] < dm.heightPixels * 0.18) continue
                            if (r[2] - r[0] < dm.widthPixels * 0.25) continue
                            if (best == null || r[1] < best[1]) best = r
                        }
                        if (best != null) ok = tapRect(best)
                    }
                } catch (_: Exception) {}
                when {
                    ok -> done(true)
                    SystemClock.uptimeMillis() - start > timeoutMs -> done(false)
                    else -> main.postDelayed(this, 600)
                }
            }
        }
        main.postDelayed(step, initialDelayMs)
    }

    /** Package of the app in front (ignores Jerry's own windows), or "". */
    fun foregroundPkg(): String {
        val root = try { targetRoot() } catch (_: Exception) { null } ?: return ""
        return try { root.packageName?.toString() ?: "" } finally { recycle(root) }
    }

    /** Tap at a place given as a fraction of the screen (0.5, 0.85 = middle, near the bottom). */
    fun tapNorm(x: Float, y: Float): Boolean {
        val dm = resources.displayMetrics
        val cx = (x * dm.widthPixels).toInt()
        val cy = (y * dm.heightPixels).toInt()
        return tapRect(intArrayOf(cx - 20, cy - 20, cx + 20, cy + 20))
    }

    /** Does any text on screen match [rx] completely (for example a recording timer like 00:07)? */
    fun screenHasRegex(rx: Regex): Boolean {
        val snap = try { snapshot() } catch (_: Exception) { null } ?: return false
        val arr = try { JSONArray(snap.json) } catch (_: Exception) { return false }
        for (i in 0 until arr.length()) {
            val o = arr.optJSONObject(i) ?: continue
            if (rx.matches(o.optString("t").trim())) return true
        }
        return false
    }

    /** Is there a node with exactly this text (or description) on screen? */
    fun screenHasText(text: String): Boolean {
        val snap = try { snapshot() } catch (_: Exception) { null } ?: return false
        val arr = try { JSONArray(snap.json) } catch (_: Exception) { return false }
        for (i in 0 until arr.length()) {
            val o = arr.optJSONObject(i) ?: continue
            if (o.optString("t").trim().equals(text, true) || o.optString("d").trim().equals(text, true)) return true
        }
        return false
    }

    /**
     * Gmail's Send button, with fallbacks: the label, any label that contains "send", an id with "send",
     * and finally the app bar itself (Send is the second icon from the right, before the three dots).
     */
    fun clickGmailSend(pkgs: Collection<String>?, done: (Boolean) -> Unit) {
        waitAndClick(listOf("Send", "id:send"), pkgs, true, 7_000, 1_500) { ok1 ->
            if (ok1) { done(true); return@waitAndClick }
            waitAndClick(listOf("Send", "id:send", "Send anyway", "Send without subject", "Send email"), pkgs, false, 3_000, 0) { ok2 ->
                if (ok2) { done(true); return@waitAndClick }
                done(tapAppBarSend())
            }
        }
    }

    private fun tapAppBarSend(): Boolean {
        val snap = try { snapshot() } catch (_: Exception) { null } ?: return false
        val arr = try { JSONArray(snap.json) } catch (_: Exception) { return false }
        val dm = resources.displayMetrics
        val icons = ArrayList<IntArray>()
        for (i in 0 until arr.length()) {
            val o = arr.optJSONObject(i) ?: continue
            if (!o.optBoolean("c") || o.optBoolean("e")) continue
            val b = o.optJSONArray("b") ?: continue
            val r = intArrayOf(b.getInt(0), b.getInt(1), b.getInt(2), b.getInt(3))
            if (r[3] <= dm.heightPixels * 0.17 && (r[3] - r[1]) < dm.heightPixels * 0.1 && (r[2] - r[0]) < dm.widthPixels * 0.3) icons.add(r)
        }
        icons.sortBy { it[2] }
        return if (icons.size >= 2) tapRect(icons[icons.size - 2]) else false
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
        // like a hardware keyboard: a real Enter key press when root is available
        try { if (Priv.hasRoot()) { Thread { Priv.su("input keyevent 66") }.start(); return true } } catch (_: Throwable) {}
        // last resort: tap the key in the bottom-right corner of the on-screen keyboard (Gboard, Samsung and Xiaomi keyboards put Enter / Search / Go there)
        try {
            val kb = windows.firstOrNull { it.type == AccessibilityWindowInfo.TYPE_INPUT_METHOD }
            if (kb != null) {
                val r = Rect(); kb.getBoundsInScreen(r)
                if (r.width() > 200 && r.height() > 200) return stroke(r.right - r.width() * 0.07f, r.bottom - r.height() * 0.12f, r.right - r.width() * 0.07f, r.bottom - r.height() * 0.12f, 40)
            }
        } catch (_: Exception) {}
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
    /** Until this uptime, touch events are our own gesture, not the person's finger. */
    @Volatile private var selfUntil = 0L
    /** True while Jerry's own gesture is running (so the flowchart recorder does not record Jerry's taps). */
    fun isSelfGesture() = SystemClock.uptimeMillis() <= selfUntil

    private fun stroke(x1: Float, y1: Float, x2: Float, y2: Float, ms: Long): Boolean {
        Teach.markSelf()
        selfUntil = SystemClock.uptimeMillis() + ms + 350
        val p = Path().apply { moveTo(x1, y1); if (x1 != x2 || y1 != y2) lineTo(x2, y2) }
        val g = GestureDescription.Builder()
            .addStroke(GestureDescription.StrokeDescription(p, 0, ms.coerceAtLeast(1)))
            .build()
        return dispatchGesture(g, null, null)
    }

    private fun tap(x: Float, y: Float) = stroke(x, y, x, y, 30)
    fun tapAt(x: Float, y: Float): Boolean = tap(x, y)

    /** Press and hold one spot (long press), e.g. the bottom bar handle that starts Circle to Search. */
    fun holdAt(x: Float, y: Float, ms: Long): Boolean = stroke(x, y, x, y, ms)

    /** Draw a loop (ellipse) around a point with one finger, like circling something for Circle to Search. */
    fun circleAround(cx: Float, cy: Float, rx: Float, ry: Float, ms: Long = 700): Boolean {
        Teach.markSelf()
        selfUntil = SystemClock.uptimeMillis() + ms + 350
        val p = Path()
        val n = 28
        for (i in 0..n + 2) {
            val a = -Math.PI / 2 + 2 * Math.PI * i / n
            val x = (cx + rx * Math.cos(a)).toFloat().coerceAtLeast(1f)
            val y = (cy + ry * Math.sin(a)).toFloat().coerceAtLeast(1f)
            if (i == 0) p.moveTo(x, y) else p.lineTo(x, y)
        }
        val g = GestureDescription.Builder().addStroke(GestureDescription.StrokeDescription(p, 0, ms.coerceAtLeast(1))).build()
        return dispatchGesture(g, null, null)
    }

    /** Double-tap at a point: Chrome zooms into that part of the page. */
    fun doubleTapAt(x: Int, y: Int): Boolean {
        val first = tap(x.toFloat(), y.toFloat())
        main.postDelayed({ tap(x.toFloat(), y.toFloat()) }, 130)
        return first
    }

    /** Pull a panel down from the top edge: corner "right" = quick settings / control center, "left" = notifications. */
    fun edgeSwipe(corner: String, expanded: Boolean): Boolean {
        val dm = resources.displayMetrics
        val w = dm.widthPixels.toFloat()
        val h = dm.heightPixels.toFloat()
        val x = if (corner == "left") w * 0.12f else w * 0.88f
        val first = stroke(x, 3f, x, h * 0.40f, 260)
        if (expanded) main.postDelayed({ stroke(x, h * 0.25f, x, h * 0.80f, 300) }, 650)
        return first
    }

    /** Press a spot you marked in mark mode (x, y were taken on a screen of sw x sh pixels). */
    fun tapMark(x: Int, y: Int, sw: Int, sh: Int): Boolean {
        val dm = resources.displayMetrics
        val fx = if (sw > 0) x.toFloat() / sw else x.toFloat() / dm.widthPixels
        val fy = if (sh > 0) y.toFloat() / sh else y.toFloat() / dm.heightPixels
        return tap(fx * dm.widthPixels, fy * dm.heightPixels)
    }

    /** Tap the middle of a screen rectangle [l, t, r, b]. */
    /** A slightly longer tap than tapRect, for custom-drawn buttons that need to see the finger down for a moment. */
    fun pressAt(x: Int, y: Int, ms: Long = 120): Boolean = stroke(x.toFloat(), y.toFloat(), x.toFloat(), y.toFloat(), ms)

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

    /** Scroll a sideways row (cards) to the left or right at height [y], slowly and without a fling. */
    fun scrollRow(y: Int, toLeft: Boolean): Boolean {
        val w = resources.displayMetrics.widthPixels.toFloat()
        return if (toLeft) stroke(w * 0.85f, y.toFloat(), w * 0.35f, y.toFloat(), 650) else stroke(w * 0.35f, y.toFloat(), w * 0.85f, y.toFloat(), 650)
    }

    /** A short, slow scroll (about a third of the screen, no fling) so list rows are not jumped over. */
    fun scrollSlow(dir: String): Boolean = swipeBy(dir, 0.34f, 650)

    /** Fling upward starting at a point (swipes a recents card away). */
    fun swipeUpAt(x: Float, y: Float): Boolean = stroke(x, y, x, (y - resources.displayMetrics.heightPixels * 0.5f).coerceAtLeast(10f), 220)

    /** A sideways swipe along a row at [yFrac] of the screen height (for picture carousels). */
    fun swipeRow(yFrac: Float, toLeft: Boolean): Boolean {
        val dm = resources.displayMetrics
        val w = dm.widthPixels.toFloat(); val h = dm.heightPixels.toFloat()
        return if (toLeft) stroke(w * 0.8f, h * yFrac, w * 0.2f, h * yFrac, 300) else stroke(w * 0.2f, h * yFrac, w * 0.8f, h * yFrac, 300)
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

    /** A copy of the screen as it is now (Android 11+), or null. Used for the see-through curtain while Jerry works in the background. */
    fun screenshot(cb: (Bitmap?) -> Unit) {
        Vision.bitmap()?.let { cb(it); return }                          // live view on: the newest frame, no one-per-second limit
        if (Build.VERSION.SDK_INT < 30) { cb(null); return }
        try {
            takeScreenshot(Display.DEFAULT_DISPLAY, ContextCompat.getMainExecutor(this),
                object : AccessibilityService.TakeScreenshotCallback {
                    override fun onSuccess(r: AccessibilityService.ScreenshotResult) {
                        var out: Bitmap? = null
                        try {
                            val hw = Bitmap.wrapHardwareBuffer(r.hardwareBuffer, r.colorSpace)
                            out = hw?.copy(Bitmap.Config.ARGB_8888, false)
                            try { r.hardwareBuffer.close() } catch (_: Exception) {}
                        } catch (_: Exception) {}
                        cb(out)
                    }
                    override fun onFailure(errorCode: Int) { cb(null) }
                })
        } catch (_: Exception) { cb(null) }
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

    /**
     * Finds the biggest patch of a named colour on screen (screenshot, Android 11+).
     * Returns the spot as fractions of the screen (x, y), or null when there is none.
     */
    fun findColorSpot(name: String, region: FloatArray? = null, cb: (FloatArray?) -> Unit) {
        if (Build.VERSION.SDK_INT < 30) { cb(null); return }
        try {
            takeScreenshot(Display.DEFAULT_DISPLAY, ContextCompat.getMainExecutor(this),
                object : AccessibilityService.TakeScreenshotCallback {
                    override fun onSuccess(r: AccessibilityService.ScreenshotResult) {
                        var out: FloatArray? = null
                        try {
                            val hw = Bitmap.wrapHardwareBuffer(r.hardwareBuffer, r.colorSpace)
                            val bmp = hw?.copy(Bitmap.Config.ARGB_8888, false)
                            try { r.hardwareBuffer.close() } catch (_: Exception) {}
                            if (bmp != null) { out = biggestPatch(bmp, name, region); bmp.recycle() }
                        } catch (_: Exception) {}
                        cb(out)
                    }
                    override fun onFailure(errorCode: Int) { cb(null) }
                })
        } catch (_: Exception) { cb(null) }
    }

    private fun matchesColor(name: String, px: Int): Boolean {
        val hsv = FloatArray(3)
        android.graphics.Color.colorToHSV(px, hsv)
        val h = hsv[0]; val s = hsv[1]; val v = hsv[2]
        return when (name) {
            "black" -> v < 0.16f
            "white" -> s < 0.14f && v > 0.88f
            "gray" -> s < 0.14f && v in 0.2f..0.88f
            else -> {
                if (s < 0.45f || v < 0.3f) false
                else when (name) {
                    "red" -> h < 12f || h >= 345f
                    "orange" -> h in 12f..41.9f
                    "yellow" -> h in 42f..69.9f
                    "green" -> h in 70f..149.9f
                    "teal" -> h in 150f..174.9f
                    "cyan" -> h in 175f..199.9f
                    "blue" -> h in 200f..254.9f
                    "purple" -> h in 255f..289.9f
                    "magenta" -> h in 290f..329.9f
                    "pink" -> h in 330f..344.9f
                    else -> false
                }
            }
        }
    }

    /** Coarse grid, then the largest connected blob of matching cells; returns a cell inside it, nearest its middle. */
    private fun biggestPatch(bmp: Bitmap, name: String, region: FloatArray?): FloatArray? {
        val cols = 80
        val rows = (cols * bmp.height / bmp.width.toFloat()).toInt().coerceAtLeast(10)
        val hit = BooleanArray(cols * rows)
        for (yy in 0 until rows) for (xx in 0 until cols) {
            val px = bmp.getPixel(((xx + 0.5f) * bmp.width / cols).toInt(), ((yy + 0.5f) * bmp.height / rows).toInt())
            val fx = (xx + 0.5f) / cols; val fy = (yy + 0.5f) / rows
            val inside = region == null || (fx >= region[0] && fx <= region[2] && fy >= region[1] && fy <= region[3])
            hit[yy * cols + xx] = inside && matchesColor(name, px)
        }
        val seen = BooleanArray(hit.size)
        var best: IntArray? = null
        var bestSize = 0
        val stack = IntArray(hit.size)
        for (start in hit.indices) {
            if (!hit[start] || seen[start]) continue
            var sp = 0; stack[sp++] = start; seen[start] = true
            val cells = ArrayList<Int>()
            while (sp > 0) {
                val c = stack[--sp]; cells.add(c)
                val x = c % cols; val y = c / cols
                if (x > 0 && hit[c - 1] && !seen[c - 1]) { seen[c - 1] = true; stack[sp++] = c - 1 }
                if (x < cols - 1 && hit[c + 1] && !seen[c + 1]) { seen[c + 1] = true; stack[sp++] = c + 1 }
                if (y > 0 && hit[c - cols] && !seen[c - cols]) { seen[c - cols] = true; stack[sp++] = c - cols }
                if (y < rows - 1 && hit[c + cols] && !seen[c + cols]) { seen[c + cols] = true; stack[sp++] = c + cols }
            }
            if (cells.size > bestSize) { bestSize = cells.size; best = cells.toIntArray() }
        }
        val b = best ?: return null
        if (bestSize < 4) return null                                   // too small to be a button
        val mx = b.map { it % cols }.average(); val my = b.map { it / cols }.average()
        val c = b.minByOrNull { (it % cols - mx) * (it % cols - mx) + (it / cols - my) * (it / cols - my) } ?: return null
        return floatArrayOf((c % cols + 0.5f) / cols, (c / cols + 0.5f) / rows)
    }

    @Suppress("DEPRECATION")
    private fun recycle(n: AccessibilityNodeInfo?) {
        try { n?.recycle() } catch (_: Exception) {}
    }
}
