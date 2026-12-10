package com.techmallu.jerry

import android.app.Application

class JerryApp : Application() {
    override fun onCreate() {
        super.onCreate()
        Brain.app = this
        // If the process died while the mic-silencer was active, put the volumes back.
        BeepGuard.restoreIfLeftMuted(this)
        Speaker.init(this)
        // Start Python off the main thread so the app opens instantly.
        Thread { try { Brain.warmUp() } catch (_: Throwable) {} }.start()
        WeatherScheduler.apply(this)
        ReminderScheduler.apply(this)
        UpdateScheduler.apply(this)
        JobWatchScheduler.apply(this)
        JobHuntScheduler.apply(this)
        CardBackupScheduler.apply(this)
        CallRelay.registerUnlock(this)
        // the removed Thulasi feature kept an encrypted login: wipe it
        try { Prefs.setStr(this, "psc_user_enc", ""); Prefs.setStr(this, "psc_pass_enc", "") } catch (_: Throwable) {}
    }
}
