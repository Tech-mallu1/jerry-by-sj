package com.techmallu.jerry

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.BatteryManager
import android.os.Build
import android.os.IBinder
import android.os.SystemClock
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import org.json.JSONObject
import org.vosk.LibVosk
import org.vosk.LogLevel
import org.vosk.Model
import org.vosk.Recognizer
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.util.zip.ZipInputStream

/**
 * "Jerry" / "eda Jerry": a small offline speech model (Vosk) listens for just that phrase while Jerry is not already listening.
 * Nothing leaves the phone while it waits. The model (about 40 MB) is downloaded once, when you switch the wake word on.
 */
object WakeWord {
    private const val NAME = "vosk-model-small-en-us-0.15"
    private const val URL_ZIP = "https://alphacephei.com/vosk/models/$NAME.zip"

    fun modelDir(ctx: Context) = File(ctx.filesDir, NAME)
    fun ready(ctx: Context) = File(modelDir(ctx), "am").exists()
    fun enabled(ctx: Context) = Prefs.flag(ctx, Prefs.WAKE_WORD, false)

    // ---- extra wake terms: names (letters and spaces, English sounds) that wake Jerry like "Jerry" does
    fun terms(ctx: Context): List<String> = Prefs.str(ctx, "wake_terms", "").split("|").map { it.trim() }.filter { it.isNotEmpty() }
    private fun clean(t: String) = t.lowercase().replace(Regex("[^a-z ]"), " ").trim().replace(Regex("\\s+"), " ")
    /** Returns null when added, or the reason it was refused. */
    fun addTerm(ctx: Context, raw: String): String? {
        val t = clean(raw)
        if (t.length < 3) return "Use at least 3 letters a to z (the wake model is English)."
        if (t.split(" ").size > 3) return "Keep it to three words or fewer."
        val all = terms(ctx)
        if (t == "jerry" || all.contains(t)) return "That is already a wake word."
        if (all.size >= 8) return "Eight extra wake words is the limit."
        Prefs.setStr(ctx, "wake_terms", (all + t).joinToString("|")); restart(ctx); return null
    }
    fun removeTerm(ctx: Context, raw: String): Boolean {
        val t = clean(raw); val all = terms(ctx)
        if (!all.contains(t)) return false
        Prefs.setStr(ctx, "wake_terms", (all - t).joinToString("|")); restart(ctx); return true
    }
    private fun restart(ctx: Context) { try { ctx.stopService(Intent(ctx, WakeWordService::class.java)) } catch (_: Throwable) {}; android.os.Handler(android.os.Looper.getMainLooper()).postDelayed({ apply(ctx) }, 600) }
    /** The word list the recogniser may hear. */
    fun grammar(ctx: Context): String = org.json.JSONArray((listOf("jerry") + terms(ctx) + "[unk]")).toString()
    /** Matches "jerry" or any extra term as whole words. */
    fun matcher(ctx: Context): Regex = Regex("\\b(?:" + (listOf("jerry") + terms(ctx)).joinToString("|") { w -> w.split(" ").joinToString("\\s+") { Regex.escape(it) } } + ")\\b")

    /** Start or stop the listening service to match the setting (and the model being there). */
    fun apply(ctx: Context) {
        try {
            if (enabled(ctx) && ready(ctx)) ContextCompat.startForegroundService(ctx, Intent(ctx, WakeWordService::class.java))
            else ctx.stopService(Intent(ctx, WakeWordService::class.java))
        } catch (_: Throwable) {}
    }

    /** Downloads and unpacks the model on a background thread. [say] gets short progress words; [done] true when it is ready. */
    fun download(ctx: Context, say: (String) -> Unit, done: (Boolean) -> Unit) {
        Thread {
            var ok = false
            var c: HttpURLConnection? = null
            val tmp = File(ctx.cacheDir, "$NAME.zip")
            try {
                c = (URL(URL_ZIP).openConnection() as HttpURLConnection).apply { connectTimeout = 15_000; readTimeout = 30_000 }
                val total = c.contentLength.toLong().coerceAtLeast(1)
                var got = 0L; var lastPct = -1
                c.inputStream.use { ins -> tmp.outputStream().use { out ->
                    val buf = ByteArray(64 * 1024)
                    while (true) {
                        val n = ins.read(buf); if (n < 0) break
                        out.write(buf, 0, n); got += n
                        val pct = (got * 100 / total).toInt() / 10 * 10
                        if (pct != lastPct) { lastPct = pct; say("Downloading the wake-word model: $pct%") }
                    }
                } }
                say("Unpacking...")
                val root = ctx.filesDir.canonicalFile
                ZipInputStream(tmp.inputStream().buffered()).use { zin ->
                    while (true) {
                        val e = zin.nextEntry ?: break
                        val f = File(root, e.name).canonicalFile
                        if (!f.path.startsWith(root.path + File.separator)) continue          // never write outside Jerry's folder
                        if (e.isDirectory) f.mkdirs() else { f.parentFile?.mkdirs(); f.outputStream().use { zin.copyTo(it) } }
                    }
                }
                ok = ready(ctx)
            } catch (_: Throwable) { ok = false }
            finally { try { c?.disconnect() } catch (_: Throwable) {}; tmp.delete() }
            done(ok)
        }.also { it.isDaemon = true }.start()
    }
}

class WakeWordService : Service() {
    @Volatile private var run = false
    private var thread: Thread? = null
    @Volatile private var quietUntil = 0L

    override fun onBind(i: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val n = notification()
        if (Build.VERSION.SDK_INT >= 29) startForeground(78, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE) else startForeground(78, n)
        Bubble.show(this)                                   // the transparent mic bubble stays on screen while the wake word is on
        if (!run) { run = true; thread = Thread { loop() }.also { it.isDaemon = true; it.start() } }
        return START_STICKY
    }

