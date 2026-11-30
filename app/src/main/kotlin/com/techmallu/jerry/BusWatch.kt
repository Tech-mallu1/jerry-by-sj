package com.techmallu.jerry

import android.app.AlarmManager
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import androidx.core.content.ContextCompat
import org.json.JSONArray
import java.util.Calendar

/**
 * Morning bus watcher for your mother's KSRTC bus. Between the start and end time (default 6:30 to 7:30), every
 * interval (default 10 minutes) Jerry opens Chalo, taps through your saved route words, reads the live status off
 * the screen, shows it in a notification and in the app, and phones your mother to say it.
 *
 * What Jerry reads depends on Chalo's screen. Taps come from "Chalo taps" in the app card (for example the saved
 * route name), and the reading looks for "n min", "arriving", "next stop". If Chalo words things differently the
 * phone notification will show the raw lines so we can tune it.
 */
object BusWatch {
    const val ACTION = "com.techmallu.jerry.BUS_TICK"
    const val ON = "bus_on"
    const val NAME = "bus_name"
    const val PHONE = "bus_phone"
    const val TAPS = "bus_taps"
    const val PKG = "bus_pkg"
    const val START = "bus_start"
    const val END = "bus_end"
    const val EVERY = "bus_every"
    const val CALL = "bus_call"
    const val LANG = "bus_lang"
    const val LAST = "bus_last"
    const val FROM = "bus_from"
    const val TO = "bus_to"

    class Info(val etaMin: Int?, val stop: String, val status: String, val raw: List<String>, val bus: String = "")

    private fun hm(s: String, defH: Int, defM: Int): Pair<Int, Int> = try {
        val p = s.trim().split(":"); Pair(p[0].toInt().coerceIn(0, 23), p[1].toInt().coerceIn(0, 59))
    } catch (_: Throwable) { Pair(defH, defM) }

    private fun at(base: Calendar, h: Int, m: Int, plusDays: Int = 0): Long = (base.clone() as Calendar).apply {
        set(Calendar.HOUR_OF_DAY, h); set(Calendar.MINUTE, m); set(Calendar.SECOND, 0); set(Calendar.MILLISECOND, 0)
        add(Calendar.DAY_OF_YEAR, plusDays)
    }.timeInMillis

    /** The next moment a check is due (strictly after [now]). */
    fun nextTick(ctx: Context, now: Long = System.currentTimeMillis()): Long {
        val (sh, sm) = hm(Prefs.str(ctx, START, "06:30"), 6, 30)
        val (eh, em) = hm(Prefs.str(ctx, END, "07:30"), 7, 30)
        val every = (Prefs.str(ctx, EVERY, "10").toIntOrNull() ?: 10).coerceIn(2, 60) * 60_000L
        val c = Calendar.getInstance().apply { timeInMillis = now }
        val start = at(c, sh, sm); val end = at(c, eh, em)
        if (now < start) return start
        val k = (now + 1000 - start) / every + 1
        val t = start + k * every
        return if (t <= end) t else at(c, sh, sm, 1)
    }

    private fun pi(ctx: Context) = PendingIntent.getBroadcast(ctx, 7001, Intent(ctx, BusReceiver::class.java).setAction(ACTION),
        PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)

