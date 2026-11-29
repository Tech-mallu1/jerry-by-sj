package com.techmallu.jerry

import android.content.Context
import org.json.JSONObject

/**
 * Per-app listening rules. The mic is the thing that makes Android pause or duck a playing video, so for
 * apps where you just want to watch, Jerry can keep the mic off while media plays (tap the orb to talk).
 *   always            Jerry listens all the time (default)
 *   not_while_playing mic off while this app is in front and media is playing
 *   never             mic off whenever this app is in front
 */
object ListenRules {
    const val ALWAYS = "always"
    const val NOT_PLAYING = "not_while_playing"
    const val NEVER = "never"
    private const val KEY = "listen_rules"

    /** app key to label, in the order shown on screen. "other" covers any app without a profile. */
    val APPS = listOf(
        "youtube" to "YouTube / Meow Ultimate", "hotstar" to "JioHotstar", "browser" to "Browsers",
        "chrome" to "Chrome", "instagram" to "Instagram", "facebook" to "Facebook Lite", "linkedin" to "LinkedIn",
        "x" to "X", "telegram" to "Telegram X", "whatsapp" to "WhatsApp", "gmail" to "Gmail", "camera" to "Camera",
        "playstore" to "Play Store", "phone" to "Phone", "google" to "Google", "other" to "Any other app"
    )

    private val DEFAULTS = mapOf("youtube" to NOT_PLAYING, "hotstar" to NOT_PLAYING)

    private val keyCache = HashMap<String, String>()

    @Volatile var overrideUntil = 0L

    private fun load(ctx: Context): JSONObject =
        try { JSONObject(Prefs.str(ctx, KEY, "{}")) } catch (_: Exception) { JSONObject() }

    fun mode(ctx: Context, key: String): String = load(ctx).optString(key, DEFAULTS[key] ?: ALWAYS)

    fun setMode(ctx: Context, key: String, mode: String) {
        Prefs.setStr(ctx, KEY, load(ctx).put(key, mode).toString())
    }

    fun next(mode: String) = when (mode) { ALWAYS -> NOT_PLAYING; NOT_PLAYING -> NEVER; else -> ALWAYS }

    fun describe(mode: String) = when (mode) {
        NOT_PLAYING -> "Mic off while media plays"
        NEVER -> "Mic always off here"
        else -> "Listens"
    }

    private fun keyFor(pkg: String): String {
        if (pkg.isEmpty()) return ""
        return keyCache.getOrPut(pkg) { Brain.appKey(pkg).ifBlank { "other" } }
    }

    /** True when Jerry should keep the mic off right now. */
    fun muted(ctx: Context): Boolean {
        if (android.os.SystemClock.uptimeMillis() < overrideUntil) return false
        val svc = JerryAccessibilityService.instance ?: return false
        val pkg = try { svc.foregroundPkg() } catch (_: Exception) { "" }
        if (pkg.isEmpty() || pkg == ctx.packageName) return false
        return when (mode(ctx, keyFor(pkg))) {
            NEVER -> true
            NOT_PLAYING -> MediaGuard.mediaActive(ctx)
            else -> false
        }
    }
}
