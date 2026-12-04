package com.techmallu.jerry

import android.app.AlarmManager
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.provider.AlarmClock
import androidx.core.app.NotificationCompat
import org.json.JSONArray
import org.json.JSONObject

/**
 * "Remind me to drink water at 3 pm / after 5 minutes". Scheduled with AlarmManager.setAlarmClock (exact, survives Doze, needs no
 * special permission). When it fires Jerry shows a loud notification and says "Reminder: drink water", then repeats the
 * announcement after 1 and 3 minutes until you tap Done. For a clock time a clock-app alarm labelled with the topic is set too
 * (switch it off in Jerry's settings if two sounds are too many).
 */
object TaskReminders {
    const val ACTION_FIRE = "com.techmallu.jerry.REMINDER_FIRE"
    const val ACTION_DONE = "com.techmallu.jerry.REMINDER_DONE"
    private const val KEY = "task_reminders"
    private const val SEQ = "task_reminder_seq"
    const val CHANNEL = "jerry_reminder"

    fun load(ctx: Context): JSONArray = try { JSONArray(Prefs.str(ctx, KEY, "[]")) } catch (_: Exception) { JSONArray() }
    private fun save(ctx: Context, a: JSONArray) = Prefs.setStr(ctx, KEY, a.toString())

    private fun pi(ctx: Context, id: Int, count: Int, text: String, ml: Boolean, flags: Int = PendingIntent.FLAG_UPDATE_CURRENT): PendingIntent? {
        val i = Intent(ctx, TaskReminderReceiver::class.java).setAction(ACTION_FIRE)
            .setData(Uri.parse("jerry-reminder://$id/$count"))
            .putExtra("id", id).putExtra("count", count).putExtra("text", text).putExtra("ml", ml)
        return PendingIntent.getBroadcast(ctx, id * 10 + count, i, flags or PendingIntent.FLAG_IMMUTABLE)
    }

