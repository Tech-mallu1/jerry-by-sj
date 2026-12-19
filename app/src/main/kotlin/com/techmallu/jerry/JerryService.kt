package com.techmallu.jerry

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.SystemClock
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import org.json.JSONObject
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors

/**
 * The conversation loop:   listen -> understand (Python) -> confirm -> act -> listen ...
 *
 * Tap the orb once: the mic stays open and Jerry answers each thing you say, until you tap
 * again, say "stop listening" / "നിർത്തൂ", or stay silent for 5 minutes.
 */
class JerryService : Service(), JerryListener.Callback {

    companion object {
        /** Air hand "mic" gesture: same as tapping the dot. Starts Jerry if it is not running. */
        fun micOnFromGesture(ctx: Context) {
            val svc = instance
            if (svc != null && svc.active) svc.micOn()
            else try { ContextCompat.startForegroundService(ctx, Intent(ctx, JerryService::class.java)) } catch (_: Throwable) {}
        }

        /** The bubble was tapped: mic on if it was off (starting Jerry if needed), mic off if it was on. Never stops Jerry. */
        fun bubbleTap(ctx: Context) {
            val svc = instance
            if (svc != null && svc.active) svc.toggleMic()
            else {
                ListenRules.overrideUntil = SystemClock.uptimeMillis() + 5 * 60_000      // you asked for the mic: even inside a player
                try { ContextCompat.startForegroundService(ctx, Intent(ctx, JerryService::class.java)) } catch (_: Throwable) {}
            }
        }

        const val ACTION_STOP = "com.techmallu.jerry.STOP"
        private const val CHANNEL = "jerry_session"
        private const val NOTIF_ID = 77

        @Volatile var instance: JerryService? = null
        @Volatile private var pendingText: String? = null

        /** Run a typed command exactly as if you had said it (starts Jerry if needed). */
        fun runText(ctx: Context, text: String) {
            val svc = instance
            if (svc != null && svc.active) {
                svc.main.post { svc.onFinal(text) }
            } else {
                pendingText = text
                start(ctx)
            }
        }

        fun isActive(): Boolean = instance?.active == true

        fun start(ctx: Context) {
            ContextCompat.startForegroundService(ctx, Intent(ctx, JerryService::class.java))
        }

        fun stop(ctx: Context) {
            ctx.stopService(Intent(ctx, JerryService::class.java))
        }

        private const val NEED_A11Y_EN =
            "I need screen access. Please turn on Jerry in Accessibility settings."
        private const val NEED_A11Y_ML =
            "സ്ക്രീൻ ആക്സസ് വേണം. ആക്സസിബിലിറ്റി സെറ്റിംഗ്സിൽ ജെറി ഓൺ ചെയ്യൂ."
    }

    private val main = Handler(Looper.getMainLooper())
    private val brainExec: ExecutorService = Executors.newSingleThreadExecutor()
    private lateinit var listener: JerryListener

    @Volatile var active = false
        private set
    private var busy = false            // between "you finished talking" and "listening again"
    private var lastActivity = 0L

    /** How long Jerry listens with nobody talking before going to sleep (Settings: 30 s .. 5 min). */
    private fun idleLimit(): Long {
        val sec = Prefs.str(this, "idle_secs", "60").toLongOrNull() ?: 60L
        return (sec.coerceIn(20L, 600L)) * 1000L
    }

    private val idleCheck = object : Runnable {
        override fun run() {
            if (!active) return
            if (!busy && SystemClock.uptimeMillis() - lastActivity > idleLimit()) {
                val lang = Announcer.pickLang(this@JerryService)
                speakThen(if (lang == "ml") "ഞാൻ ഉറങ്ങാൻ പോകുന്നു." else "Going to sleep.", lang) { stopSelf() }
                return
            }
            main.postDelayed(this, 15_000)
        }
    }

