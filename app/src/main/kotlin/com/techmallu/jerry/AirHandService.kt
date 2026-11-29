package com.techmallu.jerry

import android.Manifest
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.Handler
import android.os.Looper
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.ImageProxy
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import androidx.lifecycle.LifecycleService
import com.google.mediapipe.framework.image.BitmapImageBuilder
import com.google.mediapipe.tasks.core.BaseOptions
import com.google.mediapipe.tasks.vision.core.ImageProcessingOptions
import com.google.mediapipe.tasks.vision.core.RunningMode
import com.google.mediapipe.tasks.vision.handlandmarker.HandLandmarker
import com.google.mediapipe.tasks.vision.handlandmarker.HandLandmarkerResult
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors
import kotlin.math.hypot

/**
 * Air hand mode. The front camera looks at your hand (on the phone, nothing is sent anywhere).
 * The cursor dot sits in the middle of the screen and does not move.
 *   index + middle finger up, ring + little folded -> click (at the cursor)
 *   fold the index finger                          -> scroll up until you unfold it
 *   fold the ring finger                           -> scroll down until you unfold it
 *   show the back of an open hand                  -> Back
 *   little, middle, ring fingers up, thumb touching index (OK sign) -> Home
 *   index, middle, ring up, thumb and little finger folded (hold) -> cursor mode on / off
 *      cursor mode: index finger moves the cursor up and down, ring finger moves it sideways, no scrolling;
 *      click, Back and Home still work. Same pose again (hold about 1 s) ends it.
 */
class AirHandService : LifecycleService() {
    companion object {
        const val ACTION_STOP = "com.techmallu.jerry.AIRHAND_STOP"
        private const val CHANNEL = "jerry_airhand"
        private const val NOTIF_ID = 78
        const val MODEL = "hand_landmarker.task"
        @Volatile var instance: AirHandService? = null

        fun modelPresent(ctx: Context): Boolean = try { ctx.assets.open(MODEL).close(); true } catch (_: Exception) { false }

        /** "" when it can start, otherwise the reason it can't. */
        fun problem(ctx: Context): String = when {
            ContextCompat.checkSelfPermission(ctx, Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED -> "camera permission"
            !modelPresent(ctx) -> "hand model"
            JerryAccessibilityService.instance == null -> "screen access"
            else -> ""
        }

        fun start(ctx: Context): Boolean {
            if (problem(ctx).isNotEmpty()) return false
            ContextCompat.startForegroundService(ctx, Intent(ctx, AirHandService::class.java))
            return true
        }

        fun stop(ctx: Context) { ctx.stopService(Intent(ctx, AirHandService::class.java)) }
    }

    private enum class G { NONE, SCROLL_UP, SCROLL_DOWN, CLICK, BACK, HOME, TOGGLE }

    private val main = Handler(Looper.getMainLooper())
    private val exec: ExecutorService = Executors.newSingleThreadExecutor()
    private var landmarker: HandLandmarker? = null
    private var cursor: AirCursor? = null
    private var provider: ProcessCameraProvider? = null

    // the cursor is fixed in the middle of the screen
    private val cx = 0.5f
    private val cy = 0.5f
    private var gesture = G.NONE
    private var gestureSince = 0L
    private var clicked = false
    private var lastScroll = 0L
    private var lastSeen = 0L
    private var lastGlobal = 0L

    // cursor mode: index, middle, ring up, thumb and little finger folded (hold) switches it on and off
    private var cursorMode = false
    private var curX = 0.5f
    private var curY = 0.5f
    private var armed = true

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        super.onStartCommand(intent, flags, startId)
        if (intent?.action == ACTION_STOP) { stopSelf(); return START_NOT_STICKY }
        try {
            val type = if (Build.VERSION.SDK_INT >= 30) ServiceInfo.FOREGROUND_SERVICE_TYPE_CAMERA else 0
            ServiceCompat.startForeground(this, NOTIF_ID, notification(), type)
        } catch (e: Exception) { stopSelf(); return START_NOT_STICKY }
        if (instance == null) { instance = this; begin() }
        return START_NOT_STICKY
    }

    override fun onDestroy() {
        instance = null
        try { provider?.unbindAll() } catch (_: Exception) {}
        try { landmarker?.close() } catch (_: Exception) {}
        cursor?.hide()
        exec.shutdownNow()
        super.onDestroy()
    }

    private fun notification(): Notification {
        val nm = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        if (Build.VERSION.SDK_INT >= 26) nm.createNotificationChannel(NotificationChannel(CHANNEL, "Air hand mode", NotificationManager.IMPORTANCE_LOW))
        val stop = PendingIntent.getService(this, 3, Intent(this, AirHandService::class.java).setAction(ACTION_STOP),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        return NotificationCompat.Builder(this, CHANNEL)
            .setSmallIcon(R.drawable.ic_stat_jerry)
            .setContentTitle("Air hand mode is on")
            .setContentText("The front camera is watching for your hand. Tap Stop to end.")
            .setOngoing(true)
            .addAction(0, "Stop", stop)
            .build()
    }

    private fun begin() {
        cursor = AirCursor(this).also { it.show(cx, cy) }
        try {
            val opts = HandLandmarker.HandLandmarkerOptions.builder()
                .setBaseOptions(BaseOptions.builder().setModelAssetPath(MODEL).build())
                .setNumHands(1)
                .setRunningMode(RunningMode.LIVE_STREAM)
                .setResultListener { res, _ -> onResult(res) }
                .setErrorListener { }
                .build()
            landmarker = HandLandmarker.createFromOptions(this, opts)
        } catch (e: Throwable) { stopSelf(); return }
        val f = ProcessCameraProvider.getInstance(this)
        f.addListener({
            try {
                val p = f.get(); provider = p
                val analysis = ImageAnalysis.Builder()
                    .setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST)
                    .setOutputImageFormat(ImageAnalysis.OUTPUT_IMAGE_FORMAT_RGBA_8888)
                    .build()
                analysis.setAnalyzer(exec) { img -> analyse(img) }
                p.unbindAll()
                p.bindToLifecycle(this, CameraSelector.DEFAULT_FRONT_CAMERA, analysis)
            } catch (e: Throwable) { stopSelf() }
        }, ContextCompat.getMainExecutor(this))
    }