    private fun arm(ctx: Context, at: Long, id: Int, count: Int, text: String, ml: Boolean) {
        val am = ctx.getSystemService(Context.ALARM_SERVICE) as AlarmManager
        val show = PendingIntent.getActivity(ctx, 77, Intent(ctx, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        am.setAlarmClock(AlarmManager.AlarmClockInfo(at, show), pi(ctx, id, count, text, ml)!!)
    }

    /** Remember it and set the alarm. Returns the id. */
    fun add(ctx: Context, text: String, at: Long, ml: Boolean, absolute: Boolean, h: Int, m: Int): Int {
        val id = (Prefs.str(ctx, SEQ, "100").toIntOrNull() ?: 100) + 1
        Prefs.setStr(ctx, SEQ, id.toString())
        val a = load(ctx)
        a.put(JSONObject().put("id", id).put("at", at).put("text", text).put("ml", ml))
        save(ctx, a)
        arm(ctx, at, id, 0, text, ml)
        if (absolute && Prefs.flag(ctx, Prefs.REM_CLOCK, true)) {
            try {
                val i = Intent(AlarmClock.ACTION_SET_ALARM).putExtra(AlarmClock.EXTRA_HOUR, h).putExtra(AlarmClock.EXTRA_MINUTES, m)
                    .putExtra(AlarmClock.EXTRA_MESSAGE, text).putExtra(AlarmClock.EXTRA_SKIP_UI, true).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                ctx.startActivity(i)
            } catch (_: Throwable) {}
        }
        return id
    }

    fun rescheduleAll(ctx: Context) {
        val a = load(ctx)
        val keep = JSONArray()
        val now = System.currentTimeMillis()
        for (i in 0 until a.length()) {
            val o = a.getJSONObject(i)
            val at = o.getLong("at")
            if (at > now) { keep.put(o); arm(ctx, at, o.getInt("id"), 0, o.getString("text"), o.optBoolean("ml")) }
            else if (now - at < 6 * 3600_000L) {          // missed while the phone was off: say it now
                fire(ctx, o.getInt("id"), 0, o.getString("text"), o.optBoolean("ml"))
            }
        }
        save(ctx, keep)
    }

    private fun cancelAlarm(ctx: Context, id: Int) {
        val am = ctx.getSystemService(Context.ALARM_SERVICE) as AlarmManager
        for (c in 0..2) pi(ctx, id, c, "", false, PendingIntent.FLAG_NO_CREATE)?.let { am.cancel(it); it.cancel() }
    }

    /** query "*" = all; otherwise any reminder whose words contain it. Returns how many were cancelled. */
    fun cancel(ctx: Context, query: String): Int {
        val a = load(ctx)
        val keep = JSONArray()
        var n = 0
        for (i in 0 until a.length()) {
            val o = a.getJSONObject(i)
            val hit = query == "*" || o.getString("text").lowercase().contains(query.lowercase()) ||
                query.lowercase().split(" ").filter { it.length > 2 }.any { o.getString("text").lowercase().contains(it) }
            if (hit) { cancelAlarm(ctx, o.getInt("id")); n++ } else keep.put(o)
        }
        save(ctx, keep)
        return n
    }

    fun describe(ctx: Context): String {
        val a = load(ctx)
        if (a.length() == 0) return "You have no reminders."
        val f = java.text.SimpleDateFormat("h:mm a", java.util.Locale.US)
        val d = java.text.SimpleDateFormat("EEEE", java.util.Locale.US)
        val today = java.text.SimpleDateFormat("yyyyMMdd", java.util.Locale.US)
        val parts = ArrayList<String>()
        for (i in 0 until a.length()) {
            val o = a.getJSONObject(i)
            val t = java.util.Date(o.getLong("at"))
            val day = if (today.format(t) == today.format(java.util.Date())) "" else " " + d.format(t)
            parts.add("${o.getString("text")} at ${f.format(t)}$day")
        }
        return "You have ${parts.size} reminder${if (parts.size == 1) "" else "s"}: " + parts.joinToString("; ") + "."
    }

    // ------------------------------------------------------------ firing
    fun fire(ctx: Context, id: Int, count: Int, text: String, ml: Boolean, pending: BroadcastReceiver.PendingResult? = null) {
        val nm = ctx.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        if (Build.VERSION.SDK_INT >= 26 && nm.getNotificationChannel(CHANNEL) == null) {
            val ch = NotificationChannel(CHANNEL, "Reminders", NotificationManager.IMPORTANCE_HIGH)
            ch.enableVibration(true)
            nm.createNotificationChannel(ch)
        }
        val done = PendingIntent.getBroadcast(ctx, id * 10 + 9,
            Intent(ctx, TaskReminderReceiver::class.java).setAction(ACTION_DONE).setData(Uri.parse("jerry-reminder-done://$id")).putExtra("id", id),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val open = PendingIntent.getActivity(ctx, 78, Intent(ctx, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        val n = NotificationCompat.Builder(ctx, CHANNEL).setSmallIcon(R.drawable.ic_stat_jerry)
            .setContentTitle(if (ml) "ഓർമ്മപ്പെടുത്തൽ" else "Reminder").setContentText(text)
            .setPriority(NotificationCompat.PRIORITY_MAX).setCategory(NotificationCompat.CATEGORY_ALARM)
            .setDefaults(NotificationCompat.DEFAULT_ALL).setAutoCancel(true).setContentIntent(open)
            .addAction(0, "Done", done).setDeleteIntent(done).build()
        nm.notify(5000 + id, n)
        if (count == 0) {                                      // first time: it is no longer "waiting"
            val a = load(ctx); val keep = JSONArray()
            for (i in 0 until a.length()) if (a.getJSONObject(i).getInt("id") != id) keep.put(a.getJSONObject(i))
            save(ctx, keep)
        }
        val finish = { try { pending?.finish() } catch (_: Throwable) {} }
        Handler(Looper.getMainLooper()).postDelayed({ finish() }, 12_000)
        Speaker.speak(ctx.applicationContext, if (ml) "ഓർമ്മപ്പെടുത്തൽ: $text" else "Reminder: $text", if (ml) "ml" else "en") { finish() }
        if (count < 2) arm(ctx, System.currentTimeMillis() + if (count == 0) 60_000L else 120_000L, id, count + 1, text, ml)
    }

    fun done(ctx: Context, id: Int) {
        cancelAlarm(ctx, id)
        (ctx.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager).cancel(5000 + id)
    }
}

class TaskReminderReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        val id = intent.getIntExtra("id", 0)
        when (intent.action) {
            TaskReminders.ACTION_FIRE -> {
                val p = goAsync()
                TaskReminders.fire(ctx, id, intent.getIntExtra("count", 0), intent.getStringExtra("text") ?: "", intent.getBooleanExtra("ml", false), p)
            }
            TaskReminders.ACTION_DONE -> TaskReminders.done(ctx, id)
        }
    }
}
