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
        if (Priv.hasRoot()) {
            val r = Priv.su("monkey -p $PKG -c android.intent.category.LAUNCHER 1")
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

    private class Row(val text: String, val b: IntArray)
    private fun rows(svc: JerryAccessibilityService): List<Row> {
        val out = ArrayList<Row>()
        try {
            val arr = org.json.JSONArray(svc.snapshot()?.json ?: return out)
            for (k in 0 until arr.length()) {
                val o = arr.getJSONObject(k); val b = o.optJSONArray("b") ?: continue
                val t = (o.optString("t") + " " + o.optString("d")).trim()
                if (t.isNotEmpty()) out.add(Row(t, intArrayOf(b.getInt(0), b.getInt(1), b.getInt(2), b.getInt(3))))
            }
        } catch (_: Throwable) {}
        return out
    }

    /**
     * Open Claude, open the chat called [chat], scroll to its end, find the last zip file shown there and press Download.
     * done(null) when the Download button was pressed, else a spoken reason. Written without Claude's screens in front of me:
     * every step tries a few names and says which step failed.
     */
    fun fetchZip(ctx: Context, chat: String, done: (String?) -> Unit) {
        val svc = JerryAccessibilityService.instance ?: return done("Turn on Jerry's accessibility service first.")
        if (!installed(ctx)) return done("The Claude app isn't installed on this phone.")
        if (!open(ctx)) return done("I couldn't open the Claude app.")
        val want = chat.lowercase().trim()
        fun tap(r: Row) = svc.tapRect(r.b)

        fun downloadIt() {
            svc.waitAndClick(listOf("Download", "Save", "Save to device"), setOf(PKG), false, 6000, 1500) { ok ->
                if (ok) ui.postDelayed({ done(null) }, 800) else done("I opened the zip but couldn't find its Download button.")
            }
        }
        // 4: from the end of the chat, look for a zip card; scroll back up a little at a time
        fun findZip(tries: Int) {
            val z = rows(svc).filter { it.text.contains(".zip", true) }.maxByOrNull { it.b[1] }
            if (z != null) { tap(z); ui.postDelayed({ downloadIt() }, 1500); return }
            if (tries >= 10) return done("I couldn't find a zip file in that chat.")
            svc.swipe("up"); ui.postDelayed({ findZip(tries + 1) }, 700)
        }
        // 3: go to the bottom of the chat (stop when the screen stops changing)
        fun toEnd(n: Int, last: Int) {
            val sig = rows(svc).joinToString("|") { it.text }.hashCode()
            if (n >= 25 || (n > 1 && sig == last)) { findZip(0); return }
            svc.swipe("down"); ui.postDelayed({ toEnd(n + 1, sig) }, 450)
        }
        // 2: pick the chat in the list
        fun pickChat(tries: Int) {
            val hit = rows(svc).firstOrNull { it.text.lowercase().contains(want) } ?: rows(svc).firstOrNull { it.text.lowercase().contains(want.substringBefore(' ')) && want.substringBefore(' ').length >= 4 }
            if (hit != null) { tap(hit); ui.postDelayed({ toEnd(0, 0) }, 2500); return }
            if (tries >= 4) return done("I couldn't find the chat $chat in Claude's list.")
            svc.swipe("down"); ui.postDelayed({ pickChat(tries + 1) }, 800)
        }
        // 1: open the chat list (menu / sidebar button)
        ui.postDelayed({
            val opened = svc.clickByLabel("Open navigation drawer") || svc.clickByLabel("Open sidebar") || svc.clickByLabel("Menu") ||
                svc.clickByLabel("Chats") || svc.clickByLabel("Navigation")
            if (!opened) svc.back()
            ui.postDelayed({ pickChat(0) }, 1500)
        }, 3000)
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
