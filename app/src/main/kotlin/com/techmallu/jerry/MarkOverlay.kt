package com.techmallu.jerry

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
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

    fun start(svc: JerryAccessibilityService) {
        val pkg = try { svc.foregroundPkg() } catch (_: Throwable) { "" }
        val ctx = svc.applicationContext
        val dm = svc.resources.displayMetrics
        val v = MarkView(svc, "Tap the exact spot to mark", emptyList()) { x, y ->
            main.postDelayed({ remove() }, 700)
            worker.execute {
                val say = try { Brain.markTap(pkg, x, y, dm.widthPixels, dm.heightPixels) } catch (_: Throwable) { "Got the spot. What should I call it?" }
                main.post { Speaker.speak(ctx, say, "en") { if (!JerryService.isActive()) JerryService.start(ctx) } }
            }
        }
        add(svc, v, true, 90_000)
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
