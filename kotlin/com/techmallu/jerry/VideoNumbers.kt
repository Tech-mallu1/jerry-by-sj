package com.techmallu.jerry

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.PixelFormat
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.view.View
import android.view.WindowManager
import org.json.JSONArray

/** Numbers every video card on a YouTube-like screen with a badge, so "play video 3" works. */
object VideoNumbers {
    private val main = Handler(Looper.getMainLooper())
    private var view: Badges? = null
    private var wm: WindowManager? = null
    private var boxes: List<IntArray> = emptyList()
    private var labels: List<String> = emptyList()
    private var screenW = 1080
    private var screenH = 2400
    private var curPkg = ""
    private var lastKey = ""
    private var pending = false
    private var lastRun = 0L

    private class Badges(ctx: Context) : View(ctx) {
        var items: List<IntArray> = emptyList()
        var names: List<String> = emptyList()
        private val d = ctx.resources.displayMetrics.density
        private val bg = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.parseColor("#E622D3EE") }
        private val tx = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = Color.BLACK; textSize = 16 * d; textAlign = Paint.Align.CENTER; isFakeBoldText = true
        }
        private val tag = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = Color.WHITE; textSize = 12 * d; textAlign = Paint.Align.LEFT; isFakeBoldText = true; setShadowLayer(3 * d, 0f, 0f, Color.BLACK)
        }
        override fun onDraw(c: Canvas) {
            items.forEachIndexed { i, b ->
                val cx = b[0] + 24 * d; val cy = b[1] + 24 * d
                c.drawCircle(cx, cy, 17 * d, bg)
                c.drawText("${i + 1}", cx, cy + 6 * d, tx)
                val n = names.getOrNull(i) ?: ""
                if (n.isNotEmpty() && n != "video") c.drawText(n, cx + 38 * d, cy + 5 * d, tag)
            }
        }
    }

    fun isVideoApp(pkg: String) = pkg.contains("youtube", true) || pkg.contains("meow", true) || pkg.contains("tube", true)

    /** Called from accessibility events. Cheap; refreshes at most every ~600 ms. */
    fun onEvent(ctx: Context, pkg: String) {
        if (!Prefs.flag(ctx, Prefs.NUMBER_VIDEOS, true)) { hide(); return }
        if (pkg == "com.android.systemui" || pkg == ctx.packageName || pkg.contains("inputmethod") || pkg.contains("keyboard")) return
        if (!isVideoApp(pkg)) { hide(); return }
        val now = System.currentTimeMillis()
        if (pending) return
        pending = true
        main.postDelayed({
            pending = false; lastRun = System.currentTimeMillis(); refresh(ctx)
        }, if (now - lastRun < 600) 600 else 350)
    }

    fun detect(json: String): List<IntArray> {
        val arr = try { JSONArray(json) } catch (_: Exception) { return emptyList() }
        val out = ArrayList<IntArray>()
        for (i in 0 until arr.length()) {
            val o = arr.optJSONObject(i) ?: continue
            val b = o.optJSONArray("b") ?: continue
            if (b.length() != 4) continue
            val low = (o.optString("d") + " " + o.optString("t")).lowercase()
            if (low.contains("sponsored") || low.contains("advert")) continue
            val isCard = o.optBoolean("v", false)
            val looks = o.optBoolean("c", false) && Regex("play video|play short|\\d\\s*views?|\\bago\\b|watching").containsMatchIn(low)
            if (!isCard && !looks) continue
            val box = intArrayOf(b.getInt(0), b.getInt(1), b.getInt(2), b.getInt(3))
            if (box[2] - box[0] < 250 || box[3] - box[1] < 120) continue
            out.add(box)
        }
        // drop boxes that contain or sit inside another kept box
        val kept = ArrayList<IntArray>()
        for (bx in out.sortedBy { (it[2] - it[0]) * (it[3] - it[1]) }) {
            if (kept.none { overlap(it, bx) > 0.5 }) kept.add(bx)
        }
        return kept.sortedWith(compareBy({ it[1] / 40 }, { it[0] }))
    }

    private fun overlap(a: IntArray, b: IntArray): Float {
        val w = minOf(a[2], b[2]) - maxOf(a[0], b[0]); val h = minOf(a[3], b[3]) - maxOf(a[1], b[1])
        if (w <= 0 || h <= 0) return 0f
        val inter = w.toFloat() * h
        return inter / minOf((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1])).toFloat()
    }

    private var settleTries = 0

    private fun refresh(ctx: Context) {
        val svc = JerryAccessibilityService.instance ?: return
        val pkg = try { svc.snapshot()?.pkg ?: "" } catch (_: Exception) { "" }
        if (pkg.isNotEmpty() && !isVideoApp(pkg)) { hide(); return }
        curPkg = pkg
        svc.screenshot { bmp ->
            main.post {
                if (bmp != null) { screenW = bmp.width; screenH = bmp.height }
                var found: List<IntArray> = emptyList()
                if (bmp != null) {
                    found = try { fromPixels(bmp) } catch (_: Exception) { emptyList() }
                    try { bmp.recycle() } catch (_: Exception) {}
                }
                if (found.isEmpty()) {       // no screenshot (or nothing found): fall back to the accessibility tree
                    val snap = try { svc.snapshot() } catch (_: Exception) { null }
                    if (snap != null && isVideoApp(snap.pkg)) found = detect(snap.json)
                }
                apply(ctx, found)
            }
        }
    }

    private fun apply(ctx: Context, found: List<IntArray>) {
        boxes = found.filter { it[3] - it[1] < screenH * 0.6f }     // a video that fills the screen (playing / ad) needs no number
        labels = boxes.map { LabelStore.classify(ctx, curPkg, it, screenW, screenH) }
        val key = boxes.joinToString(";") { it.joinToString(",") } + labels.joinToString(",")
        if (key == lastKey && view != null) { settleTries = 0; return }
        lastKey = key
        if (boxes.isEmpty()) { hideView(); return }
        show(ctx)
        if (settleTries++ < 3) { pending = false; onEvent(ctx, "youtube") }   // the list may still be moving: look again shortly
        else settleTries = 0
    }

    /**
     * Finds video cards, shorts tiles and posts from the pixels of the screen: thumbnails are the big blocks that
     * differ from the page background, while the title/channel rows below them are mostly background.
     * Returns boxes in real screen pixels, top to bottom, left to right.
     */
    fun fromPixels(src: Bitmap): List<IntArray> {
        val sw = 270
        val sh = (src.height * sw / src.width.toFloat()).toInt().coerceAtLeast(1)
        val bm = Bitmap.createScaledBitmap(src, sw, sh, true)
        val px = IntArray(sw * sh); bm.getPixels(px, 0, sw, 0, 0, sw, sh)
        if (bm !== src) try { bm.recycle() } catch (_: Exception) {}
        // background = most common quantised colour
        val hist = HashMap<Int, Int>()
        for (c in px) {
            val k = ((c shr 16 and 255) / 24) * 10000 + ((c shr 8 and 255) / 24) * 100 + ((c and 255) / 24)
            hist[k] = (hist[k] ?: 0) + 1
        }
        val bk = hist.maxByOrNull { it.value }?.key ?: return emptyList()
        val br = (bk / 10000) * 24 + 12; val bg = ((bk / 100) % 100) * 24 + 12; val bb = (bk % 100) * 24 + 12
        val diff = BooleanArray(sw * sh)
        for (i in px.indices) {
            val c = px[i]
            diff[i] = Math.abs((c shr 16 and 255) - br) + Math.abs((c shr 8 and 255) - bg) + Math.abs((c and 255) - bb) > 60
        }
        val top = (sh * 0.05f).toInt(); val bottom = (sh * 0.92f).toInt()
        val row = BooleanArray(sh)
        for (y in top until bottom) {
            var n = 0; for (x in 0 until sw) if (diff[y * sw + x]) n++
            row[y] = n > sw * 0.6f
        }
        val runs = ArrayList<IntArray>()
        var y = 0
        while (y < sh) {
            if (row[y]) {
                val s0 = y
                while (y < sh && (row[y] || (y + 1 until minOf(y + 4, sh)).any { row[it] })) y++
                var e = y; while (e > s0 && !row[e - 1]) e--
                runs.add(intArrayOf(s0, e))
            } else y++
        }
        val out = ArrayList<IntArray>()
        val scale = src.width / sw.toFloat()
        fun add(l: Int, t: Int, r: Int, b: Int) {
            out.add(intArrayOf((l * scale).toInt(), (t * scale).toInt(), (r * scale).toInt(), (b * scale).toInt()))
        }
        for ((s0, e) in runs.map { it[0] to it[1] }) {
            val h = e - s0
            if (h < sw * 0.2f) continue
            val colf = BooleanArray(sw) { x ->
                var n = 0; for (yy in s0 until e) if (diff[yy * sw + x]) n++
                n > h * 0.2f
            }
            val cols = ArrayList<IntArray>()
            var x = 0
            while (x < sw) {
                if (colf[x]) {
                    val st = x
                    while (x < sw && (colf[x] || (x + 1 until minOf(x + 2, sw)).any { colf[it] })) x++
                    if (x - st > sw * 0.15f) cols.add(intArrayOf(st, x))
                } else x++
            }
            if (cols.isEmpty()) continue
            if (cols.size == 1 && cols[0][1] - cols[0][0] > sw * 0.85f) {
                val w = cols[0][1] - cols[0][0]
                val clipped = s0 <= top + 2 || e >= bottom - 2
                if (h < sw * 0.25f && !clipped) continue
                add(0, s0, sw, e)
            } else {
                for (c in cols) {
                    val w = c[1] - c[0]; val th = w * 16f / 9f
                    val n = Math.max(1, Math.round(h / th))
                    for (i in 0 until n) add(c[0], s0 + i * h / n, c[1], s0 + (i + 1) * h / n)
                }
            }
        }
        return out.sortedWith(compareBy({ it[1] / 40 }, { it[0] }))
    }

    @Suppress("DEPRECATION")
    private fun show(ctx: Context) {
        if (!Settings.canDrawOverlays(ctx)) return
        val app = ctx.applicationContext
        val v = view
        if (v != null) { v.items = boxes; v.names = labels; v.invalidate(); return }
        val w = app.getSystemService(Context.WINDOW_SERVICE) as WindowManager
        val type = if (Build.VERSION.SDK_INT >= 26) WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY else WindowManager.LayoutParams.TYPE_PHONE
        val lp = WindowManager.LayoutParams(
            WindowManager.LayoutParams.MATCH_PARENT, WindowManager.LayoutParams.MATCH_PARENT, type,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE or
                WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN or WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
            PixelFormat.TRANSLUCENT)
        if (Build.VERSION.SDK_INT >= 28) lp.layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES
        val nv = Badges(app).also { it.items = boxes; it.names = labels }
        try { w.addView(nv, lp); view = nv; wm = w } catch (_: Exception) {}
    }

    private fun hideView() {
        val v = view ?: return
        try { wm?.removeView(v) } catch (_: Exception) {}
        view = null
    }

    fun has() = boxes.isNotEmpty()

    fun hide() { boxes = emptyList(); lastKey = ""; hideView() }

    /** Pass the live detections to the teaching screen. */
    fun current(): Triple<List<IntArray>, List<String>, String> = Triple(boxes, labels, curPkg)

    /** Tap number [n] (counting only items called [label] when given). Returns a short spoken note, or "" on success. */
    fun pick(ctx: Context, n: Int, label: String = ""): String {
        val idx = if (label.isEmpty()) boxes.indices.toList() else boxes.indices.filter { labels.getOrNull(it) == label }
        val i = idx.getOrNull(n - 1)
        if (i == null) {
            return if (boxes.isEmpty()) "I don't see numbered videos here. Open YouTube first."
            else "There is no ${if (label.isEmpty()) "video" else label} $n; I see ${idx.size}."
        }
        val b = boxes[i]
        val ok = Vision.tapChecked((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
        return if (ok) "" else "I couldn't tap number $n."
    }
}
