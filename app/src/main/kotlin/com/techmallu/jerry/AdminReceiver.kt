package com.techmallu.jerry

import android.app.admin.DeviceAdminReceiver
import android.content.Context
import android.content.Intent

/** Device-admin / Device Owner entry point. Owner status itself is granted over ADB (see provision_jerry.sh). */
class AdminReceiver : DeviceAdminReceiver() {
    override fun onEnabled(context: Context, intent: Intent) {
        Prefs.setFlag(context, "admin_enabled", true)
    }

    override fun onDisabled(context: Context, intent: Intent) {
        Prefs.setFlag(context, "admin_enabled", false)
    }

    override fun onPasswordFailed(context: Context, intent: Intent) {
        // Counts wrong unlock attempts so Jerry can mention them. (Intruder photo capture is not built.)
        val n = Prefs.long(context, "failed_unlocks", 0L) + 1
        Prefs.setLong(context, "failed_unlocks", n)
    }

    override fun onPasswordSucceeded(context: Context, intent: Intent) {
        val n = Prefs.long(context, "failed_unlocks", 0L)
        if (n > 0) {
            Prefs.setLong(context, "failed_unlocks", 0L)
            Speaker.speak(context, "Someone tried the wrong unlock code $n times before you got in.", "en")
        }
    }
}
