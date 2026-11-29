package com.techmallu.jerry

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.PixelFormat
import android.os.Build
import android.provider.Settings
import android.view.Gravity
import android.view.View
import android.view.WindowManager

/** The cursor dot drawn over every app in air hand mode. It never takes touches. */
class AirCursor(private val ctx: Context) {
    private val wm = ctx.getSystemService(Context.WINDOW_SERVICE) as WindowManager
    private var view: Dot? = null
    private var lp: WindowManager.LayoutParams? = null
    private val size = (36 * ctx.resources.displayMetrics.density).toInt()

    private class Dot(c: Context) : View(c) {
        var clicking = false
        private val p = Paint(Paint.ANTI_ALIAS_FLAG)
        override fun onDraw(c: Canvas) {
            val r = width / 2f
            p.style = Paint.Style.FILL; p.color = if (clicking) Color.argb(220, 0, 230, 118) else Color.argb(170, 0, 229, 255)
            c.drawCircle(r, r, r * 0.8f, p)
            p.style = Paint.Style.STROKE; p.strokeWidth = r * 0.14f; p.color = Color.WHITE
            c.drawCircle(r, r, r * 0.8f, p)
        }
    }

    @Suppress("DEPRECATION")
    fun show(fx: Float, fy: Float) {
        if (view != null || !Settings.canDrawOverlays(ctx)) return
        val type = if (Build.VERSION.SDK_INT >= 26) WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY else WindowManager.LayoutParams.TYPE_PHONE
        val params = WindowManager.LayoutParams(size, size, type,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE or
                WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN, PixelFormat.TRANSLUCENT).apply { gravity = Gravity.TOP or Gravity.START }
        val v = Dot(ctx)
        lp = params; view = v
        position(fx, fy)
        try { wm.addView(v, params) } catch (_: Exception) { view = null }
    }

    private fun position(fx: Float, fy: Float) {
        val dm = ctx.resources.displayMetrics
        lp?.x = (fx * dm.widthPixels - size / 2).toInt()
        lp?.y = (fy * dm.heightPixels - size / 2).toInt()
    }

    fun move(fx: Float, fy: Float, press: Boolean) {
        val v = view ?: return
        position(fx, fy)
        v.clicking = press
        v.invalidate()
        try { wm.updateViewLayout(v, lp) } catch (_: Exception) {}
        if (press) v.postDelayed({ v.clicking = false; v.invalidate() }, 250)
    }

    fun hide() {
        view?.let { try { wm.removeView(it) } catch (_: Exception) {} }
        view = null
    }
}
