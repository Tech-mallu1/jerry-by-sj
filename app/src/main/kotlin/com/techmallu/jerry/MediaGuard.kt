package com.techmallu.jerry

import android.content.Context
import android.media.AudioManager
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.view.KeyEvent

/**
 * Listening (and speaking) makes Android pause YouTube and other players. If a video was playing
 * a moment before Jerry touched the audio, and it stopped right after, press Play again.
 * It never resumes something you paused yourself: only a pause that follows Jerry's own audio.
 */
object MediaGuard {
    private val main = Handler(Looper.getMainLooper())
    private var running = false
    @Volatile private var lastEvent = 0L
    private var lastPlaying = 0L
    @Volatile private var lastMedia = 0L

    /** True while a video/song is playing, or was a moment ago (the listener itself can pause it). */
    fun mediaActive(ctx: Context): Boolean {
        val am = ctx.getSystemService(Context.AUDIO_SERVICE) as AudioManager
        val now = SystemClock.uptimeMillis()
        if (am.isMusicActive && !Speaker.isSpeaking) lastMedia = now
        return now - lastMedia < 8_000
    }
    private var suppressUntil = 0L
    private var ctx: Context? = null

    /** Jerry just started/stopped listening or speaking. */
    fun note() { lastEvent = SystemClock.uptimeMillis() }

    /** You (or a command like "pause") stopped the video on purpose: leave it alone for a while. */
    fun suppress(ms: Long = 12_000) { suppressUntil = SystemClock.uptimeMillis() + ms }

    fun start(c: Context) {
        ctx = c.applicationContext
        if (running) return
        running = true
        main.post(tick)
    }

    fun stop() {
        running = false
        main.removeCallbacks(tick)
    }

    private val tick = object : Runnable {
        override fun run() {
            if (!running) return
            try { check() } catch (_: Exception) {}
            main.postDelayed(this, 400)
        }
    }

    private fun check() {
        val c = ctx ?: return
        if (!Prefs.flag(c, Prefs.KEEP_MEDIA, true)) return
        val am = c.getSystemService(Context.AUDIO_SERVICE) as AudioManager
        val now = SystemClock.uptimeMillis()
        val playing = am.isMusicActive
        if (playing) {
            if (!Speaker.isSpeaking) { lastPlaying = now; lastMedia = now }          // Jerry's own voice doesn't count
            return
        }
        if (Speaker.isSpeaking) return
        if (lastPlaying != 0L && now - lastPlaying < 3500 && now - lastEvent < 3500 && now > suppressUntil) {
            lastPlaying = 0L
            val down = KeyEvent(KeyEvent.ACTION_DOWN, KeyEvent.KEYCODE_MEDIA_PLAY)
            val up = KeyEvent(KeyEvent.ACTION_UP, KeyEvent.KEYCODE_MEDIA_PLAY)
            am.dispatchMediaKeyEvent(down)
            am.dispatchMediaKeyEvent(up)
        }
    }
}