    fun apply(ctx: Context) {
        val am = ctx.getSystemService(Context.ALARM_SERVICE) as AlarmManager
        if (!Prefs.flag(ctx, ON, false)) { am.cancel(pi(ctx)); return }
        val t = nextTick(ctx)
        val show = PendingIntent.getActivity(ctx, 7002, Intent(ctx, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        am.setAlarmClock(AlarmManager.AlarmClockInfo(t, show), pi(ctx))
    }

    fun last(ctx: Context): String = Prefs.str(ctx, LAST, "No check yet.")

    /** Reads Chalo's route screen: "Boarding stop", the stop name, a bus number like RPC752 and "In 49 min". */
    fun parse(lines: List<String>): Info {
        val inMin = Regex("(?i)^\\s*in\\s+(\\d{1,3})\\s*min")
        val board = lines.indexOfFirst { it.trim().equals("Boarding stop", true) }
        var eta: Int? = null; var stop = ""; var bus = ""; var other = false
        if (board >= 0) {
            val stopName = lines.getOrNull(board + 1)?.trim().orEmpty()
            val j = (board + 1 until lines.size).firstOrNull { inMin.containsMatchIn(lines[it]) && it - board <= 8 }
            if (j != null) {
                eta = inMin.find(lines[j])!!.groupValues[1].toInt(); stop = stopName
                bus = lines.subList(board + 1, j).firstOrNull { Regex("^[A-Z]{2,4}\\s?\\d{1,5}$").matches(it.trim()) }?.trim().orEmpty()
            }
        }
        if (eta == null) {                                   // boarding stop not on screen: use the first "In n min" and its stop
            val j = lines.indexOfFirst { inMin.containsMatchIn(it) }
            if (j >= 0) {
                eta = inMin.find(lines[j])!!.groupValues[1].toInt(); other = true
                stop = lines.subList(0, j).lastOrNull { Regex("^[A-Za-z][A-Za-z .'-]{2,40}$").matches(it.trim()) && !it.contains("Report", true) && !it.contains("RPC") }?.trim().orEmpty()
                bus = lines.subList(0, j).lastOrNull { Regex("^[A-Z]{2,4}\\s?\\d{1,5}$").matches(it.trim()) }?.trim().orEmpty()
            }
        }
        val status = when {
            lines.any { Regex("(?i)\\b(arriving now|arriving|due)\\b").containsMatchIn(it) } -> "arriving"
            eta != null -> if (other) "eta_other" else "eta"
            lines.any { Regex("(?i)(no live|not available|scheduled only|not started|no trip|no direct buses)").containsMatchIn(it) } -> "nolive"
            else -> "unknown"
        }
        return Info(eta, stop, status, lines, bus)
    }

    fun message(ctx: Context, i: Info): String? {
        val ml = Prefs.str(ctx, LANG, "ml") == "ml"
        val from = Prefs.str(ctx, FROM, "Pazhakutty"); val to = Prefs.str(ctx, TO, "Vithura")
        return when {
            i.status == "arriving" -> if (ml) "ഹലോ, ഞാൻ ജെറിയാണ്. ബസ് ഇപ്പോൾ എത്താറായി." else "Hello, this is Jerry. The bus is arriving now."
            i.etaMin != null -> {
                val no = if (i.bus.isNotBlank()) " " + i.bus.replace(Regex("(\\d)"), " $1").trim() else ""
                if (i.status == "eta_other" && i.stop.isNotBlank()) {
                    if (ml) "ഹലോ, ഞാൻ ജെറിയാണ്. ബസ്$no ${i.stop} സ്റ്റോപ്പിൽ ഏകദേശം ${i.etaMin} മിനിറ്റിൽ എത്തും." else
                        "Hello, this is Jerry. The bus$no reaches ${i.stop} in about ${i.etaMin} minutes."
                } else if (ml) "ഹലോ, ഞാൻ ജെറിയാണ്. $from ബസ്$no ഏകദേശം ${i.etaMin} മിനിറ്റിൽ എത്തും." else
                    "Hello, this is Jerry. The $from bus$no to $to will arrive in about ${i.etaMin} minutes."
            }
            else -> null          // nothing readable or no live data: don't phone her with nothing to say
        }
    }

    fun show(ctx: Context, text: String) {
        Prefs.setStr(ctx, LAST, java.text.SimpleDateFormat("HH:mm", java.util.Locale.US).format(java.util.Date()) + "  " + text)
        try {
            val nm = ctx.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
            if (Build.VERSION.SDK_INT >= 26) nm.createNotificationChannel(NotificationChannel("bus", "Mom's bus", NotificationManager.IMPORTANCE_HIGH))
            val n = Notification.Builder(ctx, "bus").setSmallIcon(android.R.drawable.ic_dialog_info)
                .setContentTitle("Mom's bus").setContentText(text).setStyle(Notification.BigTextStyle().bigText(text))
                .setContentIntent(PendingIntent.getActivity(ctx, 7003, Intent(ctx, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE))
                .setOnlyAlertOnce(false).build()
            nm.notify(7004, n)
        } catch (_: Throwable) {}
    }

    /** One check, started from the alarm or from "track mom's bus now". */
    fun tickNow(ctx: Context) {
        try { ContextCompat.startForegroundService(ctx, Intent(ctx, BusService::class.java)) } catch (_: Throwable) { show(ctx, "Android blocked the background start. Open Jerry once and try again.") }
    }
}

class BusReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        if (!Prefs.flag(ctx, BusWatch.ON, false)) return
        BusWatch.tickNow(ctx)
        BusWatch.apply(ctx)                      // schedule the next one
    }
}

class BusService : Service() {
    private val main = Handler(Looper.getMainLooper())
    override fun onBind(i: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val nm = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        if (Build.VERSION.SDK_INT >= 26) nm.createNotificationChannel(NotificationChannel("busrun", "Bus check", NotificationManager.IMPORTANCE_LOW))
        val n = Notification.Builder(this, "busrun").setSmallIcon(android.R.drawable.ic_dialog_info).setContentTitle("Checking mom's bus").build()
        if (Build.VERSION.SDK_INT >= 29) startForeground(7005, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC) else startForeground(7005, n)
        Thread { run() }.start()
        main.postDelayed({ finish() }, 90_000)          // never hang around
        return START_NOT_STICKY
    }