    // ------------------------------------------------------------ lifecycle
    override fun onCreate() {
        super.onCreate()
        instance = this
        Speaker.init(this)
        listener = JerryListener(this, this)
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_STOP) { stopSelf(); return START_NOT_STICKY }
        try {
            val type = if (Build.VERSION.SDK_INT >= 29) ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE else 0
            ServiceCompat.startForeground(this, NOTIF_ID, buildNotification(), type)
        } catch (e: Exception) {
            stopSelf(); return START_NOT_STICKY
        }
        val cmd = intent?.getStringExtra("cmd")?.trim().orEmpty()      // "Jerry open YouTube": the words that came with the wake word
        if (!active) { if (cmd.isNotEmpty()) pendingText = cmd; begin() }
        else if (cmd.isNotEmpty()) main.post { onFinal(cmd) }
        return START_NOT_STICKY
    }

    override fun onDestroy() {
        main.removeCallbacks(holdTick)
        Speaker.onBargeIn = null
        active = false
        main.removeCallbacksAndMessages(null)
        listener.destroy()
        Speaker.stop()
        Speaker.release()
        if (!WakeWord.enabled(this)) Bubble.hide()
        releaseAirIfMine()
        MediaGuard.stop()
        Highlight.hide()
        JerryAccessibilityService.instance?.stopAutoScroll()
        JerryBus.changeState(JState.IDLE)
        JerryBus.clearSession()
        brainExec.shutdownNow()
        instance = null
        super.onDestroy()
    }

    private fun buildNotification(): Notification {
        val nm = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        if (Build.VERSION.SDK_INT >= 26) {
            nm.createNotificationChannel(
                NotificationChannel(CHANNEL, getString(R.string.notif_channel_session), NotificationManager.IMPORTANCE_LOW)
            )
        }
        val stop = PendingIntent.getService(
            this, 1, Intent(this, JerryService::class.java).setAction(ACTION_STOP),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
        )
        val open = PendingIntent.getActivity(
            this, 2, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE
        )
        return NotificationCompat.Builder(this, CHANNEL)
            .setSmallIcon(R.drawable.ic_stat_jerry)
            .setContentTitle(getString(R.string.notif_title))
            .setContentText(getString(R.string.notif_text))
            .setContentIntent(open)
            .addAction(0, getString(R.string.notif_stop), stop)
            .setOngoing(true)
            .setPriority(NotificationCompat.PRIORITY_LOW)
            .build()
    }

    // ------------------------------------------------------------ session
    private fun begin() {
        active = true
        busy = true
        lastActivity = SystemClock.uptimeMillis()
        JerryBus.clearSession()
        JerryBus.changeState(JState.THINKING)
        manualMute = false
        Bubble.show(this)
        MediaGuard.start(this)
        main.postDelayed(mediaWatch, 4_000)
        Speaker.onBargeIn = { main.post { if (active) { listener.preRoll = BargeIn.takePreRoll(); listen() } } }      // you talked over Jerry: stop and listen
        brainExec.execute {
            try {
                Brain.reset()
                Brain.configure(Prefs.flag(this, Prefs.NO_CONFIRM, true), Prefs.str(this, "user_name", "Sai").ifBlank { "Sai" },
                    java.io.File(filesDir, "brain_memory.json").absolutePath, Prefs.flag(this, Prefs.PRO_MAIL, true), Prefs.flag(this, Prefs.HUMAN_TALK, true),
                    Prefs.flag(this, Prefs.AI_ON, true), java.io.File(filesDir, "library.db").absolutePath)
                Brain.setContext(Contacts.json(this), Apps.json(this))
                Brain.setModes(this)
            } catch (_: Throwable) {}
            main.post {
                if (!active) return@post
                val lang = Announcer.pickLang(this)
                val typed = pendingText
                pendingText = null
                if (typed != null) { busy = false; process(typed) }
                else speakThen(if (lang == "ml") "കേൾക്കുന്നുണ്ട്." else "Listening.", lang) { listen() }
                main.postDelayed(idleCheck, 15_000)
            }
        }
    }

    private var manualMute = false      // you switched the mic off with the bubble: it stays off until you tap again

    fun toggleMic() = main.post {
        if (!active) return@post
        lastActivity = SystemClock.uptimeMillis()
        if (manualMute || held) {                         // mic is off: switch it on, even in YouTube or a player
            manualMute = false
            ListenRules.overrideUntil = SystemClock.uptimeMillis() + 5 * 60_000
            if (held) resumeFromHold() else { if (Speaker.isSpeaking) Speaker.stop(); busy = false; listen() }
        } else {                                          // mic is on: switch it off
            manualMute = true
            ListenRules.overrideUntil = 0L
            if (Speaker.isSpeaking) Speaker.stop()
            held = true
            busy = false
            listener.destroy()
            JerryBus.changeState(JState.THINKING)
            Bubble.dim(true)
            JerryBus.heard("(mic off: tap the bubble to talk)")
            main.removeCallbacks(holdTick)
            main.postDelayed(holdTick, 1_500)
        }
    }

    fun micOn() = main.post {
        if (!active) return@post
        manualMute = false
        ListenRules.overrideUntil = SystemClock.uptimeMillis() + 60_000
        lastActivity = SystemClock.uptimeMillis()
        if (held) resumeFromHold()
        else {                                   // already awake (maybe stuck or talking): stop talking and listen afresh
            if (Speaker.isSpeaking) Speaker.stop()
            busy = false
            listen()
        }
    }

    /** While Jerry is listening and music or a video starts, switch the mic off (and air hand on) without waiting for the next turn. */
    private val mediaWatch = object : Runnable {
        override fun run() {
            if (!active) return
            VoiceLock.releaseIfIdle()
            if (!held && !busy && mediaHold()) listen()
            main.postDelayed(this, 2_000)
        }
    }

    private var held = false            // the mic is off because of a per-app rule or because media is playing
    private var airByMedia = false      // Jerry started air hand mode itself because media is playing

    /** Music or video is playing and you have not tapped the dot: keep the mic off. */
    private fun mediaHold(): Boolean =
        Prefs.flag(this, Prefs.MEDIA_AIR, true) && MediaGuard.mediaActive(this) &&
            SystemClock.uptimeMillis() >= ListenRules.overrideUntil

    private fun releaseAirIfMine() {
        if (airByMedia) { airByMedia = false; AirHandService.stop(this) }
    }
    private val holdTick = object : Runnable {
        override fun run() {
            if (!active || !held) return
            lastActivity = SystemClock.uptimeMillis()        // sitting quietly is not "idle"
            if (manualMute) main.postDelayed(this, 1_500)
            else if (!ListenRules.muted(this@JerryService) && !mediaHold()) { releaseAirIfMine(); resumeFromHold() }
            else main.postDelayed(this, 1_500)
        }
    }

    private fun resumeFromHold() {
        held = false
        Bubble.dim(false)
        main.removeCallbacks(holdTick)
        if (active) listen()
    }

    // ---- call notes: everything heard is written to a text file instead of being run as commands
    @Volatile private var notesOn = false
    private val notesBuf = StringBuilder()
    fun startNotes(): String {
        notesOn = true; notesBuf.setLength(0)
        notesBuf.append("Call notes, ").append(java.text.SimpleDateFormat("d MMM yyyy HH:mm", java.util.Locale.ENGLISH).format(java.util.Date())).append("\n\n")
        return "Taking notes. Put the call on speaker so I can hear it. Say stop notes when you are done."
    }
    fun stopNotes(): String {
        if (!notesOn) return "I'm not taking notes."
        notesOn = false
        val lines = notesBuf.lines().count { it.startsWith("[") }
        if (lines == 0) return "I didn't hear anything, so no notes were saved."
        val name = "call-notes-" + java.text.SimpleDateFormat("yyyy-MM-dd-HHmm", java.util.Locale.ENGLISH).format(java.util.Date()) + ".txt"
        return try {
            if (android.os.Build.VERSION.SDK_INT >= 29) {
                val v = android.content.ContentValues().apply {
                    put(android.provider.MediaStore.MediaColumns.DISPLAY_NAME, name); put(android.provider.MediaStore.MediaColumns.MIME_TYPE, "text/plain")
                    put(android.provider.MediaStore.MediaColumns.RELATIVE_PATH, android.os.Environment.DIRECTORY_DOCUMENTS + "/Jerry call notes")
                }
                val u = contentResolver.insert(android.provider.MediaStore.Files.getContentUri("external"), v)!!
                contentResolver.openOutputStream(u)!!.use { it.write(notesBuf.toString().toByteArray()) }
            } else java.io.File(android.os.Environment.getExternalStoragePublicDirectory(android.os.Environment.DIRECTORY_DOCUMENTS), "Jerry call notes").apply { mkdirs() }.let { java.io.File(it, name).writeText(notesBuf.toString()) }
            "Saved $lines lines in Documents, Jerry call notes."
        } catch (_: Throwable) { "I couldn't save the notes file." }
    }
    private fun noteHeard(text: String) {
        lastActivity = SystemClock.uptimeMillis()
        if (Regex("(?i)^\\s*(?:jerry[, ]+)?(?:stop|end|finish)\\s+(?:taking\\s+)?(?:call\\s+)?notes?\\s*$").matches(text)) {
            val m = stopNotes()
            speakThen(m, "en") { listen() }
            return
        }
        notesBuf.append("[").append(java.text.SimpleDateFormat("HH:mm:ss", java.util.Locale.ENGLISH).format(java.util.Date())).append("] ").append(text.trim()).append("\n")
        listen()
    }

    // Typing mode: after something was typed, two seconds with no speech -> leave typing mode and ask "Can I hit enter?"
    private val typingIdle = Runnable {
        if (!active || !Brain.typingActive()) return@Runnable
        brainExec.execute {
            val out = Brain.typingIdle()
            if (out.isNotBlank()) main.post { try { val j = JSONObject(out); if (j.optString("type") == "say") dispatch(j) } catch (_: Exception) {} }
        }
    }
    private fun armTypingIdle() { main.removeCallbacks(typingIdle); if (Brain.typingActive()) main.postDelayed(typingIdle, 2000L) }

    private fun listen() {
        if (!active) return
        busy = false
        armTypingIdle()
        lastActivity = SystemClock.uptimeMillis()
        val media = mediaHold()
        if (manualMute || media || ListenRules.muted(this)) {
            // a rule for this app (or playing media) says: do not listen now, so the video keeps its sound
            held = true
            listener.destroy()                   // let go of the speech recogniser: no mic use while held
            JerryBus.changeState(JState.THINKING)
            Bubble.dim(true)
            if (media && AirHandService.instance == null && AirHandService.start(this)) airByMedia = true
            JerryBus.heard(if (media) "(mic off while media plays: air hand is on, tap the dot to talk)"
                           else "(mic off while this plays: tap the orb to talk)")
            main.removeCallbacks(holdTick)
            main.postDelayed(holdTick, 1_500)
            return
        }
        held = false
        JerryBus.changeState(JState.LISTENING)
        if (Prefs.flag(this, Prefs.GBOARD_MIC, false) && !gboardOff && GboardDictation.available(this)) {
            // experimental: hear through Gboard's mic key; after two failures in a row go back to the normal ears
            listener.pause()
            GboardDictation.listen(this) { t ->
                main.post {
                    if (!active) return@post
                    when {
                        t == null -> { if (++gboardFails >= 2) gboardOff = true; JerryBus.heard("(Gboard mic not available, using the normal ears)"); listener.start(Prefs.lang(this)) }
                        t.isBlank() -> { gboardFails = 0; listen() }
                        else -> { gboardFails = 0; onFinal(t) }
                    }
                }
            }
            return
        }
        listener.start(Prefs.lang(this))
    }
    private var gboardFails = 0
    private var gboardOff = false

    // ---- rules and chained commands from learned skills
    private val chain = ArrayDeque<String>()

    private fun pushState() {
        val pkg = try { JerryAccessibilityService.instance?.foregroundPkg() ?: "" } catch (_: Exception) { "" }
        val i = registerReceiver(null, android.content.IntentFilter(android.content.Intent.ACTION_BATTERY_CHANGED))
        val lv = i?.getIntExtra(android.os.BatteryManager.EXTRA_LEVEL, -1) ?: -1
        val sc = i?.getIntExtra(android.os.BatteryManager.EXTRA_SCALE, 100) ?: 100
        val pct = if (lv >= 0 && sc > 0) lv * 100 / sc else 100
        Brain.setState(pkg, MediaGuard.mediaActive(this), pct)
    }

    private fun speakThen(text: String, lang: String, then: () -> Unit) {
        if (!active) return
        listener.pause()
        listener.warm()
        JerryBus.reply(text)
        JerryBus.changeState(JState.SPEAKING)
        Speaker.speak(this, text, lang) {
            lastActivity = SystemClock.uptimeMillis()
            if (active) then()
        }
    }

    /** Weather / call / message announcements while a session is open. */
    fun announce(text: String, lang: String) {
        if (busy || JerryBus.state != JState.LISTENING) {
            Speaker.speak(this, text, lang)       // queued after whatever is being said
            return
        }
        listener.pause()
        listener.warm()
        busy = true
        Speaker.speak(this, text, lang) { if (active) listen() }
    }

    // ------------------------------------------------------------ listener callbacks
    override fun onReady() {}
    override fun onPartial(text: String) { main.removeCallbacks(typingIdle); JerryBus.heard(text) }
    override fun onLevel(level: Float) { JerryBus.level = level }

    @Volatile private var awakeUntil = 0L

    /** While a video or song plays, Jerry ignores everything until it hears "Jerry". */
    override fun onFinal(text: String) {
        if (!active) return
        main.removeCallbacks(typingIdle)
        if (notesOn) { noteHeard(text); return }
        // what was heard may be partly Jerry's own voice: take Jerry's words out, then carry on with what is left
        brainExec.execute {
            val left = Brain.echoStrip(text).trim()
            main.post {
                if (!active) return@post
                if (left.isEmpty()) { JerryBus.heard("(that was my own voice)"); listen() } else heard(left)
            }
        }
    }

    private fun heard(text: String) {
        if (!active) return
        val now = SystemClock.uptimeMillis()
        if (Prefs.flag(this, Prefs.MEDIA_WAKE, true) && MediaGuard.mediaActive(this) && now > awakeUntil) {
            val woke = Regex("(?i)\\bjerry\\b|ജെറി").containsMatchIn(text)
            if (!woke) { JerryBus.heard("(playing: say \"Jerry\" first)"); listen(); return }   // not for Jerry: keep quietly listening
        }
        awakeUntil = now + 30_000                      // after "Jerry" the chat stays open for 30 s
        chain.clear()
        process(text)
    }

    private fun process(text: String) {
        if (!active) return
        awakeUntil = SystemClock.uptimeMillis() + 30_000
        busy = true
        lastActivity = SystemClock.uptimeMillis()
        JerryBus.commit(text)
        JerryBus.changeState(JState.THINKING)
        pushState()
        brainExec.execute {
            val r = Brain.handle(text)
            main.post { dispatch(r) }
        }
    }

    override fun onFatal(message: String) {
        if (!active) return
        speakThen(message, "en") { stopSelf() }
    }

    // ------------------------------------------------------------ what the brain decided
    private fun dispatch(r: JSONObject) {
        if (!active) return
        val say = r.optString("say")
        val lang = r.optString("lang", "en")
        when (r.optString("type")) {
            "say", "confirm" -> speakThen(say, lang) { listen() }
            "end" -> speakThen(say, lang) { stopSelf() }
            "execute" -> {
                r.optJSONArray("chain")?.let { arr -> chain.clear(); for (k in 0 until arr.length()) chain.addLast(arr.getString(k)) }
                execute(r.getJSONObject("action"), say, lang)
            }
            "screen" -> {
                if (r.optString("op") != "browse") Highlight.hide()
                screen(r.optString("op"), r.optString("target"))
            }
            "weather" -> WeatherFetcher.report(this, lang) { t -> main.post { speakThen(t, lang) { listen() } } }
            else -> listen()
        }
    }

    private fun screen(op: String, target: String) {
        val snap = try { JerryAccessibilityService.instance?.snapshot() } catch (_: Exception) { null }
        val label = if (snap != null) Apps.label(this, snap.pkg) else ""
        brainExec.execute {
            val out = Brain.handleScreen(op, target, snap?.json ?: "[]", label, snap?.ctx ?: "", snap?.pkg ?: "")
            main.post { dispatch(out) }
        }
    }

    private fun execute(a: JSONObject, say: String, lang: String) {
        val go = { Actions.run(this, a) { ok -> main.post { afterAction(a, ok, lang) } } }
        // Safe, quick actions happen first and the confirmation is spoken afterwards (no waiting for the voice).
        val quick = a.optString("kind") in setOf("scroll", "back", "home", "double_tap", "global", "open_app", "close_app", "autoscroll", "autoscroll_stop", "yt_pick", "ig_stop")
        if (quick && say.isNotBlank()) {
            if (a.optString("ok_say").isBlank()) a.put("ok_say", say)
            go()
        } else if (say.isNotBlank()) speakThen(say, lang) { go() } else go()
    }

    private fun afterAction(a: JSONObject, ok: Boolean, lang: String) {
        if (!active) return
        val kind = a.optString("kind")
        val needsScreenAccess = JerryAccessibilityService.instance == null && (
            kind in setOf("ui_click", "scroll", "back", "home", "double_tap", "global", "type", "ime_enter",
                "clear_text", "install", "click_any", "tap_rect", "autoscroll", "colors", "wa_call", "send_typed",
                "plan", "micam", "tap_at", "click_color", "mark", "shop_app", "dump_screen", "claude_type", "claude_limit", "ai_mode") ||
                (kind == "toggle" && a.optString("feature") !in setOf("torch", "dnd")))
        val note = Actions.takeNote()
        val noteLang = Actions.takeNoteLang()
        val noteKinds = setOf("health", "priv", "update_check", "update_install", "relay_call", "relay_play", "save_note", "shop", "phone_info", "speedtest", "location", "share_loc", "gallery", "send_media", "teach", "flow_step", "alarm_list", "shop_app", "ai_mode", "chat_show", "chat_close", "chat_history", "dump_screen", "gh_sync", "claude_type", "claude_limit", "lib_job", "lib_pick", "gmail_job", "insta", "ig_stop", "ig_log", "ig_clear", "ig_nonfollow")
        val useNote = note.isNotBlank() && (ok || kind in noteKinds)
        val msgLang = if (useNote && noteLang.isNotEmpty()) noteLang else lang
        val msg = when {
            useNote -> note
            ok -> a.optString("ok_say")
            needsScreenAccess -> if (lang == "ml") NEED_A11Y_ML else NEED_A11Y_EN
            else -> a.optString("fail_say")
        }
        val next = {
            when {
                ok && kind == "call" -> stopSelf()                     // can't listen during a call
                a.optString("then") == "browse" -> main.postDelayed({ if (active) screen("browse", "") }, 800)
                ok && chain.isNotEmpty() -> { val c = chain.removeFirst(); main.postDelayed({ if (active) process(c) }, 1_000) }
                else -> { chain.clear(); listen() }
            }
        }
        if (msg.isBlank()) next() else speakThen(msg, msgLang) { next() }
    }
}
