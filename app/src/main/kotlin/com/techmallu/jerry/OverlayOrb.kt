package com.techmallu.jerry

import android.content.Context
import android.graphics.PixelFormat
import android.os.Build
import android.provider.Settings
import android.view.Gravity
import android.view.WindowManager

/** Small floating orb shown over other apps while Jerry is active. Tap it to stop Jerry. */
class OverlayOrb(private val ctx: Context, private val onTap: () -> Unit) {
    private val wm = ctx.getSystemService(Context.WINDOW_SERVICE) as WindowManager
    private var view: OrbView? = null

    @Suppress("DEPRECATION")
    fun show() {
        if (view != null || !Settings.canDrawOverlays(ctx)) return
        val d = ctx.resources.displayMetrics.density
        val size = (64 * d).toInt()
        val type = if (Build.VERSION.SDK_INT >= 26) WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
        else WindowManager.LayoutParams.TYPE_PHONE
        val lp = WindowManager.LayoutParams(
            size, size, type,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL,
            PixelFormat.TRANSLUCENT
        ).apply {
            gravity = Gravity.TOP or Gravity.END
            x = (12 * d).toInt()
            y = (110 * d).toInt()
        }
        val v = OrbView(ctx)
        v.setOnClickListener { onTap() }
        try { wm.addView(v, lp); view = v } catch (_: Exception) {}
    }

    /** Faint while the mic is off (media playing); tap it to talk. */
    fun setDim(on: Boolean) { view?.alpha = if (on) 0.4f else 1f }

    fun hide() {
        view?.let { try { wm.removeView(it) } catch (_: Exception) {} }
        view = null
    }
}
