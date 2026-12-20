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
import android.view.animation.DecelerateInterpolator
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import org.json.JSONArray
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * A floating chat panel over any app. Your question appears as a bubble, the answer is typed out letter by letter while Jerry reads it,
 * and the next question continues in the same panel. "History" lists the saved chats; tapping one brings it back so you can carry on.
 * It hides itself after a quiet while, or when you say "close chat" or tap the cross.
 * (Every question and answer is also saved in Jerry's notes by the brain.)
 */
object ChatWindow {
    private val ui = Handler(Looper.getMainLooper())
    private var wm: WindowManager? = null
    private var root: LinearLayout? = null
    private var params: WindowManager.LayoutParams? = null
    private var list: LinearLayout? = null
    private var scroll: ScrollView? = null
    private var typing: Runnable? = null
    private var pendingFull: Pair<TextView, String>? = null
    private var lastQ = ""
    private var thinkingTv: TextView? = null
    private var dots: Runnable? = null
    private var big = false
    private val turns = ArrayList<Pair<String, String>>()       // what was said in this panel, for follow-up context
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
            background = GradientDrawable().apply { setColor(Color.parseColor("#F015181F")); cornerRadius = dp(app, 18).toFloat(); setStroke(dp(app, 1), Color.parseColor("#44FFFFFF")) }
            setPadding(dp(app, 12), dp(app, 8), dp(app, 12), dp(app, 10))
        }
        val bar = LinearLayout(app).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
        bar.addView(TextView(app).apply { text = "Jerry"; setTextColor(Color.WHITE); textSize = 14f; typeface = Typeface.DEFAULT_BOLD },
            LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        bar.addView(TextView(app).apply {
            text = "\u2922"; setTextColor(Color.parseColor("#9DB7FF")); textSize = 17f; setPadding(dp(app, 10), dp(app, 4), dp(app, 10), dp(app, 4))
            setOnClickListener { toggleSize(app) }
        })
        bar.addView(TextView(app).apply {
            text = "History"; setTextColor(Color.parseColor("#9DB7FF")); textSize = 13f; setPadding(dp(app, 10), dp(app, 6), dp(app, 10), dp(app, 6))
            setOnClickListener { history(app) }
        })
        bar.addView(TextView(app).apply {
            text = "✕"; setTextColor(Color.WHITE); textSize = 18f; setPadding(dp(app, 12), dp(app, 4), dp(app, 4), dp(app, 4))
            setOnClickListener { close() }
        })
        panel.addView(bar)
        val l = LinearLayout(app).apply { orientation = LinearLayout.VERTICAL }
        val sv = ScrollView(app).apply { addView(l) }
        panel.addView(sv, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        val h = (app.resources.displayMetrics.heightPixels * (if (big) 0.94f else 0.80f)).toInt()
        val type = if (Build.VERSION.SDK_INT >= 26) WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY else @Suppress("DEPRECATION") WindowManager.LayoutParams.TYPE_PHONE
        val lp = WindowManager.LayoutParams(WindowManager.LayoutParams.MATCH_PARENT, h, type,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL, PixelFormat.TRANSLUCENT).apply {
            gravity = Gravity.BOTTOM; x = 0; y = dp(app, 12)
            horizontalMargin = 0.03f
        }
        panel.alpha = 0f; panel.translationY = dp(app, 40).toFloat()
        val ok = try { m.addView(panel, lp); wm = m; root = panel; params = lp; list = l; scroll = sv; true } catch (_: Throwable) { false }
        if (ok) panel.animate().alpha(1f).translationY(0f).setDuration(240).setInterpolator(DecelerateInterpolator()).start()
        return ok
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
        tv.alpha = 0f; tv.translationY = dp(ctx, 10).toFloat()
        list?.addView(tv, lp)
        tv.animate().alpha(1f).translationY(0f).setDuration(200).setInterpolator(DecelerateInterpolator()).start()
        return tv
    }

    private fun toBottom() { val sv = scroll ?: return; sv.post { sv.scrollTo(0, (sv.getChildAt(0)?.height ?: 0)) } }
    private fun touch() { ui.removeCallbacks(hideLater); ui.postDelayed(hideLater, IDLE_MS) }

    private fun stopDots() { dots?.let { ui.removeCallbacks(it) }; dots = null }

    private fun finishTyping() {
        typing?.let { ui.removeCallbacks(it) }; typing = null
        pendingFull?.let { (tv, full) -> tv.text = full }; pendingFull = null
    }

    /** Your question, shown at once. */
    fun question(ctx: Context, q: String) {
        ui.post {
            if (!ensure(ctx)) return@post
            finishTyping()
            lastQ = q
            bubble(ctx, q, true); toBottom(); touch()
        }
    }

    /** A small "Thinking..." bubble with moving dots while the answer is being fetched. */
    fun thinking(ctx: Context) {
        ui.post {
            if (!ensure(ctx)) return@post
            stopDots()
            val tv = bubble(ctx, "Thinking", false)
            tv.setTextIsSelectable(false)
            thinkingTv = tv
            var n = 0
            val r = object : Runnable {
                override fun run() { n = (n + 1) % 4; tv.text = "Thinking" + ".".repeat(n); ui.postDelayed(this, 380) }
            }
            dots = r; ui.postDelayed(r, 380); toBottom()
        }
    }

    /** The answer, typed out smoothly (about 90 letters a second, faster for very long ones), so it stays ahead of the voice and can be read as it appears. */
    fun answer(ctx: Context, text: String) {
        ui.post {
            if (!ensure(ctx)) return@post
            finishTyping(); stopDots()
            if (lastQ.isNotEmpty()) { turns.add(Pair(lastQ, text)); while (turns.size > 6) turns.removeAt(0) }
            val tv = thinkingTv ?: bubble(ctx, "", false)
            thinkingTv = null
            tv.setTextIsSelectable(true)
            tv.text = ""
            pendingFull = Pair(tv, text)
            val stepChars = maxOf(3, text.length / 700 + 1)
            var i = 0
            val step = object : Runnable {
                override fun run() {
                    i = minOf(text.length, i + stepChars)
                    tv.text = text.substring(0, i)
                    toBottom()
                    if (i < text.length) ui.postDelayed(this, 33) else { pendingFull = null; typing = null; touch() }
                }
            }
            typing = step
            ui.postDelayed(step, 120)
        }
    }

    /** Bigger / smaller panel. */
    private fun toggleSize(ctx: Context) {
        big = !big
        val lp = params ?: return
        lp.height = (ctx.resources.displayMetrics.heightPixels * (if (big) 0.94f else 0.80f)).toInt()
        try { wm?.updateViewLayout(root, lp) } catch (_: Throwable) {}
        toBottom(); touch()
    }

    /** What was said in this panel so far, as [[question, answer], ...] for the brain to build follow-up context. */
    fun turnsJson(): String {
        val a = JSONArray()
        synchronized(turns) { for ((q, t) in turns) a.put(JSONArray().put(q).put(t)) }
        return a.toString()
    }

    /** The list of saved chats. */
    fun history(ctx: Context) {
        ui.post {
            if (!ensure(ctx)) return@post
            finishTyping(); stopDots(); thinkingTv = null
            list?.removeAllViews()
            val items = try { JSONArray(Brain.qaList()) } catch (_: Throwable) { JSONArray() }
            val head = bubble(ctx, if (items.length() == 0) "No saved chats yet." else "Saved chats. Tap one to carry on from it.", false)
            head.setTextIsSelectable(false)
            val fmt = SimpleDateFormat("d MMM, HH:mm", Locale.getDefault())
            for (i in 0 until items.length()) {
                val o = items.getJSONObject(i)
                val q = o.optString("q"); val a = o.optString("a")
                val row = bubble(ctx, q + "\n" + fmt.format(Date(o.optLong("t") * 1000)), true)
                row.setTextIsSelectable(false)
                row.setOnClickListener { load(ctx, q, a) }
            }
            scroll?.post { scroll?.fullScroll(View.FOCUS_UP) }
            touch()
        }
    }

    /** Brings an old chat back into the panel; the next question continues from it. */
    fun load(ctx: Context, q: String, a: String) {
        ui.post {
            if (!ensure(ctx)) return@post
            finishTyping(); stopDots(); thinkingTv = null
            list?.removeAllViews()
            turns.clear(); turns.add(Pair(q, a)); lastQ = ""
            bubble(ctx, q, true); bubble(ctx, a, false)
            toBottom(); touch()
        }
    }

    fun isOpen() = root != null

    fun setVisible(v: Boolean) { ui.post { root?.visibility = if (v) View.VISIBLE else View.INVISIBLE } }

    /** Puts the panel above any overlay added after it (the curtain). */
    fun raise() {
        ui.post {
            val r = root ?: return@post; val lp = params ?: return@post
            try { wm?.removeView(r); wm?.addView(r, lp) } catch (_: Throwable) {}
        }
    }

    fun close(clear: Boolean = true) {
        ui.post {
            finishTyping(); stopDots(); thinkingTv = null
            ui.removeCallbacks(hideLater)
            val r = root
            if (clear) { turns.clear(); lastQ = "" }
            root = null; list = null; scroll = null; params = null
            if (r != null) r.animate().alpha(0f).translationY(dp(r.context, 40).toFloat()).setDuration(180)
                .withEndAction { try { wm?.removeView(r) } catch (_: Throwable) {} }.start()
        }
    }
}
