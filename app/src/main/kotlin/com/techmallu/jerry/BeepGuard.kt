package com.techmallu.jerry

import android.content.Context
import android.media.AudioManager

/**
 * Android's speech recogniser plays a "ding" every time it starts/stops. With a continuous
 * conversation that would be a constant beeping, so we mute the streams it uses while the
 * mic is open and restore them before Jerry speaks.
 *
 * Only streams that were NOT already muted are touched, and the list is saved so a crash
 * can never leave your phone silent (see [restoreIfLeftMuted]).
 */
class BeepGuard(ctx: Context) {
    private val app = ctx.applicationContext
    private val am = app.getSystemService(Context.AUDIO_SERVICE) as AudioManager
    private val mutedByUs = ArrayList<Int>()

    fun mute() {
        if (mutedByUs.isNotEmpty()) return
        for (s in STREAMS) {
            try {
                if (am.isStreamMute(s)) continue
                am.adjustStreamVolume(s, AudioManager.ADJUST_MUTE, 0)
                mutedByUs.add(s)
            } catch (_: Exception) { /* stream needs Do-Not-Disturb access; skip it */ }
        }
        Prefs.setStr(app, KEY, mutedByUs.joinToString(","))
    }

    fun unmute() {
        if (mutedByUs.isEmpty()) return
        for (s in mutedByUs) {
            try { am.adjustStreamVolume(s, AudioManager.ADJUST_UNMUTE, 0) } catch (_: Exception) {}
        }
        mutedByUs.clear()
        Prefs.setStr(app, KEY, "")
    }

    companion object {
        private const val KEY = "left_muted"
        private val STREAMS = intArrayOf(
            AudioManager.STREAM_MUSIC, AudioManager.STREAM_SYSTEM, AudioManager.STREAM_NOTIFICATION
        )

        fun restoreIfLeftMuted(ctx: Context) {
            val saved = Prefs.str(ctx, KEY, "")
            if (saved.isBlank()) return
            val am = ctx.getSystemService(Context.AUDIO_SERVICE) as AudioManager
            for (s in saved.split(",").mapNotNull { it.toIntOrNull() }) {
                try { am.adjustStreamVolume(s, AudioManager.ADJUST_UNMUTE, 0) } catch (_: Exception) {}
            }
            Prefs.setStr(ctx, KEY, "")
        }
    }
}
