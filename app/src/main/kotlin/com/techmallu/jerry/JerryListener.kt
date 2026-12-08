package com.techmallu.jerry

import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.Manifest
import android.content.pm.PackageManager
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.ParcelFileDescriptor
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

    // ---- own microphone (Android 13+): Jerry records with VOICE_RECOGNITION (echo-cancelled, no audio focus
    // request of its own) and streams it to the recognizer, so the recognizer doesn't open the mic itself.
    private var feed: AudioRecord? = null
    private var feedPfd: ParcelFileDescriptor? = null
    private var feedThread: Thread? = null
    @Volatile private var feedRun = false
    /** The sound of the sentence being heard (kept only for the voice lock, newest 12 seconds). */
    private val pcm = java.io.ByteArrayOutputStream()
    private fun pcmAdd(b: ByteArray, n: Int) { synchronized(pcm) { pcm.write(b, 0, n); if (pcm.size() > 16000 * 2 * 12) { val all = pcm.toByteArray(); pcm.reset(); pcm.write(all, all.size - 16000 * 2 * 12, 16000 * 2 * 12) } } }
    private fun pcmTake(): ByteArray? = synchronized(pcm) { if (pcm.size() == 0) null else pcm.toByteArray() }
    private var feedFails = 0

    // ---- voice activity detector: a small adaptive-loudness detector on the same microphone stream. When you stop
    // talking it commits the sentence after a short silence instead of waiting for the recognizer's long timeout.
    @Volatile private var vadQuiet = false
    /** Your own "wait after I stop talking" in milliseconds (setting), or 0 to follow Reply speed. */
    private fun customMs(): Long = (Prefs.str(ctx, Prefs.HEAR_MS, "").trim().toLongOrNull() ?: 0L).coerceIn(0L, 5000L)
    private fun vadTrailMs(): Long = if (customMs() > 0) customMs() else when (Prefs.str(ctx, Prefs.REPLY_SPEED, "normal")) { "fast" -> 350L; "patient" -> 1200L; else -> 600L }
    private fun vadEnded() {
        if (!want || feed == null) return
        vadQuiet = true
        if (lastPartial.isNotBlank()) { main.removeCallbacks(commitPartial); main.postDelayed(commitPartial, 150L) }
    }
    private fun vadResumed() {
        vadQuiet = false
        if (lastPartial.isNotBlank()) { main.removeCallbacks(commitPartial); main.postDelayed(commitPartial, commitMs()) }
    }
    /** Sound captured just before a talk-over (see BargeIn); fed to the recognizer first so your first words are heard. */
    @Volatile var preRoll: ByteArray? = null

    // With the own microphone the recognizer can keep waiting for more audio, so a finished sentence is
    // also submitted by Jerry itself after a short silence.
    private var lastPartial = ""
    /** How long after the last word Jerry decides you are done: fast / normal / patient (setting "Reply speed"). */
    private fun commitMs(): Long = if (customMs() > 0) customMs() + 900L else when (Prefs.str(ctx, Prefs.REPLY_SPEED, "normal")) { "fast" -> 900L; "patient" -> 2400L; else -> 1800L }
    /** A sentence is complete: check the voice if the lock is on, then hand it to the service. */
    private fun gateAndDeliver(t: String, sound: ByteArray?) {
        fun deliver(text: String) {
            Prefs.setStr(ctx, Prefs.LAST_LANG, if (Regex("[\\u0D00-\\u0D7F]").containsMatchIn(t)) "ml" else "en")
            tagIdx = if (Prefs.str(ctx, Prefs.LAST_LANG, "ml") == "en") 1 else 0
            want = false            // the service decides what happens next (think, speak, listen again)
            cb.onFinal(text.trim())
        }
        if (!VoiceLock.needsCheck(ctx)) { deliver(t); return }
        Thread {
            val v = try { VoiceLock.judge(ctx, sound) } catch (_: Throwable) { VoiceLock.Verdict.Accept }
            main.post {
                if (!want) return@post
                when (v) {
                    is VoiceLock.Verdict.Reject -> retry(150)                       // someone else: ignore, keep listening
                    is VoiceLock.Verdict.Short -> deliver("voice sample too short")
                    is VoiceLock.Verdict.Sample -> deliver("voice sample taken ${v.n} of ${VoiceLock.SAMPLES}")
                    else -> deliver(t)
                }
            }
        }.also { it.isDaemon = true }.start()
    }

    private val commitPartial = Runnable {
        val t = lastPartial.trim()
        if (!want || t.isEmpty()) return@Runnable
        lastPartial = ""
        val sound = pcmTake()
        destroyRec()
        stopFeed()
        noMatchStreak = 0; errorStreak = 0; netStreak = 0
        gateAndDeliver(t, sound)
    }

    private fun wantFeed() = Build.VERSION.SDK_INT >= 33 && feedFails < 2 &&
        Prefs.flag(ctx, Prefs.OWN_MIC, true) &&
        ctx.checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED

    /** Returns the read end of a pipe the recognizer can read from, or null (then the recognizer uses its own mic). */
    private fun startFeed(): ParcelFileDescriptor? {
        stopFeed(); vadQuiet = false
        synchronized(pcm) { pcm.reset() }
        if (!wantFeed()) return null
        return try {
            val rate = 16000
            val min = AudioRecord.getMinBufferSize(rate, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
            if (min <= 0) return null
            val ar = AudioRecord(
                MediaRecorder.AudioSource.VOICE_RECOGNITION, rate,
                AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, min * 4
            )
            if (ar.state != AudioRecord.STATE_INITIALIZED) { ar.release(); return null }
            val pipe = ParcelFileDescriptor.createPipe()
            val out = ParcelFileDescriptor.AutoCloseOutputStream(pipe[1])
            ar.startRecording()
            feed = ar; feedPfd = pipe[0]; feedRun = true
            feedThread = Thread {
                val buf = ByteArray(min)
                val useVad = Prefs.flag(ctx, Prefs.VAD, true)
                var noise = 250f; var heard = false; var fired = false; var quietMs = 0
                try {
                    val first = preRoll; preRoll = null
                    if (first != null) { out.write(first); pcmAdd(first, first.size) }
                    while (feedRun) {
                        val n = ar.read(buf, 0, buf.size)
                        if (n > 0) {
                            out.write(buf, 0, n); if (VoiceLock.learning || VoiceLock.on(ctx)) pcmAdd(buf, n)
                            if (useVad) {
                                var o = 0
                                while (o + 640 <= n) {                                   // 20 ms frames
                                    var sum = 0.0
                                    var k = o
                                    while (k < o + 640) { val v = ((buf[k + 1].toInt() shl 8) or (buf[k].toInt() and 0xff)).toShort().toInt(); sum += v.toDouble() * v; k += 2 }
                                    val rms = Math.sqrt(sum / 320.0).toFloat()
                                    if (rms > maxOf(noise * 3f, 350f)) {
                                        heard = true; quietMs = 0
                                        if (fired) { fired = false; main.post { vadResumed() } }
                                    } else {
                                        noise = noise * 0.95f + rms * 0.05f
                                        quietMs += 20
                                        if (heard && !fired && quietMs >= vadTrailMs()) { fired = true; main.post { vadEnded() } }
                                    }
                                    o += 640
                                }
                            }
                        } else if (n < 0) break
                    }
                } catch (_: Exception) {
                } finally {
                    try { out.close() } catch (_: Exception) {}
                }
            }.also { it.isDaemon = true; it.start() }
            pipe[0]
        } catch (e: Throwable) {
            stopFeed(); null
        }
    }

    private fun stopFeed() {
        feedRun = false
        try { feed?.stop() } catch (_: Exception) {}
        try { feed?.release() } catch (_: Exception) {}
        feed = null
        try { feedPfd?.close() } catch (_: Exception) {}
        feedPfd = null
        feedThread = null
    }

    init {
        tagIdx = if (Prefs.str(ctx, Prefs.LAST_LANG, "ml") == "en") 1 else 0
    }

    fun start(mode: String) {
        this.mode = mode
        want = true
        if (Prefs.flag(ctx, Prefs.SILENT_MIC, true)) guard.mute()
        begin(0)
    }

    /** Stop listening and give the system sounds back (call before speaking). */
    fun pause() {
        want = false
        main.removeCallbacksAndMessages(null)
        stopFeed()
        try { rec?.cancel() } catch (_: Exception) { destroyRec() }      // kept alive: no slow re-create on the next turn
        guard.unmute()
    }

    /** Get the recognizer ready while Jerry is still talking, so listening starts the moment he stops. */
    fun warm() {
        if (rec != null) return
        try {
            if (!Recog.available(ctx)) return
            rec = Recog.create(ctx).also { it.setRecognitionListener(listener) }
        } catch (_: Exception) { rec = null }
    }

    fun destroy() { pause(); destroyRec() }

    private fun tag(): String = when (mode) {
        "en" -> "en-IN"
        "ml" -> "ml-IN"
        else -> if (tagIdx == 0) "ml-IN" else "en-IN"
    }

    private fun begin(delayMs: Long) {
        main.postDelayed({
            if (!want) return@postDelayed
            MediaGuard.note()
            if (!Recog.available(ctx)) {
                cb.onFatal("Speech recognition isn't available. Please install or enable the Google app.")
                return@postDelayed
            }
            try {
                val r = rec ?: Recog.create(ctx).also {
                    it.setRecognitionListener(listener)
                    rec = it
                }
                // a fresh recognizer session each time: the pipe is one-shot
                val pfd = startFeed()
                val intent = buildIntent(tag())
                if (pfd != null) {
                    intent.putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE, pfd)
                    intent.putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE_CHANNEL_COUNT, 1)
                    intent.putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE_ENCODING, AudioFormat.ENCODING_PCM_16BIT)
                    intent.putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE_SAMPLING_RATE, 16000)
                }
                r.startListening(intent)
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
        putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_COMPLETE_SILENCE_LENGTH_MILLIS, commitMs() - 200L)
        putExtra(RecognizerIntent.EXTRA_SPEECH_INPUT_POSSIBLY_COMPLETE_SILENCE_LENGTH_MILLIS, commitMs() - 500L)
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
        main.removeCallbacks(commitPartial)
        stopFeed()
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
            if (!t.isNullOrBlank()) {
                cb.onPartial(t)
                if (feed != null) {
                    lastPartial = t
                    main.removeCallbacks(commitPartial)
                    // a short, safe command (scroll, back, volume, open an app) is committed as soon as the words stop changing
                    val early = Prefs.flag(ctx, Prefs.EARLY_ACT, true) && Brain.earlyOk(t)
                    main.postDelayed(commitPartial, if (vadQuiet) 150L else if (early) maxOf(450L, customMs()) else commitMs())
                }
            }
        }

        override fun onResults(results: Bundle?) {
            val t = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)
                ?.firstOrNull { it.isNotBlank() }
            main.removeCallbacks(commitPartial); lastPartial = ""
            val sound = pcmTake()
            stopFeed()
            if (t == null) { retry(150); return }
            feedFails = 0
            noMatchStreak = 0; errorStreak = 0; netStreak = 0
            gateAndDeliver(t.trim(), sound)
        }

        override fun onError(error: Int) {
            if (!want) return
            // the recognizer refused our audio stream: after two of these use its own microphone again
            if (feed != null && (error == SpeechRecognizer.ERROR_AUDIO || error == SpeechRecognizer.ERROR_CLIENT ||
                    error == SpeechRecognizer.ERROR_RECOGNIZER_BUSY)) feedFails++
            stopFeed()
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
