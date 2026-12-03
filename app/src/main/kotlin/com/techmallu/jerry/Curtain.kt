package com.techmallu.jerry

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Color
import android.graphics.PixelFormat
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.view.WindowManager
import android.widget.ImageView

/**
 * A full-screen picture of what the screen looked like a moment ago, laid over everything (touches go through it). While Jerry opens
 * Chrome or the Google app in the background to ask AI Mode, you keep seeing your own screen, with only the chat panel changing.
 */
object Curtain {
    private val ui = Handler(Looper.getMainLooper())
    private var wm: WindowManager? = null
    private var view: ImageView? = null

    fun show(ctx: Context, bmp: Bitmap?) {
        ui.post {
            hideNow()
            if (!Settings.canDrawOverlays(ctx)) return@post
            val app = ctx.applicationContext
            val m = app.getSystemService(Context.WINDOW_SERVICE) as WindowManager
            val v = ImageView(app).apply {
                scaleType = ImageView.ScaleType.FIT_XY
                if (bmp != null) setImageBitmap(bmp) else setBackgroundColor(Color.parseColor("#FF0E1014"))
            }
            val type = if (Build.VERSION.SDK_INT >= 26) WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY else @Suppress("DEPRECATION") WindowManager.LayoutParams.TYPE_PHONE
            val lp = WindowManager.LayoutParams(WindowManager.LayoutParams.MATCH_PARENT, WindowManager.LayoutParams.MATCH_PARENT, type,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE or
                    WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN or WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS, PixelFormat.TRANSLUCENT)
            if (Build.VERSION.SDK_INT >= 28) lp.layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES
            try { m.addView(v, lp); wm = m; view = v } catch (_: Throwable) {}
        }
    }

    private fun hideNow() {
        view?.let { try { wm?.removeView(it) } catch (_: Throwable) {} }
        view = null
    }

    fun hide() { ui.post { hideNow() } }
}
