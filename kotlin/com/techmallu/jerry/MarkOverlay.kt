package com.techmallu.jerry

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RectF
import android.os.Handler
import android.os.Looper
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import org.json.JSONArray
import java.util.concurrent.Executors

/**
 * Mark mode. A see-through layer covers the screen; your next tap is caught here (the app underneath does not get it),
 * its exact coordinates are sent to teach.py, and you give the spot a name by voice. "Click <name>" later taps that point.
 * "Show my marks" draws the saved spots of the current app for a few seconds.
 */
object MarkOverlay {
    private val main = Handler(Looper.getMainLooper())
    private val worker = Executors.newSingleThreadExecutor()
    private var view: View? = null
    private var wm: WindowManager? = null

    private fun lp(touchable: Boolean): WindowManager.LayoutParams {
        var flags = WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN or
            WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS
        if (!touchable) flags = flags or WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE
        return WindowManager.LayoutParams(
            WindowManager.LayoutParams.MATCH_PARENT, WindowManager.LayoutParams.MATCH_PARENT,
            WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY, flags, android.graphics.PixelFormat.TRANSLUCENT
        )
    }

    fun remove() {
        main.post {
            try { view?.let { wm?.removeView(it) } } catch (_: Throwable) {}
            view = null
        }
    }

    private class MarkView(ctx: Context, val hint: String, val dots: List<Triple<String, Int, Int>>, val onTap: ((Int, Int) -> Unit)?) : View(ctx) {
        private val dim = Paint().apply { color = Color.argb(60, 0, 0, 0) }
        private val ring = Paint().apply { color = Color.rgb(255, 235, 59); style = Paint.Style.STROKE; strokeWidth = 6f; isAntiAlias = true }
        private val fill = Paint().apply { color = Color.argb(140, 255, 87, 34); isAntiAlias = true }
        private val txt = Paint().apply { color = Color.WHITE; textSize = 40f; isAntiAlias = true; setShadowLayer(6f, 0f, 0f, Color.BLACK) }
        private var tx = -1f; private var ty = -1f
        override fun onDraw(c: Canvas) {
            if (onTap != null) c.drawRect(0f, 0f, width.toFloat(), height.toFloat(), dim)
            c.drawText(hint, 40f, 140f, txt)
            for ((label, x, y) in dots) { c.drawCircle(x.toFloat(), y.toFloat(), 34f, fill); c.drawCircle(x.toFloat(), y.toFloat(), 34f, ring); c.drawText(label, x + 44f, y + 14f, txt) }
            if (tx >= 0) {
                c.drawLine(tx - 70, ty, tx + 70, ty, ring); c.drawLine(tx, ty - 70, tx, ty + 70, ring)
                c.drawCircle(tx, ty, 30f, ring)
            }
        }
        override fun onTouchEvent(e: MotionEvent): Boolean {
            if (onTap == null) return false
            if (e.actionMasked == MotionEvent.ACTION_DOWN || e.actionMasked == MotionEvent.ACTION_MOVE) { tx = e.rawX; ty = e.rawY; invalidate() }
            if (e.actionMasked == MotionEvent.ACTION_UP) { tx = e.rawX; ty = e.rawY; invalidate(); onTap.invoke(e.rawX.toInt(), e.rawY.toInt()) }
            return true
        }
    }

    private fun add(svc: JerryAccessibilityService, v: View, touchable: Boolean, autoMs: Long) {
        remove()
        main.post {
            val w = svc.getSystemService(Context.WINDOW_SERVICE) as WindowManager
            wm = w
            try { w.addView(v, lp(touchable)); view = v } catch (_: Throwable) { return@post }
            main.postDelayed({ if (view === v) remove() }, autoMs)
        }
    }

    /**
     * The moving dot. Drag anywhere to slide the dot (like a laptop trackpad, so your finger never hides it), tap to jump it,
     * nudge it with the arrows, then press MARK HERE. The long thin lines through the dot line up with the edges of the box.
     */
    private class DotView(ctx: Context, startX: Float, startY: Float, val onMark: (Int, Int) -> Unit, val onCancel: () -> Unit) : View(ctx) {
        private val dim = Paint().apply { color = Color.argb(40, 0, 0, 0) }
        private val line = Paint().apply { color = Color.argb(200, 255, 235, 59); strokeWidth = 2f; isAntiAlias = true }
        private val ring = Paint().apply { color = Color.rgb(255, 235, 59); style = Paint.Style.STROKE; strokeWidth = 5f; isAntiAlias = true }
        private val dotFill = Paint().apply { color = Color.rgb(255, 61, 0); isAntiAlias = true }
        private val dotEdge = Paint().apply { color = Color.WHITE; style = Paint.Style.STROKE; strokeWidth = 4f; isAntiAlias = true }
        private val panel = Paint().apply { color = Color.argb(215, 15, 23, 42) }
        private val btn = Paint().apply { color = Color.argb(255, 51, 65, 85); isAntiAlias = true }
        private val green = Paint().apply { color = Color.rgb(22, 163, 74); isAntiAlias = true }
        private val red = Paint().apply { color = Color.rgb(185, 28, 28); isAntiAlias = true }
        private val txt = Paint().apply { color = Color.WHITE; textSize = 40f; isAntiAlias = true; textAlign = Paint.Align.CENTER }
        private val small = Paint().apply { color = Color.rgb(203, 213, 225); textSize = 34f; isAntiAlias = true; textAlign = Paint.Align.CENTER }
        var dx = startX; var dy = startY
        private var lastX = 0f; private var lastY = 0f; private var travelled = 0f
        private var downBtn = ""
        private val rects = LinkedHashMap<String, RectF>()
        private var panelTop = false

