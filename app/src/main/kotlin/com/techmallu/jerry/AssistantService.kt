package com.techmallu.jerry

import android.app.Activity
import android.app.role.RoleManager
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.service.voice.VoiceInteractionService
import android.service.voice.VoiceInteractionSession
import android.service.voice.VoiceInteractionSessionService
import android.speech.RecognitionListener
import android.speech.RecognitionService
import android.speech.SpeechRecognizer

/**
 * Lets Jerry be Android's "digital assistant app" (Settings > Apps > Default apps > Digital assistant app).
 * Then whatever launches the assistant (long-press power button when it is set to the voice assistant, a home-corner swipe,
 * a headset button) starts Jerry instead of Google. The three classes below are only the system's required wiring.
 */
class JerryVoiceInteractionService : VoiceInteractionService()

class JerrySessionService : VoiceInteractionSessionService() {
    override fun onNewSession(args: Bundle?): VoiceInteractionSession = JerrySession(this)
}

class JerrySession(ctx: Context) : VoiceInteractionSession(ctx) {
    override fun onShow(args: Bundle?, showFlags: Int) {
        super.onShow(args, showFlags)
        try { startAssistantActivity(Intent(context, AssistActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }
        catch (_: Throwable) { JerryService.micOnFromGesture(context) }
        Handler(Looper.getMainLooper()).postDelayed({ try { hide() } catch (_: Throwable) {} }, 600)     // no screen of its own
    }
}

/** No window: wakes Jerry and closes. Also answers the plain ASSIST / VOICE_COMMAND intents some launchers and buttons send. */
class AssistActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (Build.VERSION.SDK_INT >= 27) { try { setShowWhenLocked(true) } catch (_: Throwable) {} }
        try { JerryService.micOnFromGesture(this) } catch (_: Throwable) {}
        finish()
        overridePendingTransition(0, 0)
    }
}

/**
 * The system hands the assistant's speech recogniser to every app that asks for "the default" (keyboards, search boxes).
 * This one simply passes the work on to Google's recogniser, so voice typing elsewhere keeps working.
 */
class JerryRecognitionService : RecognitionService() {
    private var rec: SpeechRecognizer? = null

    override fun onStartListening(intent: Intent, cb: Callback) {
        val comp = Recog.other(this)
        if (comp == null) { try { cb.error(SpeechRecognizer.ERROR_CLIENT) } catch (_: Throwable) {}; return }
        try { rec?.destroy() } catch (_: Throwable) {}
        val r = SpeechRecognizer.createSpeechRecognizer(this, comp)
        rec = r
        r.setRecognitionListener(object : RecognitionListener {
            private fun t(f: () -> Unit) { try { f() } catch (_: Throwable) {} }
            override fun onReadyForSpeech(p: Bundle?) = t { cb.readyForSpeech(p ?: Bundle()) }
            override fun onBeginningOfSpeech() = t { cb.beginningOfSpeech() }
            override fun onRmsChanged(v: Float) = t { cb.rmsChanged(v) }
            override fun onBufferReceived(b: ByteArray?) = t { if (b != null) cb.bufferReceived(b) }
            override fun onEndOfSpeech() = t { cb.endOfSpeech() }
            override fun onError(e: Int) = t { cb.error(e) }
            override fun onResults(b: Bundle?) = t { cb.results(b ?: Bundle()) }
            override fun onPartialResults(b: Bundle?) = t { cb.partialResults(b ?: Bundle()) }
            override fun onEvent(type: Int, b: Bundle?) {}
        })
        r.startListening(intent)
    }

    override fun onStopListening(cb: Callback) { try { rec?.stopListening() } catch (_: Throwable) {} }
    override fun onCancel(cb: Callback) { try { rec?.cancel() } catch (_: Throwable) {} }
    override fun onDestroy() { try { rec?.destroy() } catch (_: Throwable) {}; rec = null; super.onDestroy() }
}

/** Which speech recogniser Jerry itself uses. Normally the phone's default; once Jerry is the assistant the default points at Jerry, so use Google's directly. */
object Recog {
    private fun mine(ctx: Context): Boolean = try {
        (Settings.Secure.getString(ctx.contentResolver, "voice_recognition_service") ?: "").startsWith(ctx.packageName)
    } catch (_: Throwable) { false }

    /** A recogniser that is not Jerry's own (Google's if present). */
    fun other(ctx: Context): ComponentName? = try {
        val list = ctx.packageManager.queryIntentServices(Intent(RecognitionService.SERVICE_INTERFACE), 0)
            .filter { it.serviceInfo.packageName != ctx.packageName }
        val pick = list.firstOrNull { it.serviceInfo.packageName == "com.google.android.googlequicksearchbox" } ?: list.firstOrNull()
        pick?.let { ComponentName(it.serviceInfo.packageName, it.serviceInfo.name) }
    } catch (_: Throwable) { null }

    fun available(ctx: Context): Boolean = if (mine(ctx)) other(ctx) != null else SpeechRecognizer.isRecognitionAvailable(ctx)

    fun create(ctx: Context): SpeechRecognizer {
        val c = if (mine(ctx)) other(ctx) else null
        return if (c != null) SpeechRecognizer.createSpeechRecognizer(ctx, c) else SpeechRecognizer.createSpeechRecognizer(ctx)
    }
}

object AssistantRole {
    private const val SVC = "com.techmallu.jerry.JerryVoiceInteractionService"
    private const val REC = "com.techmallu.jerry.JerryRecognitionService"

    fun isDefault(ctx: Context): Boolean = try {
        if (Build.VERSION.SDK_INT >= 29) (ctx.getSystemService(Context.ROLE_SERVICE) as RoleManager).isRoleHeld(RoleManager.ROLE_ASSISTANT)
        else (Settings.Secure.getString(ctx.contentResolver, "assistant") ?: "").startsWith(ctx.packageName)
    } catch (_: Throwable) { false }

    /** The system's own "make this the assistant" screen, or the default-apps voice settings. */
    fun requestIntent(ctx: Context): Intent {
        try {
            if (Build.VERSION.SDK_INT >= 29) {
                val rm = ctx.getSystemService(Context.ROLE_SERVICE) as RoleManager
                if (rm.isRoleAvailable(RoleManager.ROLE_ASSISTANT)) return rm.createRequestRoleIntent(RoleManager.ROLE_ASSISTANT)
            }
        } catch (_: Throwable) {}
        return Intent(Settings.ACTION_VOICE_INPUT_SETTINGS)
    }

    /** With root: set the assistant directly. Returns a short result for the screen. */
    fun rootSet(ctx: Context): String {
        if (!PrivilegedController.hasRoot(true)) return "Root isn't available. Use the first button."
        val p = ctx.packageName
        val cmd = "settings put secure assistant $p/$SVC; settings put secure voice_interaction_service $p/$SVC; " +
            "settings put secure voice_recognition_service $p/$REC; settings put global power_button_long_press 5"
        PrivilegedController.su(cmd)
        val v = PrivilegedController.su("settings get secure assistant")?.second?.trim().orEmpty()
        return if (v.startsWith(p)) "Done. Jerry is set as the assistant." else "I tried, but the phone didn't accept it. Use the first button."
    }
}