    private fun analyse(img: ImageProxy) {
        try {
            val bmp = img.toBitmap()
            val mp = BitmapImageBuilder(bmp).build()
            val opt = ImageProcessingOptions.builder().setRotationDegrees(img.imageInfo.rotationDegrees).build()
            landmarker?.detectAsync(mp, opt, System.currentTimeMillis())
        } catch (_: Throwable) {
        } finally { img.close() }
    }

    // ------------------------------------------------------------ gestures
    private fun d(a: com.google.mediapipe.tasks.components.containers.NormalizedLandmark,
                  b: com.google.mediapipe.tasks.components.containers.NormalizedLandmark) =
        hypot((a.x() - b.x()).toDouble(), (a.y() - b.y()).toDouble()).toFloat()

    private fun onResult(res: HandLandmarkerResult) {
        val hands = res.landmarks()
        val now = System.currentTimeMillis()
        if (hands.isEmpty()) {
            if (now - lastSeen > 800) { gesture = G.NONE; clicked = false }
            return
        }
        lastSeen = now
        val lm = hands[0]
        val wrist = lm[0]
        // a finger is folded when its tip is nearer the wrist than its middle joint
        fun folded(tip: Int, pip: Int) = d(lm[tip], wrist) < d(lm[pip], wrist)
        val idx = folded(8, 6); val mid = folded(12, 10); val ring = folded(16, 14); val pinky = folded(20, 18)
        val size = d(lm[9], wrist).coerceAtLeast(0.01f)
        val pinch = d(lm[4], lm[8]) < 0.4f * size
        val thumbIn = d(lm[4], lm[9]) < 0.9f * size          // thumb tucked over the palm

        // back of the hand: the palm-side test flips with the hand, so combine the turn of the knuckles with left/right.
        // MediaPipe's left/right label assumes a mirrored picture, ours is not mirrored, so the label is swapped.
        val turn = (lm[5].x() - wrist.x()) * (lm[17].y() - wrist.y()) - (lm[5].y() - wrist.y()) * (lm[17].x() - wrist.x())
        val label = try { res.handedness().firstOrNull()?.firstOrNull()?.categoryName() ?: "" } catch (_: Throwable) { "" }
        val realRight = label == "Left"
        var back = if (realRight) turn > 0 else turn < 0
        if (Prefs.flag(this, Prefs.AIR_BACK_FLIP, false)) back = !back

        val g = when {
            pinch && !mid && !ring && !pinky -> G.HOME
            !idx && !mid && !ring && pinky && thumbIn -> G.TOGGLE
            idx && !mid && !ring && !pinky -> G.SCROLL_UP
            !idx && !mid && ring && pinky -> G.CLICK
            ring && !pinky && !idx && !mid -> G.SCROLL_DOWN
            !idx && !mid && !ring && !pinky && back -> G.BACK
            else -> G.NONE
        }
        if (g != gesture) { gesture = g; gestureSince = now; clicked = false }
        if (g != G.TOGGLE) armed = true

        // cursor mode: the index finger (while it is up) moves the cursor up and down, the ring finger (while up) moves it sideways.
        // The camera picture is not mirrored, so left/right is flipped unless the switch says otherwise.
        if (cursorMode && g != G.CLICK) {
            val k = 1.8f
            var moved = false
            if (!idx) { val ty = ((lm[8].y() - 0.5f) * k + 0.5f).coerceIn(0f, 1f); curY += (ty - curY) * 0.4f; moved = true }
            if (!ring) {
                val flip = Prefs.flag(this, Prefs.AIR_CURSOR_FLIP, false)
                val rx = if (flip) lm[16].x() else 1f - lm[16].x()
                val tx = ((rx - 0.5f) * k + 0.5f).coerceIn(0f, 1f); curX += (tx - curX) * 0.4f; moved = true
            }
            if (moved) { val x = curX; val y = curY; main.post { cursor?.move(x, y, false) } }
        }
        if (g == G.NONE) return

        val held = now - gestureSince
        when (g) {
            G.TOGGLE -> if (armed && !clicked && held >= (if (cursorMode) 900 else 600)) {
                clicked = true; armed = false
                cursorMode = !cursorMode
                curX = cx; curY = cy
                main.post { cursor?.move(cx, cy, true) }          // green flash = mode changed; the dot sits in the middle again
            }
            G.CLICK -> if (held >= 250 && !clicked) {
                clicked = true
                val x = curX; val y = curY
                main.post { cursor?.move(x, y, true); JerryAccessibilityService.instance?.tapNorm(x, y) }
            }
            G.BACK, G.HOME -> if (held >= 450 && !clicked && now - lastGlobal >= 1_200) {
                clicked = true; lastGlobal = now
                val home = g == G.HOME
                main.post { val svc = JerryAccessibilityService.instance; if (home) svc?.home() else svc?.back() }
            }
            G.SCROLL_UP, G.SCROLL_DOWN -> if (!cursorMode && held >= 200 && now - lastScroll >= 750) {
                lastScroll = now
                val dir = if (g == G.SCROLL_UP) "up" else "down"
                main.post { JerryAccessibilityService.instance?.swipe(dir) }
            }
            else -> {}
        }
    }
}