        private fun layout() {
            rects.clear()
            val w = width.toFloat(); val h = height.toFloat()
            val ph = 380f
            val top = if (panelTop) 90f else h - ph - 60f
            val cw = (w - 40f) / 4f
            val names = listOf("L" to "◀", "U" to "▲", "D" to "▼", "R" to "▶")
            for ((i, n) in names.withIndex()) rects[n.first] = RectF(20f + i * cw + 6, top + 90f, 20f + (i + 1) * cw - 6, top + 200f)
            rects["MARK"] = RectF(26f, top + 214f, w / 2f - 6, top + 340f)
            rects["CANCEL"] = RectF(w / 2f + 6, top + 214f, w - 26f, top + 340f)
        }

        override fun onSizeChanged(w: Int, h: Int, ow: Int, oh: Int) { super.onSizeChanged(w, h, ow, oh); layout() }

        override fun onDraw(c: Canvas) {
            val want = dy > height / 2f
            if (want != panelTop) { panelTop = want; layout() }
            c.drawRect(0f, 0f, width.toFloat(), height.toFloat(), dim)
            c.drawLine(0f, dy, width.toFloat(), dy, line); c.drawLine(dx, 0f, dx, height.toFloat(), line)
            c.drawCircle(dx, dy, 44f, ring)
            c.drawCircle(dx, dy, 13f, dotFill); c.drawCircle(dx, dy, 13f, dotEdge)
            val top = if (panelTop) 90f else height - 380f - 60f
            c.drawRect(0f, top, width.toFloat(), top + 380f, panel)
            c.drawText("Move the dot onto the spot, then MARK HERE", width / 2f, top + 52f, txt.apply { textSize = 36f })
            c.drawText("x ${dx.toInt()}   y ${dy.toInt()}   (drag anywhere, tap to jump)", width / 2f, top + 380f - 12f, small)
            for ((k, r) in rects) {
                c.drawRoundRect(r, 18f, 18f, if (k == "MARK") green else if (k == "CANCEL") red else btn)
                val label = when (k) { "MARK" -> "MARK HERE"; "CANCEL" -> "CANCEL"; "L" -> "◀"; "U" -> "▲"; "D" -> "▼"; else -> "▶" }
                c.drawText(label, r.centerX(), r.centerY() + 14f, txt.apply { textSize = 44f })
            }
        }

        private fun hit(x: Float, y: Float): String = rects.entries.firstOrNull { it.value.contains(x, y) }?.key ?: ""

        private fun nudge(k: String) {
            when (k) { "L" -> dx -= 4f; "R" -> dx += 4f; "U" -> dy -= 4f; "D" -> dy += 4f }
            dx = dx.coerceIn(0f, width - 1f); dy = dy.coerceIn(0f, height - 1f); invalidate()
        }

        override fun onTouchEvent(e: MotionEvent): Boolean {
            when (e.actionMasked) {
                MotionEvent.ACTION_DOWN -> { lastX = e.rawX; lastY = e.rawY; travelled = 0f; downBtn = hit(e.rawX, e.rawY) }
                MotionEvent.ACTION_MOVE -> if (downBtn.isEmpty()) {
                    val mx = e.rawX - lastX; val my = e.rawY - lastY
                    travelled += Math.abs(mx) + Math.abs(my)
                    lastX = e.rawX; lastY = e.rawY
                    dx = (dx + mx).coerceIn(0f, width - 1f); dy = (dy + my).coerceIn(0f, height - 1f); invalidate()
                }
                MotionEvent.ACTION_UP -> {
                    if (downBtn.isNotEmpty()) {
                        if (hit(e.rawX, e.rawY) == downBtn) when (downBtn) {
                            "MARK" -> onMark(dx.toInt(), dy.toInt())
                            "CANCEL" -> onCancel()
                            else -> nudge(downBtn)
                        }
                    } else if (travelled < 24f) { dx = e.rawX; dy = e.rawY; invalidate() }
                    downBtn = ""
                }
            }
            return true
        }
    }

    /** [x0], [y0]: where the dot starts (the middle of the screen when -1). */
    fun start(svc: JerryAccessibilityService, x0: Int = -1, y0: Int = -1) {
        val pkg = try { svc.foregroundPkg() } catch (_: Throwable) { "" }
        val ctx = svc.applicationContext
        val dm = svc.resources.displayMetrics
        val v = DotView(svc, if (x0 >= 0) x0.toFloat() else dm.widthPixels / 2f, if (y0 >= 0) y0.toFloat() else dm.heightPixels / 2f, { x, y ->
            remove()
            worker.execute {
                val say = try { Brain.markTap(pkg, x, y, dm.widthPixels, dm.heightPixels) } catch (_: Throwable) { "Got the spot. What should I call it?" }
                main.post { Speaker.speak(ctx, say, "en") { if (!JerryService.isActive()) JerryService.start(ctx) } }
            }
        }, { remove() })
        add(svc, v, true, 240_000)
    }

    fun show(svc: JerryAccessibilityService, marks: JSONArray) {
        val pkg = try { svc.foregroundPkg() } catch (_: Throwable) { "" }
        val dots = ArrayList<Triple<String, Int, Int>>()
        for (i in 0 until marks.length()) {
            val m = marks.getJSONObject(i)
            if (pkg.isEmpty() || m.optString("pkg") == pkg) dots.add(Triple(m.optString("label"), m.getInt("x"), m.getInt("y")))
        }
        add(svc, MarkView(svc, if (dots.isEmpty()) "No marks in this app" else "Your marks", dots, null), false, 6_000)
    }
}