    private fun finish() { try { stopForeground(true) } catch (_: Throwable) {}; stopSelf() }

    @Suppress("DEPRECATION")
    private fun run() {
        val ctx = applicationContext
        try {
            val pm = getSystemService(Context.POWER_SERVICE) as android.os.PowerManager
            pm.newWakeLock(android.os.PowerManager.SCREEN_BRIGHT_WAKE_LOCK or android.os.PowerManager.ACQUIRE_CAUSES_WAKEUP, "jerry:bus").acquire(90_000)
            if (Priv.hasRoot()) Priv.su("wm dismiss-keyguard")
            Thread.sleep(1200)
        } catch (_: Throwable) {}
        val pkg = Prefs.str(ctx, BusWatch.PKG, "app.zophop").ifBlank { "app.zophop" }
        val svc = JerryAccessibilityService.instance
        main.post {
            if (svc == null) { BusWatch.show(ctx, "Turn on Jerry in Accessibility settings so I can read Chalo."); finish(); return@post }
            if (!Actions.openApp(ctx, pkg)) { BusWatch.show(ctx, "I couldn't open Chalo ($pkg)."); finish(); return@post }
            val taps = Prefs.str(ctx, BusWatch.TAPS, "").ifBlank { "?Close,?Cancel,Vithura Jersey Farm,View details" }.split(",").map { it.trim() }.filter { it.isNotEmpty() }
            fun step(i: Int) {
                if (i >= taps.size) { main.postDelayed({ read(ctx, svc) }, 5_000); return }
                val opt = taps[i].startsWith("?")                       // "?Close" = tap it only if it is there
                svc.waitAndClick(listOf(taps[i].removePrefix("?")), setOf(pkg), false, if (opt) 2_500 else 9_000, if (i == 0) 4_000 else 1_500) { step(i + 1) }
            }
            step(0)
        }
    }

    private fun read(ctx: Context, svc: JerryAccessibilityService) {
        val lines = ArrayList<String>()
        try {
            val arr = JSONArray(svc.snapshot()?.json ?: "[]")
            for (k in 0 until arr.length()) {
                val o = arr.getJSONObject(k)
                for (key in listOf("t", "d")) { val s = o.optString(key).trim(); if (s.isNotEmpty() && s !in lines) lines.add(s) }
            }
        } catch (_: Throwable) {}
        val info = BusWatch.parse(lines)
        val msg = BusWatch.message(ctx, info)
        val shown = when {
            msg != null -> msg.removePrefix("ഹലോ, ഞാൻ ജെറിയാണ്. ").removePrefix("Hello, this is Jerry. ")
            info.status == "nolive" -> "Chalo shows no live location for this bus right now."
            else -> "I couldn't read the bus status. Screen text: " + lines.filter { it.length in 3..60 }.take(12).joinToString(" | ")
        }
        BusWatch.show(ctx, shown)
        val phone = Prefs.str(ctx, BusWatch.PHONE, "")
        if (msg != null && phone.isNotBlank() && Prefs.flag(ctx, BusWatch.CALL, true)) {
            ContextCompat.startForegroundService(ctx, Intent(ctx, CallRelayService::class.java)
                .putExtra("name", Prefs.str(ctx, BusWatch.NAME, "Amma")).putExtra("phone", phone).putExtra("msg", msg)
                .putExtra("mode", "inform").putExtra("lang", if (Prefs.str(ctx, BusWatch.LANG, "ml") == "ml") "ml" else "en"))
        }
        svc.home()
        finish()
    }
}
