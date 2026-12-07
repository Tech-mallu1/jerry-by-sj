package com.techmallu.jerry

import android.content.Context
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
    private var lastKey = ""
    private var pending = false
    private var lastRun = 0L

    private class Badges(ctx: Context) : View(ctx) {
        var items: List<IntArray> = emptyList()
        private val d = ctx.resources.displayMetrics.density
        private val bg = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.parseColor("#E622D3EE") }
        private val tx = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = Color.BLACK; textSize = 16 * d; textAlign = Paint.Align.CENTER; isFakeBoldText = true
        }
        override fun onDraw(c: Canvas) {
            items.forEachIndexed { i, b ->
                val cx = b[0] + 24 * d; val cy = b[1] + 24 * d
                c.drawCircle(cx, cy, 17 * d, bg)
                c.drawText("${i + 1}", cx, cy + 6 * d, tx)
            }
        }
    }

    fun isVideoApp(pkg: String) = pkg.contains("youtube", true) || pkg.contains("meow", true)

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

    private fun refresh(ctx: Context) {
        val svc = JerryAccessibilityService.instance ?: return
        val snap = try { svc.snapshot() } catch (_: Exception) { null } ?: return
        if (!isVideoApp(snap.pkg)) { hide(); return }
        boxes = detect(snap.json)
        val key = boxes.joinToString(";") { it.joinToString(",") }
        if (key == lastKey && view != null) return
        lastKey = key
        if (boxes.isEmpty()) { hideView(); return }
        show(ctx)
    }

    @Suppress("DEPRECATION")
    private fun show(ctx: Context) {
        if (!Settings.canDrawOverlays(ctx)) return
        val app = ctx.applicationContext
        val v = view
        if (v != null) { v.items = boxes; v.invalidate(); return }
        val w = app.getSystemService(Context.WINDOW_SERVICE) as WindowManager
        val type = if (Build.VERSION.SDK_INT >= 26) WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY else WindowManager.LayoutParams.TYPE_PHONE
        val lp = WindowManager.LayoutParams(
            WindowManager.LayoutParams.MATCH_PARENT, WindowManager.LayoutParams.MATCH_PARENT, type,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE or
                WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN or WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
            PixelFormat.TRANSLUCENT)
        if (Build.VERSION.SDK_INT >= 28) lp.layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES
        val nv = Badges(app).also { it.items = boxes }
        try { w.addView(nv, lp); view = nv; wm = w } catch (_: Exception) {}
    }

    private fun hideView() {
        val v = view ?: return
        try { wm?.removeView(v) } catch (_: Exception) {}
        view = null
    }

    fun has() = boxes.isNotEmpty()

    fun hide() { boxes = emptyList(); lastKey = ""; hideView() }

    /** Tap video number [n]. Returns a short spoken note, or "" on success. */
    fun pick(ctx: Context, n: Int): String {
        val b = boxes.getOrNull(n - 1)
        if (b == null) {
            return if (boxes.isEmpty()) "I don't see numbered videos here. Open YouTube first." else "There is no video $n; I see ${boxes.size}."
        }
        val ok = Vision.tapChecked((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
        return if (ok) "" else "I couldn't tap video $n."
    }
}
