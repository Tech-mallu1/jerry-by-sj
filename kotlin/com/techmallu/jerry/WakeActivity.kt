package com.techmallu.jerry

import android.app.Activity
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.graphics.Color
import android.os.Build
import android.os.Bundle
import android.view.Gravity
import android.view.WindowManager
import android.widget.LinearLayout
import android.widget.TextView
import java.util.Calendar

/** Full-screen "wake up" card shown over the lock screen while the alarm rings. */
class WakeActivity : Activity() {

    companion object {
        const val ACTION_CLOSE = "com.techmallu.jerry.WAKE_CLOSE"
    }

    private val closer = object : BroadcastReceiver() {
        override fun onReceive(c: Context?, i: Intent?) { finish() }
    }

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    @Suppress("DEPRECATION")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (Build.VERSION.SDK_INT >= 27) {
            setShowWhenLocked(true); setTurnScreenOn(true)
        }
        window.addFlags(
            WindowManager.LayoutParams.FLAG_SHOW_WHEN_LOCKED or WindowManager.LayoutParams.FLAG_TURN_SCREEN_ON or
                WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON or WindowManager.LayoutParams.FLAG_DISMISS_KEYGUARD
        )
        val c = Calendar.getInstance()
        val col = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            setBackgroundColor(Color.parseColor("#0B1020"))
            setPadding(dp(24), dp(24), dp(24), dp(24))
        }
        col.addView(label("Jerry", 18f, "#7DD3FC"))
        col.addView(label(JerryAlarms.fmt(c.get(Calendar.HOUR_OF_DAY), c.get(Calendar.MINUTE)), 54f, "#FFFFFF"))
        col.addView(label("Wake up!  I'll tell you the weather and your messages.", 16f, "#B6C2D9").apply {
            setPadding(0, dp(10), 0, dp(36))
        })
        col.addView(button("Dismiss", "#22C55E") { send(WakeService.ACTION_DISMISS); finish() })
        col.addView(button("Snooze 10 min", "#334155") { send(WakeService.ACTION_SNOOZE); finish() })
        setContentView(col)
        val f = IntentFilter(ACTION_CLOSE)
        if (Build.VERSION.SDK_INT >= 33) registerReceiver(closer, f, Context.RECEIVER_NOT_EXPORTED)
        else registerReceiver(closer, f)
    }

    private fun send(action: String) {
        startService(Intent(this, WakeService::class.java).setAction(action))
    }

    private fun label(s: String, size: Float, color: String) = TextView(this).apply {
        text = s; textSize = size; gravity = Gravity.CENTER; setTextColor(Color.parseColor(color))
    }

    private fun button(s: String, bg: String, onClick: () -> Unit) = TextView(this).apply {
        text = s; textSize = 20f; gravity = Gravity.CENTER; setTextColor(Color.WHITE)
        setBackgroundColor(Color.parseColor(bg))
        setPadding(dp(20), dp(18), dp(20), dp(18))
        setOnClickListener { onClick() }
        layoutParams = LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT)
            .apply { topMargin = dp(14) }
    }

    override fun onDestroy() {
        try { unregisterReceiver(closer) } catch (_: Exception) {}
        super.onDestroy()
    }
}
