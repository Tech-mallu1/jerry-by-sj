package com.techmallu.jerry

import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.BatteryManager
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.Worker
import androidx.work.WorkerParameters
import java.util.concurrent.TimeUnit

/** "Charge your phone" below 20 % and "drink water" every 4 hours. */
object Reminders {
    private const val CH = "jerry_reminders"
    private const val LAST_BATT = "batt_last"
    private const val LAST_WATER = "water_last"
    private const val BATT_GAP = 30 * 60_000L
    private const val WATER_GAP = 4 * 60 * 60_000L

    private fun name(ctx: Context) = Prefs.str(ctx, "user_name", "Sai").ifBlank { "Sai" }

    fun check(ctx: Context) {
        val now = System.currentTimeMillis()
        if (Prefs.flag(ctx, Prefs.REM_BATTERY, true)) checkBattery(ctx, now)
        if (Prefs.flag(ctx, Prefs.REM_WATER, true)) checkWater(ctx, now)
    }

    private fun checkBattery(ctx: Context, now: Long) {
        val i = ctx.registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED)) ?: return
        val level = i.getIntExtra(BatteryManager.EXTRA_LEVEL, -1)
        val scale = i.getIntExtra(BatteryManager.EXTRA_SCALE, 100)
        val status = i.getIntExtra(BatteryManager.EXTRA_STATUS, -1)
        val charging = status == BatteryManager.BATTERY_STATUS_CHARGING || status == BatteryManager.BATTERY_STATUS_FULL
        if (level < 0 || scale <= 0) return
        val pct = level * 100 / scale
        if (charging || pct >= 20) { Prefs.setLong(ctx, LAST_BATT, 0L); return }
        if (now - Prefs.long(ctx, LAST_BATT, 0L) < BATT_GAP) return
        Prefs.setLong(ctx, LAST_BATT, now)
        val n = name(ctx)
        val lang = Announcer.pickLang(ctx)
        val en = "$n, the battery is at $pct percent. Please charge your phone."
        val ml = "$n, ബാറ്ററി $pct ശതമാനമായി. ഫോൺ ചാർജ് ചെയ്യൂ."
        post(ctx, 7001, "Battery low", if (lang == "ml") ml else en)
        Announcer.say(ctx, if (lang == "ml") ml else en, lang)
    }

    private fun checkWater(ctx: Context, now: Long) {
        if (Announcer.quietNow(ctx)) return          // keep the timer where it is, remind after quiet hours
        val last = Prefs.long(ctx, LAST_WATER, 0L)
        if (last == 0L) { Prefs.setLong(ctx, LAST_WATER, now); return }
        if (now - last < WATER_GAP) return
        Prefs.setLong(ctx, LAST_WATER, now)
        val n = name(ctx)
        val lang = Announcer.pickLang(ctx)
        val en = "$n, time to drink some water."
        val ml = "$n, കുറച്ച് വെള്ളം കുടിക്കൂ."
        post(ctx, 7002, "Drink water", if (lang == "ml") ml else en)
        Announcer.say(ctx, if (lang == "ml") ml else en, lang)
    }

    private fun post(ctx: Context, id: Int, title: String, body: String) {
        try {
            val nm = ctx.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
            if (Build.VERSION.SDK_INT >= 26 && nm.getNotificationChannel(CH) == null) {
                nm.createNotificationChannel(NotificationChannel(CH, "Jerry reminders", NotificationManager.IMPORTANCE_DEFAULT))
            }
            val n = NotificationCompat.Builder(ctx, CH)
                .setSmallIcon(android.R.drawable.ic_dialog_info)
                .setContentTitle(title).setContentText(body)
                .setAutoCancel(true).build()
            nm.notify(id, n)
        } catch (_: Throwable) {}      // no notification permission: the spoken reminder still happens
    }
}

class ReminderWorker(ctx: Context, p: WorkerParameters) : Worker(ctx, p) {
    override fun doWork(): Result {
        try { Reminders.check(applicationContext) } catch (_: Throwable) {}
        return Result.success()
    }
}

/** Battery-low broadcast (the system sends it at about 15 %) triggers a check straight away. */
class BatteryLowReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        try { Reminders.check(ctx) } catch (_: Throwable) {}
    }
}

object ReminderScheduler {
    private const val NAME = "jerry_reminders"

    fun apply(ctx: Context) {
        val wm = WorkManager.getInstance(ctx)
        if (Prefs.flag(ctx, Prefs.REM_BATTERY, true) || Prefs.flag(ctx, Prefs.REM_WATER, true)) {
            val req = PeriodicWorkRequestBuilder<ReminderWorker>(15, TimeUnit.MINUTES).build()
            wm.enqueueUniquePeriodicWork(NAME, ExistingPeriodicWorkPolicy.KEEP, req)
        } else {
            wm.cancelUniqueWork(NAME)
        }
    }
}
