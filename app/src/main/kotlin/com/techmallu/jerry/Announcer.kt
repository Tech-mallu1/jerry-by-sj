package com.techmallu.jerry

import android.content.Context
import android.media.AudioManager
import android.os.Handler
import android.os.Looper
import java.util.Calendar

/** One place that decides *whether* and *in which language* Jerry announces something. */
object Announcer {
    private val main = Handler(Looper.getMainLooper())

    /** "ml" or "en" - what you picked, or the language you spoke last in Auto mode. */
    fun pickLang(ctx: Context): String {
        val l = when (Prefs.lang(ctx)) {
            "ml" -> "ml"
            "en" -> "en"
            else -> Prefs.str(ctx, Prefs.LAST_LANG, "en")
        }
        return if (l == "ml" && Speaker.mlAvailable) "ml" else "en"
    }

    private fun inPhoneCall(ctx: Context): Boolean {
        val am = ctx.getSystemService(Context.AUDIO_SERVICE) as AudioManager
        return am.mode == AudioManager.MODE_IN_CALL || am.mode == AudioManager.MODE_IN_COMMUNICATION
    }

    private fun quietNow(ctx: Context): Boolean {
        if (!Prefs.flag(ctx, Prefs.QUIET_HOURS, true)) return false
        val h = Calendar.getInstance().get(Calendar.HOUR_OF_DAY)
        return h >= 22 || h < 6
    }

    /** [urgent] (incoming calls) ignores quiet hours. */
    fun say(ctx: Context, text: String, lang: String, urgent: Boolean = false) {
        if (text.isBlank()) return
        if (!urgent && (quietNow(ctx) || inPhoneCall(ctx))) return
        val app = ctx.applicationContext
        main.post {
            val svc = JerryService.instance
            if (svc != null && svc.active) svc.announce(text, lang) else Speaker.speak(app, text, lang)
        }
    }
}
