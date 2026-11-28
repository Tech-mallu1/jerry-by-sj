package com.techmallu.jerry

import android.content.Context
import android.media.AudioAttributes
import android.media.AudioManager
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import java.util.Locale

/** Text-to-speech for Malayalam + English. One shared engine for replies and announcements. */
object Speaker {
    private var tts: TextToSpeech? = null
    private var appCtx: Context? = null
    @Volatile private var ready = false
    @Volatile var mlAvailable = false
        private set
    private val main = Handler(Looper.getMainLooper())
    private val waiting = ArrayList<Triple<String, String, (() -> Unit)?>>()
    private val callbacks = HashMap<String, () -> Unit>()
    private var counter = 0
    private var pending = 0
    val isSpeaking: Boolean get() = pending > 0
    private var focusReq: android.media.AudioFocusRequest? = null

    fun init(ctx: Context) {
        if (tts != null) return
        val app = ctx.applicationContext
        appCtx = app
        tts = TextToSpeech(app) { status ->
            val t = tts
            if (status != TextToSpeech.SUCCESS || t == null) return@TextToSpeech
            t.setAudioAttributes(
                AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_ASSISTANT)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                    .build()
            )
            t.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                override fun onStart(utteranceId: String?) {}
                override fun onDone(utteranceId: String?) = finish(utteranceId)
                @Deprecated("Deprecated in Java")
                override fun onError(utteranceId: String?) = finish(utteranceId)
                override fun onError(utteranceId: String?, errorCode: Int) = finish(utteranceId)
            })
            mlAvailable = available(t, Locale("ml", "IN"))
            ready = true
            main.post { flushWaiting() }
        }
    }

    private fun available(t: TextToSpeech, loc: Locale): Boolean {
        val r = t.isLanguageAvailable(loc)
        return r == TextToSpeech.LANG_AVAILABLE || r == TextToSpeech.LANG_COUNTRY_AVAILABLE ||
            r == TextToSpeech.LANG_COUNTRY_VAR_AVAILABLE
    }

    /** Speak [text]; [done] runs on the main thread when speech has finished (or failed). */
    fun speak(ctx: Context, text: String, lang: String, done: (() -> Unit)? = null) {
        main.post {
            init(ctx)
            if (!ready) waiting.add(Triple(text, lang, done)) else doSpeak(text, lang, done)
        }
    }

    private fun flushWaiting() {
        val copy = ArrayList(waiting)
        waiting.clear()
        for ((t, l, d) in copy) doSpeak(t, l, d)
    }

    private fun doSpeak(text: String, lang: String, done: (() -> Unit)?) {
        val t = tts
        val clean = text.replace(Regex("[*_#]"), " ").replace(Regex("\\s+"), " ").trim()
        if (t == null || clean.isEmpty()) { done?.invoke(); return }
        t.setLanguage(if (lang == "ml") Locale("ml", "IN") else Locale("en", "IN"))
        focus(true)
        val id = "u" + (++counter)
        if (done != null) callbacks[id] = done
        pending++
        val r = t.speak(clean.take(1500), TextToSpeech.QUEUE_ADD, null, id)
        if (r != TextToSpeech.SUCCESS) finish(id)
    }

    private fun finish(id: String?) {
        main.post {
            if (pending > 0) pending--
            val cb = if (id != null) callbacks.remove(id) else null
            if (pending == 0) focus(false)
            cb?.invoke()
        }
    }

    fun stop() {
        tts?.stop()
        callbacks.clear()
        waiting.clear()
        pending = 0
        focus(false)
    }

    @Suppress("DEPRECATION")
    private fun focus(gain: Boolean) {
        MediaGuard.note()
        val am = appCtx?.getSystemService(Context.AUDIO_SERVICE) as? AudioManager ?: return
        try {
            if (Build.VERSION.SDK_INT >= 26) {
                if (gain) {
                    // like a navigation prompt: other audio is lowered, not paused
                    val req = android.media.AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT_MAY_DUCK)
                        .setAudioAttributes(
                            android.media.AudioAttributes.Builder()
                                .setUsage(android.media.AudioAttributes.USAGE_ASSISTANCE_NAVIGATION_GUIDANCE)
                                .setContentType(android.media.AudioAttributes.CONTENT_TYPE_SPEECH).build()
                        )
                        .setWillPauseWhenDucked(false)
                        .setOnAudioFocusChangeListener { }
                        .build()
                    focusReq = req
                    am.requestAudioFocus(req)
                } else {
                    focusReq?.let { am.abandonAudioFocusRequest(it) }
                    focusReq = null
                }
            } else {
                if (gain) am.requestAudioFocus(null, AudioManager.STREAM_MUSIC, AudioManager.AUDIOFOCUS_GAIN_TRANSIENT_MAY_DUCK)
                else am.abandonAudioFocus(null)
            }
        } catch (_: Exception) {}
    }
}
