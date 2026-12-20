package com.techmallu.jerry

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.SystemClock
import android.provider.Settings

/**
 * Payment pause: Google Pay and many bank apps refuse to run while an accessibility service is on (that is how screen-reading
 * malware steals payment details). When one of the chosen apps comes to the front, Jerry switches its own screen access off and
 * leaves a notification button; "screen access on" (voice) or that button switches it back on. Switching back on needs the one-time
 * permission WRITE_SECURE_SETTINGS (granted from a computer with adb); without it the button opens Android's accessibility settings.
 */
object PaymentPause {
    const val DEFAULT = "com.google.android.apps.nbu.paisa.user,com.phonepe.app,net.one97.paytm,in.org.npci.upiapp," +
        "com.sbi.lotusintouch,com.sbi.SBIFreedomPlus,com.snapwork.hdfc,com.csam.icici.bank.imobile,com.upi.axispay,com.msf.kbank.mobile"
    const val ADB = "adb shell pm grant com.techmallu.jerry android.permission.WRITE_SECURE_SETTINGS"
    const val ACTION_ON = "com.techmallu.jerry.SCREEN_ACCESS_ON"
    private const val NOTE_ID = 7005
    @Volatile private var graceUntil = 0L

    fun apps(ctx: Context): Set<String> =
        Prefs.str(ctx, Prefs.PAY_APPS, "").ifBlank { DEFAULT }.split(",", " ", "\n", ";").map { it.trim() }.filter { it.isNotEmpty() }.toSet()

    fun hasSecure(ctx: Context): Boolean = ctx.checkSelfPermission("android.permission.WRITE_SECURE_SETTINGS") == PackageManager.PERMISSION_GRANTED

    private fun component(ctx: Context) = ComponentName(ctx, JerryAccessibilityService::class.java).flattenToString()

    /** Switch Jerry's screen access back on. False when the one-time permission is missing. */
    fun enable(ctx: Context): Boolean {
        if (!hasSecure(ctx)) return false
        return try {
            val cr = ctx.contentResolver
            val cur = Settings.Secure.getString(cr, "enabled_accessibility_services") ?: ""
            val list = cur.split(":").filter { it.isNotBlank() }
            val me = component(ctx)
            if (list.none { it.equals(me, true) }) Settings.Secure.putString(cr, "enabled_accessibility_services", (list + me).joinToString(":"))
            Settings.Secure.putInt(cr, "accessibility_enabled", 1)
            true
        } catch (_: Throwable) { false }
    }

    /** Called from the accessibility service for every window change. */
    fun onWindow(svc: JerryAccessibilityService, pkg: String) {
        if (pkg.isEmpty() || pkg == svc.packageName) return
        if (!Prefs.flag(svc, Prefs.PAY_PAUSE, false)) return
        if (SystemClock.uptimeMillis() < graceUntil) return       // just switched on by hand: leave it alone for a moment
        if (pkg !in apps(svc)) return
        notifyOff(svc, pkg)
        try { svc.disableSelf() } catch (_: Throwable) {}
    }

    fun connected(ctx: Context) {
        graceUntil = SystemClock.uptimeMillis() + 20_000
        try { (ctx.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager).cancel(NOTE_ID) } catch (_: Throwable) {}
    }

    private fun notifyOff(ctx: Context, pkg: String) {
        try {
            val nm = ctx.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
            if (Build.VERSION.SDK_INT >= 26) nm.createNotificationChannel(NotificationChannel("jerry_pay", "Payment pause", NotificationManager.IMPORTANCE_HIGH))
            val on = PendingIntent.getBroadcast(ctx, 7006, Intent(ctx, AccessOnReceiver::class.java).setAction(ACTION_ON), PendingIntent.FLAG_IMMUTABLE)
            val b = Notification.Builder(ctx, "jerry_pay").setSmallIcon(android.R.drawable.ic_lock_idle_lock)
                .setContentTitle("Jerry's screen access is off")
                .setContentText("Paused for the payment app. Tap when you are done.")
                .setContentIntent(on).setAutoCancel(false).setOngoing(true)
                .addAction(Notification.Action.Builder(null, "Turn screen access on", on).build())
            nm.notify(NOTE_ID, b.build())
        } catch (_: Throwable) {}
    }
}

class AccessOnReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, i: Intent?) {
        if (!PaymentPause.enable(ctx)) {
            ctx.startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        }
    }
}
