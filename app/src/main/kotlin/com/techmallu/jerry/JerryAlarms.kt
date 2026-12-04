package com.techmallu.jerry

import android.app.AlarmManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import androidx.core.content.ContextCompat
import org.json.JSONArray
import org.json.JSONObject
import java.util.Calendar

/**
 * Jerry's own alarms and timers. They use AlarmManager.setAlarmClock, which is exact, survives
 * Doze and needs no special permission. When one fires, [WakeService] rings, then greets you
 * and reads the weather, messages and notifications.
 */
object JerryAlarms {
    const val ACTION_FIRE = "com.techmallu.jerry.ALARM_FIRE"
    private const val KEY = "alarms_json"
    private const val SEQ = "alarm_seq"
    private const val SNOOZE_ID = 9000
    private const val TIMER_ID = 9001

    class Alarm(val id: Int, val hour: Int, val minute: Int, val repeat: Boolean, val label: String)

    private fun load(ctx: Context): MutableList<Alarm> {
        val out = ArrayList<Alarm>()
        try {
            val arr = JSONArray(Prefs.str(ctx, KEY, "[]"))
            for (i in 0 until arr.length()) {
                val o = arr.getJSONObject(i)
                out.add(Alarm(o.getInt("id"), o.getInt("h"), o.getInt("m"), o.optBoolean("r"), o.optString("l")))
            }
        } catch (_: Exception) {}
        return out
    }

    private fun save(ctx: Context, list: List<Alarm>) {
        val arr = JSONArray()
        for (a in list) {
            arr.put(JSONObject().put("id", a.id).put("h", a.hour).put("m", a.minute).put("r", a.repeat).put("l", a.label))
        }
        Prefs.setStr(ctx, KEY, arr.toString())
    }

    fun list(ctx: Context): List<Alarm> = load(ctx).sortedWith(compareBy({ it.hour }, { it.minute }))

    fun fmt(h: Int, m: Int): String {
        val h12 = if (h % 12 == 0) 12 else h % 12
        return String.format("%d:%02d %s", h12, m, if (h < 12) "AM" else "PM")
    }

    private fun am(ctx: Context) = ctx.getSystemService(Context.ALARM_SERVICE) as AlarmManager

    private fun firePi(ctx: Context, id: Int, kind: String): PendingIntent {
        val i = Intent(ctx, AlarmReceiver::class.java).setAction(ACTION_FIRE)
            .putExtra("id", id).putExtra("kind", kind)
        return PendingIntent.getBroadcast(ctx, id, i, PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
    }

    private fun showPi(ctx: Context): PendingIntent =
        PendingIntent.getActivity(ctx, 77, Intent(ctx, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)

    private fun nextTrigger(h: Int, m: Int): Long {
        val c = Calendar.getInstance().apply {
            set(Calendar.HOUR_OF_DAY, h); set(Calendar.MINUTE, m); set(Calendar.SECOND, 0); set(Calendar.MILLISECOND, 0)
        }
        if (c.timeInMillis <= System.currentTimeMillis() + 1000) c.add(Calendar.DAY_OF_YEAR, 1)
        return c.timeInMillis
    }

    private fun schedule(ctx: Context, id: Int, kind: String, at: Long) {
        am(ctx).setAlarmClock(AlarmManager.AlarmClockInfo(at, showPi(ctx)), firePi(ctx, id, kind))
    }

    fun add(ctx: Context, hour: Int, minute: Int, repeat: Boolean, label: String): Boolean = try {
        val list = load(ctx)
        // same time already set: don't duplicate
        list.removeAll { it.hour == hour && it.minute == minute }
        val id = Prefs.long(ctx, SEQ, 100).toInt() + 1
        Prefs.setLong(ctx, SEQ, id.toLong())
        list.add(Alarm(id, hour, minute, repeat, label))
        save(ctx, list)
        schedule(ctx, id, "alarm", nextTrigger(hour, minute))
        true
    } catch (_: Exception) { false }

    fun addTimer(ctx: Context, seconds: Int): Boolean = try {
        schedule(ctx, TIMER_ID, "timer", System.currentTimeMillis() + seconds * 1000L)
        true
    } catch (_: Exception) { false }

    fun snooze(ctx: Context, minutes: Int) {
        try { schedule(ctx, SNOOZE_ID, "alarm", System.currentTimeMillis() + minutes * 60_000L) } catch (_: Exception) {}
    }

    fun clearAll(ctx: Context): Boolean = try {
        for (a in load(ctx)) am(ctx).cancel(firePi(ctx, a.id, "alarm"))
        am(ctx).cancel(firePi(ctx, SNOOZE_ID, "alarm"))
        save(ctx, emptyList())
        true
    } catch (_: Exception) { false }

    fun remove(ctx: Context, id: Int) {
        val list = load(ctx)
        list.firstOrNull { it.id == id }?.let { am(ctx).cancel(firePi(ctx, it.id, "alarm")) }
        list.removeAll { it.id == id }
        save(ctx, list)
    }

    /** Re-arm everything (after a reboot or app update). */
    fun rescheduleAll(ctx: Context) {
        for (a in load(ctx)) {
            try { schedule(ctx, a.id, "alarm", nextTrigger(a.hour, a.minute)) } catch (_: Exception) {}
        }
    }

    /** Called by [AlarmReceiver] when an alarm fires. */
    fun fired(ctx: Context, id: Int, kind: String) {
        if (kind == "alarm" && id < SNOOZE_ID) {
            val list = load(ctx)
            val a = list.firstOrNull { it.id == id }
            if (a != null) {
                if (a.repeat) schedule(ctx, a.id, "alarm", nextTrigger(a.hour, a.minute))
                else { list.remove(a); save(ctx, list) }
            }
        }
        JerryService.instance?.stopSelf()     // free the mic and the speech engine
        ContextCompat.startForegroundService(
            ctx, Intent(ctx, WakeService::class.java).setAction(WakeService.ACTION_START).putExtra("kind", kind)
        )
    }

    fun describe(ctx: Context, lang: String): String {
        val l = list(ctx)
        if (l.isEmpty()) return if (lang == "ml") "അലാറങ്ങളൊന്നും സെറ്റ് ചെയ്തിട്ടില്ല." else "You have no alarms set."
        val times = l.joinToString(", ") { fmt(it.hour, it.minute) + if (it.repeat) (if (lang == "ml") " ദിവസവും" else " daily") else "" }
        return if (lang == "ml") "അലാറങ്ങൾ: $times." else "Your alarms are at $times."
    }
}

class AlarmReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        if (intent.action != JerryAlarms.ACTION_FIRE) return
        JerryAlarms.fired(ctx, intent.getIntExtra("id", 0), intent.getStringExtra("kind") ?: "alarm")
    }
}

class BootReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        val a = intent.action
        if (a == Intent.ACTION_BOOT_COMPLETED || a == Intent.ACTION_MY_PACKAGE_REPLACED ||
            a == "android.intent.action.QUICKBOOT_POWERON"
        ) {
            JerryAlarms.rescheduleAll(ctx)
            TaskReminders.rescheduleAll(ctx)
            WeatherScheduler.apply(ctx)
            ReminderScheduler.apply(ctx)
            UpdateScheduler.apply(ctx)
            BusWatch.apply(ctx)
            CallRelay.rescheduleAll(ctx)
            WakeWord.apply(ctx)
            if (a == Intent.ACTION_MY_PACKAGE_REPLACED) Speaker.speak(ctx, "Jerry is updated to version " + AutoUpdate.installedName(ctx) + ".", "en")
        }
    }
}