    override fun onDestroy() { run = false; if (!JerryService.isActive()) Bubble.hide(); super.onDestroy() }

    private fun notification(): Notification {
        val nm = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        if (Build.VERSION.SDK_INT >= 26) nm.createNotificationChannel(NotificationChannel("jerry_wake", "Jerry wake word", NotificationManager.IMPORTANCE_MIN))
        val open = PendingIntent.getActivity(this, 3, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        return NotificationCompat.Builder(this, "jerry_wake").setSmallIcon(R.drawable.ic_stat_jerry)
            .setContentTitle("Jerry is listening for his name").setContentText("Say \"Jerry\" or \"eda Jerry\" to wake me").setContentIntent(open)
            .setOngoing(true).setPriority(NotificationCompat.PRIORITY_MIN).build()
    }

    /** Not while Jerry is already listening, during a call, or (if chosen) when not charging: the mic is not ours then. */
    private fun mustWait(): Boolean {
        if (SystemClock.uptimeMillis() < quietUntil) return true
        if (JerryService.isActive()) return true
        if (ListenRules.strictPlayerMuted(this)) return true          // video / music player in front: the mic stays shut
        val am = getSystemService(Context.AUDIO_SERVICE) as AudioManager
        if (am.mode != AudioManager.MODE_NORMAL) return true
        if (Prefs.flag(this, Prefs.WAKE_CHARGING, false)) {
            val bm = getSystemService(Context.BATTERY_SERVICE) as BatteryManager
            if (!bm.isCharging) return true
        }
        return false
    }

    private fun openMic(): AudioRecord? = try {
        val min = AudioRecord.getMinBufferSize(16000, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
        val r = AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION, 16000, AudioFormat.CHANNEL_IN_MONO,
            AudioFormat.ENCODING_PCM_16BIT, maxOf(min, 8000) * 2)
        if (r.state == AudioRecord.STATE_INITIALIZED) { r.startRecording(); r } else { r.release(); null }
    } catch (_: Throwable) { null }

    private fun loop() {
        if (!WakeWord.ready(this)) { stopSelf(); return }
        var model: Model? = null
        var rec: Recognizer? = null
        var ar: AudioRecord? = null
        try {
            LibVosk.setLogLevel(LogLevel.WARNINGS)
            model = Model(WakeWord.modelDir(this).absolutePath)
            rec = Recognizer(model, 16000f, WakeWord.grammar(this))      // "eda Jerry" / "Jerry" and your extra terms: other words are just [unk]
            val wakeRx = WakeWord.matcher(this)
            val buf = ShortArray(1600)                                  // 100 ms
            while (run) {
                if (mustWait()) {
                    if (ar != null) { try { ar.stop(); ar.release() } catch (_: Throwable) {}; ar = null; rec.reset() }
                    Thread.sleep(1_200); continue
                }
                if (ar == null) { ar = openMic(); if (ar == null) { Thread.sleep(2_000); continue } }
                val n = ar.read(buf, 0, buf.size)
                if (n <= 0) { Thread.sleep(40); continue }
                val text = if (rec.acceptWaveForm(buf, n)) JSONObject(rec.result).optString("text")
                           else JSONObject(rec.partialResult).optString("partial")
                if (wakeRx.containsMatchIn(text)) {
                    rec.reset()
                    MediaGuard.note()                                     // "Jerry" heard: whatever pauses now (the mic taking focus) is put right back at once
                    val cmd = captureCommand(model, ar, buf, wakeRx)             // "Jerry open YouTube": take the rest of the sentence now
                    quietUntil = SystemClock.uptimeMillis() + 4_000
                    wake(cmd)
                }
            }
        } catch (_: Throwable) {
        } finally {
            try { ar?.stop(); ar?.release() } catch (_: Throwable) {}
            try { rec?.close() } catch (_: Throwable) {}
            try { model?.close() } catch (_: Throwable) {}
        }
    }

    /** After the name: a second, free-vocabulary recogniser listens up to 6 s for the command and returns it ("" if none). */
    private fun captureCommand(model: Model, ar: AudioRecord, buf: ShortArray, wakeRx: Regex): String {
        var free: Recognizer? = null
        try {
            free = Recognizer(model, 16000f)
            val end = SystemClock.uptimeMillis() + 6_000
            var last = ""
            var spoke = 0L
            while (run && SystemClock.uptimeMillis() < end) {
                val n = ar.read(buf, 0, buf.size)
                if (n <= 0) continue
                if (free.acceptWaveForm(buf, n)) { last = JSONObject(free.result).optString("text"); break }
                val part = JSONObject(free.partialResult).optString("partial")
                if (part.isNotEmpty()) { last = part; spoke = SystemClock.uptimeMillis() }
                else if (spoke == 0L && SystemClock.uptimeMillis() > end - 4_500) break      // nothing said after the name
            }
            if (last.isEmpty()) last = JSONObject(free.finalResult).optString("text")
            return last.replace(Regex("^(?:(?:hey|eda|a) )?(?:" + wakeRx.pattern.removePrefix("\\b(?:").removeSuffix(")\\b") + ")\\s*"), "").trim()
        } catch (_: Throwable) {
            return ""
        } finally {
            try { free?.close() } catch (_: Throwable) {}
        }
    }

    private fun wake(cmd: String) {
        val i = Intent(this, JerryService::class.java).putExtra("cmd", cmd)
        try { ContextCompat.startForegroundService(this, i) }
        catch (_: Throwable) { Priv.su("am start-foreground-service -n $packageName/.JerryService --es cmd '${cmd.replace("'", "")}'") }   // root is not held back by background limits
    }

    private val JERRY = Regex("\\bjerry\\b")
}
