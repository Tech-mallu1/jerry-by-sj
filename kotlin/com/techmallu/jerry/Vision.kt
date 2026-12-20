package com.techmallu.jerry

import android.app.Activity
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.graphics.Bitmap
import android.graphics.PixelFormat
import android.hardware.display.DisplayManager
import android.hardware.display.VirtualDisplay
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioPlaybackCaptureConfiguration
import android.media.AudioRecord
import android.media.Image
import android.media.ImageReader
import android.media.projection.MediaProjection
import android.media.projection.MediaProjectionManager
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.HandlerThread
import android.os.IBinder
import android.os.Looper
import android.os.ParcelFileDescriptor
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import java.io.File

/**
 * Jerry's live eyes. Android streams the screen to Jerry (screen capture, you accept once per start); Jerry keeps the newest frame.
 * - [bitmap]: the newest frame at full size (replaces the one-per-second accessibility screenshot while it is on)
 * - [settle]: wait until the screen stops changing, instead of a fixed sleep; also tells whether a tap changed anything
 * - [remember]/[find]: pictures of buttons Jerry has tapped before, to find them again by looks when text can't be read
 * Taps themselves still go through the accessibility service: screen capture can only look.
 */
object Vision {
    @Volatile var on = false
    private var proj: MediaProjection? = null
    private var reader: ImageReader? = null
    private var vd: VirtualDisplay? = null
    private var thread: HandlerThread? = null
    private val lock = Any()
    private var img: Image? = null
    @Volatile private var sig: IntArray? = null
    private var lastHash = 0L
    @Volatile private var lastSettled = 0L
    var w = 0; var h = 0
    private const val G = 24                      // the signature is a 24 x 24 grey picture

