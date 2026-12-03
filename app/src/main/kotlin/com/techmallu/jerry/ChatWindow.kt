package com.techmallu.jerry

import android.content.Context
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView

/**
 * A floating chat panel over any app. Your question appears as a bubble, the answer is typed out letter by letter while Jerry reads it,
 * and the next question continues in the same panel. It hides itself after a quiet while, or when you say "close chat" or tap the cross.
 * (Every question and answer is also saved in Jerry's notes by the brain.)
 */
object ChatWindow {
    private val ui = Handler(Looper.getMainLooper())
    private var wm: WindowManager? = null
    private var root: LinearLayout? = null
    private var list: LinearLayout? = null
    private var scroll: ScrollView? = null
    private var typing: Runnable? = null
    private const val IDLE_MS = 150_000L
    private val hideLater = Runnable { close() }

    private fun dp(c: Context, v: Int) = (v * c.resources.displayMetrics.density).toInt()

    private fun ensure(ctx: Context): Boolean {
        if (root != null) return true
        if (!Settings.canDrawOverlays(ctx)) return false
        val app = ctx.applicationContext
        val m = app.getSystemService(Context.WINDOW_SERVICE) as WindowManager
        val panel = LinearLayout(app).apply {
            orientation = LinearLayout.VERTICAL
            background = GradientDrawable().apply { setColor(Color.parseColor("#EE15181F")); cornerRadius = dp(app, 18).toFloat(); setStroke(dp(app, 1), Color.parseColor("#44FFFFFF")) }
            setPadding(dp(app, 12), dp(app, 8), dp(app, 12), dp(app, 10))
        }
        val bar = LinearLayout(app).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
        bar.addView(TextView(app).apply { text = "Jerry"; setTextColor(Color.WHITE); textSize = 14f; typeface = Typeface.DEFAULT_BOLD },
            LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        bar.addView(TextView(app).apply {
            text = "✕"; setTextColor(Color.WHITE); textSize = 18f; setPadding(dp(app, 14), dp(app, 4), dp(app, 4), dp(app, 4))
            setOnClickListener { close() }
        })
        panel.addView(bar)
        val l = LinearLayout(app).apply { orientation = LinearLayout.VERTICAL }
        val sv = ScrollView(app).apply { addView(l) }
        panel.addView(sv, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        val h = (app.resources.displayMetrics.heightPixels * 0.5f).toInt()
        val type = if (Build.VERSION.SDK_INT >= 26) WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY else @Suppress("DEPRECATION") WindowManager.LayoutParams.TYPE_PHONE
        val lp = WindowManager.LayoutParams(WindowManager.LayoutParams.MATCH_PARENT, h, type,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL, PixelFormat.TRANSLUCENT).apply {
            gravity = Gravity.BOTTOM; x = 0; y = dp(app, 12)
            horizontalMargin = 0.03f
        }
        return try { m.addView(panel, lp); wm = m; root = panel; list = l; scroll = sv; true } catch (_: Throwable) { false }
    }

    private fun bubble(ctx: Context, text: String, mine: Boolean): TextView {
        val tv = TextView(ctx.applicationContext).apply {
            this.text = text; textSize = 15f; setTextColor(Color.WHITE)
            setPadding(dp(ctx, 10), dp(ctx, 6), dp(ctx, 10), dp(ctx, 6))
            background = GradientDrawable().apply { setColor(Color.parseColor(if (mine) "#334B7BEC" else "#33FFFFFF")); cornerRadius = dp(ctx, 12).toFloat() }
            setTextIsSelectable(true)
        }
        val lp = LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply {
            topMargin = dp(ctx, 6); gravity = if (mine) Gravity.END else Gravity.START
        }
        list?.addView(tv, lp)
        return tv
    }

    private fun toBottom() { scroll?.post { scroll?.fullScroll(View.FOCUS_DOWN) } }
    private fun touch() { ui.removeCallbacks(hideLater); ui.postDelayed(hideLater, IDLE_MS) }

    /** Your question, shown at once. */
    fun question(ctx: Context, q: String) {
        ui.post {
            if (!ensure(ctx)) return@post
            finishTyping()
            bubble(ctx, q, true); toBottom(); touch()
        }
    }

    private var pendingFull: Pair<TextView, String>? = null

    private fun finishTyping() {
        typing?.let { ui.removeCallbacks(it) }; typing = null
        pendingFull?.let { (tv, full) -> tv.text = full }; pendingFull = null
    }

    /** The answer, typed out. About 45 letters a second, so it keeps ahead of the voice and can be read as it appears. */
    fun answer(ctx: Context, text: String) {
        ui.post {
            if (!ensure(ctx)) return@post
            finishTyping()
            val tv = bubble(ctx, "", false)
            pendingFull = Pair(tv, text)
            var i = 0
            val step = object : Runnable {
                override fun run() {
                    i = minOf(text.length, i + 2)
                    tv.text = text.substring(0, i)
                    toBottom()
                    if (i < text.length) ui.postDelayed(this, 40) else { pendingFull = null; typing = null; touch() }
                }
            }
            typing = step
            ui.post(step)
        }
    }

    fun isOpen() = root != null

    /** An answer has been shown in this panel, so a new question is a follow-up. */
    fun hasAnswer() = (list?.childCount ?: 0) >= 2

    fun close() {
        ui.post {
            finishTyping()
            ui.removeCallbacks(hideLater)
            root?.let { try { wm?.removeView(it) } catch (_: Throwable) {} }
            root = null; list = null; scroll = null
        }
    }
}
