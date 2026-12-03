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

    /** Set by the session: what to do when you talk over Jerry (after speech has been cut off). */
    @Volatile var onBargeIn: (() -> Unit)? = null

    /** Names of installed voices for a language ("en" or "ml"), best first. */
    private val voiceCache = HashMap<String, List<String>>()
    fun voiceNames(lang: String): List<String> {
        val t = tts ?: return voiceCache[lang] ?: emptyList()
        return try { ranked(t, lang).map { it.name }.also { voiceCache[lang] = it } } catch (_: Throwable) { voiceCache[lang] ?: emptyList() }
    }

    private fun ranked(t: TextToSpeech, lang: String): List<android.speech.tts.Voice> =
        (t.voices ?: emptySet()).filter { it.locale.language == lang && !it.features.contains("notInstalled") }
            .sortedWith(compareByDescending<android.speech.tts.Voice> { it.quality }.thenBy { it.isNetworkConnectionRequired }.thenBy { it.name })

    private fun applyVoice(t: TextToSpeech, lang: String) {
        val code = if (lang == "ml") "ml" else "en"
        val ctx = appCtx ?: return
        val want = Prefs.str(ctx, "voice_$code", "")
        try {
            val list = ranked(t, code)
            val v = list.firstOrNull { it.name == want } ?: list.firstOrNull { !it.isNetworkConnectionRequired } ?: list.firstOrNull()
            if (v != null) t.voice = v
        } catch (_: Throwable) {}
    }

    /** Speak a short sample with the chosen voice (for the voice picker). */
    fun sample(ctx: Context, lang: String) =
        speak(ctx, if (lang == "ml") "ഹായ്, ഞാൻ ജെറി. ഇങ്ങനെയാണ് എന്റെ ശബ്ദം." else "Hi, I'm Jerry. This is how I sound.", lang)

    private fun rateFor(): Float {
        val c = appCtx ?: return 1f
        return when (Prefs.str(c, "speech_speed", "normal")) { "slow" -> 0.85f; "brisk" -> 1.15f; else -> 1.0f }
    }

    /** True while Jerry talks into a live phone call: speak on the call stream, loud, so the speakerphone mic carries it to the other person. */
    @Volatile var inCall = false
    private var lastInCall = false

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
            try { voiceNames("en"); voiceNames("ml") } catch (_: Throwable) {}
            main.post { flushWaiting(); if (pending == 0 && waiting.isEmpty()) scheduleRelease() }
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
            main.removeCallbacks(releaseTask)
            init(ctx)
            if (!ready) waiting.add(Triple(text, lang, done)) else doSpeak(text, lang, done)
        }
    }

    private fun flushWaiting() {
        val copy = ArrayList(waiting)
        waiting.clear()
        for ((t, l, d) in copy) doSpeak(t, l, d)
    }

    /** Breaks text into sentence / clause pieces so they can be spoken with pauses and a little tone change. */
    private fun pieces(text: String): List<Pair<String, Int>> {      // piece to pause after (ms)
        val out = ArrayList<Pair<String, Int>>()
        val rx = Regex("[^.!?,;:।]+[.!?,;:।]*")
        for (m in rx.findAll(text)) {
            val p = m.value.trim()
            if (p.isEmpty()) continue
            val last = p.last()
            val pause = when (last) { '.', '!', '?', '।' -> 380; ',', ';', ':' -> 170; else -> 0 }
            out.add(p to pause)
        }
        // very short pieces read better joined to the next one
        val merged = ArrayList<Pair<String, Int>>()
        for (pc in out) {
            val prev = merged.lastOrNull()
            if (prev != null && prev.first.length < 14 && prev.second <= 170) merged[merged.size - 1] = (prev.first + " " + pc.first) to pc.second
            else merged.add(pc)
        }
        return merged
    }

    private fun doSpeak(text: String, lang: String, done: (() -> Unit)?) {
        val t = tts
        val clean = text.replace(Regex("[*_#]"), " ").replace(Regex("\\s+"), " ").trim()
        if (t == null || clean.isEmpty()) { done?.invoke(); return }
        t.setLanguage(if (lang == "ml") Locale("ml", "IN") else Locale("en", "IN"))
        applyVoice(t, lang)
        if (onBargeIn != null) { val said = clean; Thread { Brain.echoSaid(said) }.also { it.isDaemon = true }.start() }   // so its own words can be told from yours
        if (pending == 0) {
            val trigger = onBargeIn
            if (trigger != null && !inCall && Prefs.flag(appCtx ?: return, Prefs.BARGE_IN, true)) {
                BargeIn.start(appCtx ?: return) { main.post { stop(); trigger() } }
            }
        }
        focus(true)
        val human = Prefs.flag(appCtx ?: return, Prefs.HUMAN_VOICE, true)
        val speed = rateFor()
        val parts = if (human) pieces(clean.take(1500)) else listOf(clean.take(1500) to 0)
        for ((i, pc) in parts.withIndex()) {
            val isLast = i == parts.size - 1
            // a touch of variation in tone: questions rise, sentences end a little lower
            val q = pc.first.endsWith("?")
            val pitch = if (!human) 1.0f else if (q) 1.1f else if (pc.second >= 380) 0.97f else 1.02f
            t.setPitch(pitch)
            t.setSpeechRate(if (human && pc.second >= 380 && isLast) speed * 0.96f else speed)
            val id = "u" + (++counter)
            if (isLast && done != null) callbacks[id] = done
            pending++
            val params = if (inCall) android.os.Bundle().apply {
                putInt(TextToSpeech.Engine.KEY_PARAM_STREAM, android.media.AudioManager.STREAM_VOICE_CALL)
                putFloat(TextToSpeech.Engine.KEY_PARAM_VOLUME, 1.0f)
            } else null
            if (inCall != lastInCall) {                      // only when it changes: re-setting it every time slows the engine
                lastInCall = inCall
                t.setAudioAttributes(AudioAttributes.Builder()
                    .setUsage(if (inCall) AudioAttributes.USAGE_VOICE_COMMUNICATION else AudioAttributes.USAGE_ASSISTANT)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
            }
            val r = t.speak(pc.first, TextToSpeech.QUEUE_ADD, params, id)
            if (r != TextToSpeech.SUCCESS) { finish(id); continue }
            if (!isLast && pc.second > 0) {
                val sid = "s" + (++counter)
                pending++
                if (t.playSilentUtterance(pc.second.toLong(), TextToSpeech.QUEUE_ADD, sid) != TextToSpeech.SUCCESS) finish(sid)
            }
        }
    }

    private fun finish(id: String?) {
        main.post {
            if (pending > 0) pending--
            val cb = if (id != null) callbacks.remove(id) else null
            if (pending == 0) { focus(false); BargeIn.stop(); scheduleRelease() }
            cb?.invoke()
        }
    }

    /** The speech engine ("Google speech synthesis") stays loaded only a short while after Jerry last spoke. */
    private const val RELEASE_AFTER_MS = 20_000L
    private val releaseTask = Runnable { if (pending == 0) release() }
    private fun scheduleRelease() {
        main.removeCallbacks(releaseTask)
        main.postDelayed(releaseTask, RELEASE_AFTER_MS)
    }

    /** Shut the engine down now; it starts again by itself the next time Jerry speaks. */
    fun release() {
        main.post {
            main.removeCallbacks(releaseTask)
            if (pending > 0) return@post
            try { tts?.shutdown() } catch (_: Throwable) {}
            tts = null
            ready = false
            lastInCall = false
        }
    }

    fun stop() {
        BargeIn.stop()
        tts?.stop()
        callbacks.clear()
        waiting.clear()
        pending = 0
        focus(false)
        scheduleRelease()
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