    fun ask(ctx: Context) {
        ctx.startActivity(Intent(ctx, VisionPermActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    }

    fun stop(ctx: Context) { ctx.stopService(Intent(ctx, VisionService::class.java)); release() }

    internal fun begin(ctx: Context, p: MediaProjection) {
        release()
        proj = p
        val dm = ctx.resources.displayMetrics
        w = dm.widthPixels; h = dm.heightPixels
        val t = HandlerThread("jerry-vision").also { it.start() }
        thread = t
        val hd = Handler(t.looper)
        try { p.registerCallback(object : MediaProjection.Callback() { override fun onStop() { release() } }, hd) } catch (_: Throwable) {}
        val r = ImageReader.newInstance(w, h, PixelFormat.RGBA_8888, 3)
        r.setOnImageAvailableListener({ rd ->
            val im = try { rd.acquireLatestImage() } catch (_: Throwable) { null } ?: return@setOnImageAvailableListener
            val now = System.nanoTime()
            if (now - lastHash > 60_000_000L) { lastHash = now; sig = sample(im) }
            synchronized(lock) { try { img?.close() } catch (_: Throwable) {}; img = im }
        }, hd)
        reader = r
        vd = p.createVirtualDisplay("jerry-eyes", w, h, dm.densityDpi, DisplayManager.VIRTUAL_DISPLAY_FLAG_AUTO_MIRROR, r.surface, null, hd)
        on = true
    }

    internal fun release() {
        on = false
        try { vd?.release() } catch (_: Throwable) {}
        try { reader?.close() } catch (_: Throwable) {}
        try { proj?.stop() } catch (_: Throwable) {}
        synchronized(lock) { try { img?.close() } catch (_: Throwable) {}; img = null }
        try { thread?.quitSafely() } catch (_: Throwable) {}
        vd = null; reader = null; proj = null; thread = null; sig = null
    }

    private fun sample(im: Image): IntArray {
        val p = im.planes[0]; val b = p.buffer; val rs = p.rowStride; val ps = p.pixelStride
        val out = IntArray(G * G)
        for (gy in 0 until G) for (gx in 0 until G) {
            val x = gx * w / G + w / (2 * G); val y = gy * h / G + h / (2 * G)
            val o = y * rs + x * ps
            if (o + 2 < b.limit()) out[gy * G + gx] = ((b.get(o).toInt() and 0xff) * 3 + (b.get(o + 1).toInt() and 0xff) * 6 + (b.get(o + 2).toInt() and 0xff)) / 10
        }
        return out
    }

    /** The newest frame, full size, or null when live view is off. Same size as the screen, so coordinates match taps. */
    fun bitmap(): Bitmap? {
        if (!on) return null
        synchronized(lock) {
            val im = img ?: return null
            return try {
                val p = im.planes[0]
                val full = Bitmap.createBitmap(p.rowStride / p.pixelStride, h, Bitmap.Config.ARGB_8888)
                p.buffer.rewind(); full.copyPixelsFromBuffer(p.buffer)
                if (full.width == w) full else Bitmap.createBitmap(full, 0, 0, w, h).also { full.recycle() }
            } catch (_: Throwable) { null }
        }
    }

    private fun differs(a: IntArray?, b: IntArray?): Boolean {
        if (a == null || b == null) return false
        var n = 0
        for (i in a.indices) if (kotlin.math.abs(a[i] - b[i]) > 18) n++
        return n >= 5
    }

    /** Waits until the screen has changed and then stopped changing. Returns true if it changed at all (false: nothing happened). */
    fun settle(maxMs: Long, changeWaitMs: Long = 900, stableMs: Long = 450, minMs: Long = 0): Boolean {
        if (!on) { sleep(maxMs); return true }
        val t0 = System.currentTimeMillis(); val base = sig
        var changed = false
        var last = base; var lastMove = t0
        while (System.currentTimeMillis() - t0 < maxMs) {
            sleep(70)
            val cur = sig
            if (differs(last, cur)) { changed = true; last = cur; lastMove = System.currentTimeMillis() }
            val now = System.currentTimeMillis()
            if (!changed && now - t0 > changeWaitMs && now - t0 >= minMs) return false
            if (changed && now - lastMove > stableMs && now - t0 >= minMs) { lastSettled = now; return true }
        }
        return changed
    }

    /** A drop-in for Thread.sleep in the app-driving flows: leaves early once the screen has settled. */
    fun pause(ms: Long) {
        if (!on || ms < 700) { sleep(ms); return }
        if (System.currentTimeMillis() - lastSettled < 600) { sleep(120); return }          // a checked tap has just waited for the screen
        val ch = settle(ms, changeWaitMs = ms / 3 + 500, stableMs = 500, minMs = ms / 6)
        if (!ch) { /* nothing changed: the old fixed wait would have been spent anyway, keep a short one */ sleep(150) }
    }

    /** Tap and check that the screen reacted; one retry if it did not. Returns false when nothing reacted twice. */
    fun tapChecked(x: Int, y: Int, ms: Long = 90): Boolean {
        val svc = JerryAccessibilityService.instance ?: return false
        svc.pressAt(x, y, ms)
        if (!on) return true
        if (settle(2500)) return true
        svc.pressAt(x, y, ms)
        return settle(2500)
    }

    private fun sleep(ms: Long) { try { Thread.sleep(ms) } catch (_: InterruptedException) {} }

    // ------------------------------------------------------------------ buttons remembered by their looks
    private fun dir(ctx: Context) = File(ctx.filesDir, "vision").also { it.mkdirs() }
    private fun key(label: String) = label.lowercase().replace(Regex("[^a-z0-9]+"), "_").trim('_').take(40)

    /** Keep a picture of the button (screen box b) that was just tapped by [label]. */
    fun remember(ctx: Context, label: String, b: IntArray) {
        if (!on || b.size != 4 || b[2] - b[0] < 20 || b[3] - b[1] < 20) return
        try {
            val f = File(dir(ctx), key(label) + ".png")
            if (f.exists()) return
            val fr = bitmap() ?: return
            val r = android.graphics.Rect(b[0].coerceAtLeast(0), b[1].coerceAtLeast(0), b[2].coerceAtMost(fr.width), b[3].coerceAtMost(fr.height))
            if (r.width() < 12 || r.height() < 12) return
            f.outputStream().use { Bitmap.createBitmap(fr, r.left, r.top, r.width(), r.height()).compress(Bitmap.CompressFormat.PNG, 100, it) }
            val all = dir(ctx).listFiles()?.sortedBy { it.lastModified() } ?: return
            if (all.size > 200) all.take(all.size - 200).forEach { it.delete() }
        } catch (_: Throwable) {}
    }

    private fun gray(b: Bitmap, scale: Int): Pair<IntArray, IntArray> {
        val s = Bitmap.createScaledBitmap(b, (b.width / scale).coerceAtLeast(1), (b.height / scale).coerceAtLeast(1), true)
        val px = IntArray(s.width * s.height); s.getPixels(px, 0, s.width, 0, 0, s.width, s.height)
        return IntArray(px.size) { ((px[it] shr 16 and 0xff) * 3 + (px[it] shr 8 and 0xff) * 6 + (px[it] and 0xff)) / 10 } to intArrayOf(s.width, s.height)
    }

    /** Where on screen the remembered picture of [label] is now (box in screen pixels), or null. Normalised cross-correlation on a shrunken copy. */
    fun find(ctx: Context, label: String): IntArray? {
        val f = File(dir(ctx), key(label) + ".png")
        val fr = bitmap() ?: return null
        if (!f.exists()) return null
        return try {
            val tpl = android.graphics.BitmapFactory.decodeFile(f.path) ?: return null
            val sc = 4
            val (g, gs) = gray(fr, sc); val (t, ts) = gray(tpl, sc)
            if (ts[0] < 3 || ts[1] < 3 || ts[0] >= gs[0] || ts[1] >= gs[1]) return null
            val tn = t.size; val tm = t.sum().toDouble() / tn
            var tv = 0.0; for (v in t) tv += (v - tm) * (v - tm)
            if (tv < 1.0) return null
            var best = -1.0; var bx = 0; var by = 0
            var y = 0
            while (y <= gs[1] - ts[1]) {
                var x = 0
                while (x <= gs[0] - ts[0]) {
                    var sum = 0.0
                    for (j in 0 until ts[1]) for (i in 0 until ts[0]) sum += g[(y + j) * gs[0] + x + i]
                    val gm = sum / tn
                    var num = 0.0; var gv = 0.0
                    for (j in 0 until ts[1]) for (i in 0 until ts[0]) { val a = g[(y + j) * gs[0] + x + i] - gm; val b = t[j * ts[0] + i] - tm; num += a * b; gv += a * a }
                    val ncc = if (gv > 1.0) num / Math.sqrt(gv * tv) else -1.0
                    if (ncc > best) { best = ncc; bx = x; by = y }
                    x += 2
                }
                y += 2
            }
            if (best < 0.82) null else intArrayOf(bx * sc, by * sc, (bx + ts[0]) * sc, (by + ts[1]) * sc)
        } catch (_: Throwable) { null }
    }

    // ------------------------------------------------------------------ hearing what the phone plays (experimental)
    /** Records [seconds] of the sound apps play (needs live view on; many apps and calls block it) and turns it into text. */
    fun hear(ctx: Context, seconds: Int, cb: (String?) -> Unit) {
        val p = proj
        if (!on || p == null || Build.VERSION.SDK_INT < 29) { cb(null); return }
        Thread {
            try {
                val cfg = AudioPlaybackCaptureConfiguration.Builder(p).addMatchingUsage(AudioAttributes.USAGE_MEDIA).addMatchingUsage(AudioAttributes.USAGE_GAME).build()
                val fmt = AudioFormat.Builder().setEncoding(AudioFormat.ENCODING_PCM_16BIT).setSampleRate(16000).setChannelMask(AudioFormat.CHANNEL_IN_MONO).build()
                val min = AudioRecord.getMinBufferSize(16000, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
                val ar = AudioRecord.Builder().setAudioFormat(fmt).setBufferSizeInBytes(min * 4).setAudioPlaybackCaptureConfig(cfg).build()
                val out = java.io.ByteArrayOutputStream(); val buf = ByteArray(min)
                ar.startRecording()
                val end = System.currentTimeMillis() + seconds * 1000L
                while (System.currentTimeMillis() < end) { val n = ar.read(buf, 0, buf.size); if (n > 0) out.write(buf, 0, n) }
                ar.stop(); ar.release()
                val pcm = out.toByteArray()
                if (pcm.none { it.toInt() != 0 }) { cb(""); return@Thread }
                Handler(Looper.getMainLooper()).post { recognise(ctx, pcm, cb) }
            } catch (_: Throwable) { cb(null) }
        }.start()
    }

    private fun recognise(ctx: Context, pcm: ByteArray, cb: (String?) -> Unit) {
        try {
            val pipe = ParcelFileDescriptor.createPipe()
            Thread { try { ParcelFileDescriptor.AutoCloseOutputStream(pipe[1]).use { it.write(pcm) } } catch (_: Exception) {} }.start()
            val r = Recog.create(ctx)
            val lang = if (Prefs.str(ctx, Prefs.LAST_LANG, "ml") == "en") "en-IN" else "ml-IN"
            val it = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
                putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                putExtra(RecognizerIntent.EXTRA_LANGUAGE, lang)
                putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE, pipe[0])
                putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE_CHANNEL_COUNT, 1)
                putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE_ENCODING, AudioFormat.ENCODING_PCM_16BIT)
                putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE_SAMPLING_RATE, 16000)
            }
            r.setRecognitionListener(object : RecognitionListener {
                override fun onReadyForSpeech(p: Bundle?) {}
                override fun onBeginningOfSpeech() {}
                override fun onRmsChanged(v: Float) {}
                override fun onBufferReceived(b: ByteArray?) {}
                override fun onEndOfSpeech() {}
                override fun onEvent(t: Int, p: Bundle?) {}
                override fun onPartialResults(p: Bundle?) {}
                override fun onResults(res: Bundle?) { cb(res?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull() ?: ""); try { r.destroy() } catch (_: Exception) {} }
                override fun onError(e: Int) { cb(""); try { r.destroy() } catch (_: Exception) {} }
            })
            r.startListening(it)
        } catch (_: Throwable) { cb(null) }
    }
}

