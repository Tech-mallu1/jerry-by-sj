package com.techmallu.jerry

import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer

/**
 * Keeps the microphone open and hands every finished sentence to [Callback.onFinal].
 *
 * - Restarts itself after silence/no-match, so you can just keep talking.
 * - Mutes the system "ding" while open (see [BeepGuard]); [pause] restores sound before Jerry speaks.
 * - "auto" language: starts with the language you used last and flips between Malayalam and
 *   English if it keeps hearing speech it can't understand.
 */
class JerryListener(private val ctx: Context, private val cb: Callback) {

    interface Callback {
        fun onReady()
        fun onPartial(text: String)
        fun onLevel(level: Float)
        fun onFinal(text: String)
        fun onFatal(message: String)
    }

    private val main = Handler(Looper.getMainLooper())
    private val guard = BeepGuard(ctx)
    private var rec: SpeechRecognizer? = null
    private var want = false
    private var mode = "auto"
    private var tagIdx = 0                 // 0 = Malayalam first, 1 = English first (auto mode)
    private var noMatchStreak = 0
    private var errorStreak = 0
    private var netStreak = 0
    private var preferOffline = false

    init {
        tagIdx = if (Prefs.str(ctx, Prefs.LAST_LANG, "ml") == "en") 1 else 0
    }

    fun start(mode: String) {
        this.mode = mode
        want = true
        if (Prefs.flag(ctx, Prefs.SILENT_MIC, true)) guard.mute()
        begin(120)
    }

    /** Stop listening and give the system sounds back (call before speaking). */
    fun pause() {
        want = false
        main.removeCallbacksAndMessages(null)
        destroyRec()
        guard.unmute()
    }

    fun destroy() = pause()

    private fun tag(): String = when (mode) {
        "en" -> "en-IN"
        "ml" -> "ml-IN"
        else -> if (tagIdx == 0) "ml-IN" else "en-IN"
    }

    private fun begin(delayMs: Long) {
        main.postDelayed({
            if (!want) return@postDelayed
            MediaGuard.note()
            if (!SpeechRecognizer.isRecognitionAvailable(ctx)) {
                cb.onFatal("Speech recognition isn't available. Please install or enable the Google app.")
                return@postDelayed
            }
            try {
                val r = rec ?: SpeechRecognizer.createSpeechRecognizer(ctx).also {
                    it.setRecognitionListener(listener)
                    rec = it
                }
                r.startListening(buildIntent(tag()))
            } catch (e: Exception) {
                destroyRec()
                errorStreak++
                if (errorStreak > 5) cb.onFatal("The microphone isn't working.") else begin(700)
            }
        }, delayMs)
    }

    private fun buildIntent(tag: String) = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
        putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
        putExtra(RecognizerIntent.EXTRA_LANGUAGE, tag)
        putExtra(RecognizerIntent.EXTRA_LANGUAGE_PREFERENCE, tag)
        putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
        putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 3)
        putExtra(RecognizerIntent.EXTRA_CALLING_PACKAGE, ctx.packageName)
        putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS, 1600L)
        putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_POSSIBLY_COMPLETE_SILENCE_LENGTH_MILLIS, 1300L)
        if (preferOffline) putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true)
        if (Build.VERSION.SDK_INT >= 33 && mode == "auto") {
            putExtra(RecognizerIntent.EXTRA_ENABLE_LANGUAGE_DETECTION, true)
            putStringArrayListExtra(
                RecognizerIntent.EXTRA_LANGUAGE_DETECTION_ALLOWED_LANGUAGES,
                arrayListOf("ml-IN", "en-IN")
            )
        }
    }

    private fun destroyRec() {
        try { rec?.cancel() } catch (_: Exception) {}
        try { rec?.destroy() } catch (_: Exception) {}
        rec = null
    }

    private val listener = object : RecognitionListener {
        override fun onReadyForSpeech(params: Bundle?) { cb.onReady() }
        override fun onBeginningOfSpeech() {}
        override fun onRmsChanged(rmsdB: Float) { cb.onLevel(((rmsdB + 2f) / 12f).coerceIn(0f, 1f)) }
        override fun onBufferReceived(buffer: ByteArray?) {}
        override fun onEndOfSpeech() {}
        override fun onEvent(eventType: Int, params: Bundle?) {}

        override fun onPartialResults(partialResults: Bundle?) {
            val t = partialResults?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull()
            if (!t.isNullOrBlank()) cb.onPartial(t)
        }

        override fun onResults(results: Bundle?) {
            val t = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)
                ?.firstOrNull { it.isNotBlank() }
            if (t == null) { retry(150); return }
            noMatchStreak = 0; errorStreak = 0; netStreak = 0
            Prefs.setStr(ctx, Prefs.LAST_LANG, if (Regex("[\\u0D00-\\u0D7F]").containsMatchIn(t)) "ml" else "en")
            tagIdx = if (Prefs.str(ctx, Prefs.LAST_LANG, "ml") == "en") 1 else 0
            want = false            // the service decides what happens next (think, speak, listen again)
            cb.onFinal(t.trim())
        }

        override fun onError(error: Int) {
            if (!want) return
            when (error) {
                SpeechRecognizer.ERROR_SPEECH_TIMEOUT -> retry(150)            // you were quiet: just keep listening
                SpeechRecognizer.ERROR_NO_MATCH -> {                            // heard you, didn't understand
                    noMatchStreak++
                    if (mode == "auto" && noMatchStreak % 2 == 0) tagIdx = 1 - tagIdx
                    retry(150)
                }
                SpeechRecognizer.ERROR_RECOGNIZER_BUSY, SpeechRecognizer.ERROR_CLIENT -> {
                    destroyRec(); retry(500)
                }
                SpeechRecognizer.ERROR_AUDIO -> {
                    errorStreak++
                    if (errorStreak > 5) cb.onFatal("The microphone isn't working.") else { destroyRec(); retry(900) }
                }
                SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS ->
                    cb.onFatal("I need microphone permission. Please allow it in Jerry's setup.")
                SpeechRecognizer.ERROR_NETWORK, SpeechRecognizer.ERROR_NETWORK_TIMEOUT, SpeechRecognizer.ERROR_SERVER -> {
                    netStreak++
                    if (netStreak >= 3) cb.onFatal("Malayalam recognition needs internet. Please check your connection.")
                    else { destroyRec(); retry(1500) }
                }
                12, 13 -> {                                                      // language not supported / unavailable
                    if (mode == "auto" && errorStreak < 2) { errorStreak++; tagIdx = 1 - tagIdx; destroyRec(); retry(300) }
                    else cb.onFatal("That language isn't available for speech recognition on this phone.")
                }
                else -> {
                    errorStreak++
                    if (errorStreak > 6) cb.onFatal("Speech recognition keeps failing.") else { destroyRec(); retry(600) }
                }
            }
        }
    }

    private fun retry(delayMs: Long) {
        if (want) begin(delayMs)
    }
}
