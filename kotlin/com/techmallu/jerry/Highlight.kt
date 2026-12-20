package com.techmallu.jerry

import android.animation.ValueAnimator
import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
import android.graphics.PixelFormat
import android.graphics.RectF
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.view.View
import android.view.WindowManager
import android.view.animation.LinearInterpolator

/** Draws a pulsing circle (with a play mark) over a part of the screen: "play this video?" */
object Highlight {
    private val main = Handler(Looper.getMainLooper())
    private var view: RingView? = null
    private var wm: WindowManager? = null

    private class RingView(ctx: Context, val box: RectF) : View(ctx) {
        private val d = ctx.resources.displayMetrics.density
        private val ring = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            style = Paint.Style.STROKE; color = Color.parseColor("#22D3EE"); strokeWidth = 5 * d
        }
        private val glow = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            style = Paint.Style.STROKE; color = Color.parseColor("#22D3EE"); strokeWidth = 3 * d
        }
        private val frame = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            style = Paint.Style.STROKE; color = Color.parseColor("#AA22D3EE"); strokeWidth = 3 * d
        }
        private val fill = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.FILL; color = Color.parseColor("#3322D3EE") }
        private val tri = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.FILL; color = Color.WHITE }
        private var t = 0f
        private val anim = ValueAnimator.ofFloat(0f, 1f).apply {
            duration = 1100; repeatCount = ValueAnimator.INFINITE; interpolator = LinearInterpolator()
            addUpdateListener { t = it.animatedValue as Float; invalidate() }
        }

        override fun onAttachedToWindow() { super.onAttachedToWindow(); anim.start() }
        override fun onDetachedFromWindow() { anim.cancel(); super.onDetachedFromWindow() }

        override fun onDraw(c: Canvas) {
            val cx = box.centerX(); val cy = box.centerY()
            val r = (minOf(box.width(), box.height()) / 2f * 0.62f).coerceAtLeast(34 * d)
            c.drawRoundRect(box, 14 * d, 14 * d, frame)                 // outline of the whole item
            c.drawCircle(cx, cy, r, fill)
            c.drawCircle(cx, cy, r, ring)
            glow.alpha = (255 * (1f - t)).toInt()
            c.drawCircle(cx, cy, r + t * 26 * d, glow)                  // pulse
            val s = r * 0.42f
            val p = Path().apply { moveTo(cx - s * 0.6f, cy - s); lineTo(cx - s * 0.6f, cy + s); lineTo(cx + s, cy); close() }
            c.drawPath(p, tri)
        }
    }

    /** [b] = [left, top, right, bottom] in screen pixels. Returns false when overlays aren't allowed. */
    @Suppress("DEPRECATION")
    fun show(ctx: Context, b: IntArray, autoHideMs: Long = 90_000): Boolean {
        if (b.size != 4 || !Settings.canDrawOverlays(ctx)) return false
        hide()
        val app = ctx.applicationContext
        val w = app.getSystemService(Context.WINDOW_SERVICE) as WindowManager
        val type = if (Build.VERSION.SDK_INT >= 26) WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
        else WindowManager.LayoutParams.TYPE_PHONE
        val lp = WindowManager.LayoutParams(
            WindowManager.LayoutParams.MATCH_PARENT, WindowManager.LayoutParams.MATCH_PARENT, type,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE or
                WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN or WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
            PixelFormat.TRANSLUCENT
        )
        if (Build.VERSION.SDK_INT >= 28) {
            lp.layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES
        }
        val v = RingView(app, RectF(b[0].toFloat(), b[1].toFloat(), b[2].toFloat(), b[3].toFloat()))
        return try {
            w.addView(v, lp)
            view = v; wm = w
            main.removeCallbacksAndMessages(null)
            main.postDelayed({ hide() }, autoHideMs)
            true
        } catch (_: Exception) { false }
    }

    fun hide() {
        main.removeCallbacksAndMessages(null)
        val v = view ?: return
        try { wm?.removeView(v) } catch (_: Exception) {}
        view = null
    }
}
