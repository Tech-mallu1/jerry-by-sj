package com.techmallu.jerry

import android.content.Context
import android.os.Handler
import android.os.Looper

/** While a video app is on screen, looks once a second for a "Skip ad" button and presses it. */
object AdSkipper {
    private val main = Handler(Looper.getMainLooper())
    private var running = false
    private var misses = 0
    @Volatile var skipped = 0

    private val APPS = listOf("youtube", "tube", "meow", "hotstar", "jio", "sonyliv", "zee5", "mxtech", "vlc", "twitch", "dailymotion")
    fun isVideoApp(pkg: String) = APPS.any { pkg.contains(it, true) }

    fun onEvent(ctx: Context, pkg: String) {
        if (!Prefs.flag(ctx, Prefs.SKIP_ADS, true)) return
        if (!isVideoApp(pkg) || running) return
        running = true; misses = 0
        main.postDelayed({ tick(ctx) }, 1000)
    }

    private fun tick(ctx: Context) {
        val svc = JerryAccessibilityService.instance
        if (svc == null || !Prefs.flag(ctx, Prefs.SKIP_ADS, true)) { running = false; return }
        Thread {
            val pkg = try { svc.foregroundPkg() } catch (_: Exception) { "" }
            var pressed = false
            if (isVideoApp(pkg)) {
                misses = 0
                pressed = try { svc.skipAd() } catch (_: Exception) { false }
                if (pressed) skipped++
            } else if (pkg != "com.android.systemui" && !pkg.contains("inputmethod")) misses++
            main.post {
                if (misses >= 3) running = false          // left the video app: stop looking until it comes back
                else main.postDelayed({ tick(ctx) }, if (pressed) 2500 else 1000)
            }
        }.start()
    }
}
