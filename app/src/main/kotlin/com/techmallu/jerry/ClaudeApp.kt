package com.techmallu.jerry

import android.app.AlarmManager
import android.app.KeyguardManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.Handler
import android.os.Looper
import java.util.Calendar

/**
 * Works the Claude app through the accessibility service: types a message, presses Send, and when Claude says its usage limit
 * is reached, reads the time it comes back and sets an alarm that types "continue" then.
 */
object ClaudeApp {
    const val PKG = "com.anthropic.claude"
    const val ACTION_CONTINUE = "com.techmallu.jerry.CLAUDE_CONTINUE"
    private const val KEY_AT = "claude_continue_at"
    private val ui = Handler(Looper.getMainLooper())

    fun installed(ctx: Context) = ctx.packageManager.getLaunchIntentForPackage(PKG) != null

    fun open(ctx: Context): Boolean {
        val i = ctx.packageManager.getLaunchIntentForPackage(PKG) ?: return false
        try { ctx.startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)); return true } catch (_: Throwable) {}
        if (PrivilegedController.hasRoot()) {
            val r = PrivilegedController.su("monkey -p $PKG -c android.intent.category.LAUNCHER 1")
            return r != null && r.first == 0
        }
        return false
    }

    /** Opens Claude, types [text] into the message box and (when [send]) presses Send. done(message or null when fine). */
    fun type(ctx: Context, text: String, send: Boolean, done: (String?) -> Unit) {
        val svc = JerryAccessibilityService.instance ?: return done("Turn on Jerry's accessibility service first.")
        if (!installed(ctx)) return done("The Claude app isn't installed on this phone.")
        if (!open(ctx)) return done("I couldn't open the Claude app.")
        ui.postDelayed({
            svc.awaitEditable(9000) { has ->
                if (!has) return@awaitEditable done("I couldn't find Claude's message box.")
                if (!svc.typeText(text)) return@awaitEditable done("I couldn't type in Claude.")
                if (!send) return@awaitEditable done(null)
                ui.postDelayed({ pressSend(svc) { ok ->
                    if (!ok) done("I typed it but couldn't press Send.")
                    else { done(null); ui.postDelayed({ checkLimit(ctx, announce = true) }, 9000) }
                } }, 700)
            }
        }, 2500)
    }

    private fun pressSend(svc: JerryAccessibilityService, cb: (Boolean) -> Unit) {
        svc.waitAndClick(listOf("Send message", "Send"), setOf(PKG), true, 3500, 200) { ok ->
            if (ok) return@waitAndClick cb(true)
            val snap = try { svc.snapshot() } catch (_: Throwable) { null }
            val b = snap?.let { try { org.json.JSONArray(Brain.claudeSendBounds(it.json)) } catch (_: Throwable) { null } }
            if (b != null && b.length() == 4) cb(svc.tapRect(intArrayOf(b.getInt(0), b.getInt(1), b.getInt(2), b.getInt(3)))) else cb(false)
        }
    }

    /** Reads Claude's screen. When a limit message is shown, sets the alarm and (with [announce]) says so. Returns the seconds, or 0. */
    fun checkLimit(ctx: Context, announce: Boolean): Long {
        val svc = JerryAccessibilityService.instance ?: return 0
        val snap = try { svc.snapshot() } catch (_: Throwable) { null } ?: return 0
        if (snap.pkg != PKG) return 0
        val c = Calendar.getInstance()
        val secs = Brain.claudeLimitSeconds(snap.json, c.get(Calendar.HOUR_OF_DAY) * 3600 + c.get(Calendar.MINUTE) * 60 + c.get(Calendar.SECOND))
        if (secs <= 0) return 0
        schedule(ctx, secs)
        if (announce) say(ctx, "Claude's limit is reached. I'll type continue in ${human(secs)}.")
        return secs
    }

    fun human(secs: Long): String {
        val m = (secs + 59) / 60
        return if (m >= 60) "${m / 60} hours" + (if (m % 60 > 0) " ${m % 60} minutes" else "") else "$m minutes"
    }

    fun schedule(ctx: Context, secs: Long) {
        val at = System.currentTimeMillis() + secs * 1000
        Prefs.setStr(ctx, KEY_AT, at.toString())
        val am = ctx.getSystemService(Context.ALARM_SERVICE) as AlarmManager
        val pi = PendingIntent.getBroadcast(ctx, 7001, Intent(ctx, ClaudeContinueReceiver::class.java).setAction(ACTION_CONTINUE),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        // setAlarmClock is exact, survives Doze and needs no extra permission
        am.setAlarmClock(AlarmManager.AlarmClockInfo(at, pi), pi)
    }

    fun say(ctx: Context, text: String) {
        val s = JerryService.instance
        if (s != null) s.announce(text, "en") else Speaker.speak(ctx, text, "en")
    }

    fun onContinueTime(ctx: Context) {
        Prefs.setStr(ctx, KEY_AT, "")
        val locked = (ctx.getSystemService(Context.KEYGUARD_SERVICE) as KeyguardManager).isKeyguardLocked
        if (locked) { say(ctx, "Claude's limit is back. Unlock the phone and say type continue in Claude."); return }
        type(ctx, "continue", true) { err ->
            say(ctx, err ?: "Claude's limit was back, so I typed continue.")
        }
    }
}

class ClaudeContinueReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        if (intent.action == ClaudeApp.ACTION_CONTINUE) ClaudeApp.onContinueTime(ctx)
    }
}
