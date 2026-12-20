package com.techmallu.jerry

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.os.Build

/** A high-priority notification from Jerry's background jobs (job alerts, job hunt results). */
object Notice {
    fun show(ctx: Context, text: String) {
        try {
            val nm = ctx.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
            if (Build.VERSION.SDK_INT >= 26) nm.createNotificationChannel(NotificationChannel("jerry_alerts", "Jerry alerts", NotificationManager.IMPORTANCE_HIGH))
            val n = Notification.Builder(ctx, "jerry_alerts").setSmallIcon(android.R.drawable.ic_dialog_info)
                .setContentTitle("Jerry").setContentText(text).setStyle(Notification.BigTextStyle().bigText(text))
                .setContentIntent(PendingIntent.getActivity(ctx, 7003, Intent(ctx, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE))
                .setOnlyAlertOnce(false).build()
            nm.notify(7004, n)
        } catch (_: Throwable) {}
    }
}