/** Foreground service that owns the screen-capture session (Android requires one). */
class VisionService : Service() {
    override fun onBind(i: Intent?): IBinder? = null
    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val nm = getSystemService(NOTIFICATION_SERVICE) as NotificationManager
        if (Build.VERSION.SDK_INT >= 26) nm.createNotificationChannel(NotificationChannel("jerry_vision", "Jerry live screen", NotificationManager.IMPORTANCE_LOW))
        val stop = android.app.PendingIntent.getService(this, 7, Intent(this, VisionService::class.java).setAction("STOP"), android.app.PendingIntent.FLAG_IMMUTABLE)
        val n = Notification.Builder(this, "jerry_vision").setSmallIcon(android.R.drawable.ic_menu_view).setContentTitle("Jerry is watching the screen")
            .setContentText("Tap Stop to turn it off").addAction(Notification.Action.Builder(android.graphics.drawable.Icon.createWithResource(this, android.R.drawable.ic_media_pause), "Stop", stop).build()).build()
        if (intent?.action == "STOP") { Vision.release(); stopSelf(); return START_NOT_STICKY }
        if (Build.VERSION.SDK_INT >= 29) startForeground(77, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION) else startForeground(77, n)
        val code = intent?.getIntExtra("code", Activity.RESULT_CANCELED) ?: Activity.RESULT_CANCELED
        @Suppress("DEPRECATION") val data: Intent? = intent?.getParcelableExtra("data")
        if (code != Activity.RESULT_OK || data == null) { stopSelf(); return START_NOT_STICKY }
        val mpm = getSystemService(MEDIA_PROJECTION_SERVICE) as MediaProjectionManager
        try { Vision.begin(this, mpm.getMediaProjection(code, data)) } catch (_: Throwable) { stopSelf() }
        return START_NOT_STICKY
    }
    override fun onDestroy() { Vision.release(); super.onDestroy() }
}

/** Shows Android's "start recording or casting?" question, then starts the service. Invisible otherwise. */
class VisionPermActivity : Activity() {
    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        val mpm = getSystemService(MEDIA_PROJECTION_SERVICE) as MediaProjectionManager
        @Suppress("DEPRECATION") startActivityForResult(mpm.createScreenCaptureIntent(), 77)
    }
    @Deprecated("Deprecated in Java")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (resultCode == RESULT_OK && data != null)
            startForegroundService(Intent(this, VisionService::class.java).putExtra("code", resultCode).putExtra("data", data))
        finish()
    }
}
