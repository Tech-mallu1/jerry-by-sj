package com.techmallu.jerry

import android.content.Context
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.Typeface
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.text.TextUtils
import android.view.Gravity
import android.view.View
import android.view.WindowManager
import android.widget.LinearLayout
import android.widget.TextView

/**
 * See-through captions over every app: what Jerry hears (live, while you talk) and what Jerry says.
 * No background, white text with a dark outline glow so it reads on any screen. It never takes touches.
 * Fades away after a few seconds of quiet.
 */
object Captions {
    private var wm: WindowManager? = null
    private var box: LinearLayout? = null
    private var heardV: TextView? = null
    private var jerryV: TextView? = null
    private val main = Handler(Looper.getMainLooper())
    private var app: Context? = null
    private var lastHeard = ""
    private var lastReply = ""
    private val hideLater = Runnable { box?.visibility = View.GONE }
    private val sub: () -> Unit = { refresh() }

    @Suppress("DEPRECATION")
    fun show(ctx: Context) {
        val c = ctx.applicationContext
        if (box != null || !Prefs.flag(c, Prefs.CAPTIONS, true) || !Settings.canDrawOverlays(c)) return
        app = c
        val d = c.resources.displayMetrics.density
        fun tv(color: Int, size: Float, bold: Boolean) = TextView(c).apply {
            setTextColor(color); textSize = size; gravity = Gravity.CENTER
            if (bold) typeface = Typeface.DEFAULT_BOLD
            setShadowLayer(6f * d, 0f, 0f, Color.BLACK)       // dark glow instead of a background
            maxLines = 4; ellipsize = TextUtils.TruncateAt.START
        }
        val h = tv(0xFFB3E5FC.toInt(), captionSize(c) - 1f, false)
        val j = tv(Color.WHITE, captionSize(c), true)
        val b = LinearLayout(c).apply {
            orientation = LinearLayout.VERTICAL; setPadding((16 * d).toInt(), 0, (16 * d).toInt(), 0)
            addView(h); addView(j); visibility = View.GONE
        }
        val type = if (Build.VERSION.SDK_INT >= 26) WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY else WindowManager.LayoutParams.TYPE_PHONE
        val lp = WindowManager.LayoutParams(
            WindowManager.LayoutParams.MATCH_PARENT, WindowManager.LayoutParams.WRAP_CONTENT, type,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL,
            PixelFormat.TRANSLUCENT
        ).apply {
            val top = Prefs.str(c, Prefs.CAPTION_POS, "bottom").lowercase().startsWith("t")
            gravity = (if (top) Gravity.TOP else Gravity.BOTTOM) or Gravity.CENTER_HORIZONTAL
            y = ((if (top) 70 else 96) * d).toInt()
        }
        val w = c.getSystemService(Context.WINDOW_SERVICE) as WindowManager
        try { w.addView(b, lp); wm = w; box = b; heardV = h; jerryV = j; JerryBus.subscribe(sub) } catch (_: Exception) {}
    }

    private fun captionSize(c: Context): Float = (Prefs.str(c, Prefs.CAPTION_SIZE, "").trim().toFloatOrNull() ?: 17f).coerceIn(11f, 30f)

    private fun refresh() {
        val b = box ?: return
        val hr = JerryBus.heard.trim(); val rp = JerryBus.reply.trim()
        // show only what changed since last time, so old text doesn't pop back up
        val newHeard = hr != lastHeard; val newReply = rp != lastReply
        if (!newHeard && !newReply && JerryBus.state == JState.IDLE) return
        lastHeard = hr; lastReply = rp
        if (newHeard && hr.isNotEmpty()) heardV?.text = "🎤 $hr"
        if (newReply && rp.isNotEmpty()) jerryV?.text = rp
        if (newHeard && hr.isNotEmpty() && JerryBus.state == JState.LISTENING) jerryV?.text = ""     // a new question: clear the old answer
        if (hr.isEmpty() && rp.isEmpty()) { b.visibility = View.GONE; return }
        heardV?.visibility = if (heardV?.text.isNullOrEmpty()) View.GONE else View.VISIBLE
        jerryV?.visibility = if (jerryV?.text.isNullOrEmpty()) View.GONE else View.VISIBLE
        b.visibility = View.VISIBLE
        main.removeCallbacks(hideLater)
        main.postDelayed(hideLater, if (JerryBus.state == JState.LISTENING) 9000L else 7000L)
    }

    fun hide() {
        main.removeCallbacks(hideLater)
        JerryBus.unsubscribe(sub)
        box?.let { try { wm?.removeView(it) } catch (_: Exception) {} }
        box = null; heardV = null; jerryV = null
    }

    /** Apply a changed setting right away. */
    fun reload(ctx: Context) { hide(); if (Bubble.isShown()) show(ctx) }
}
