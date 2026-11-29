package com.techmallu.jerry

import android.Manifest
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.MediaStore
import android.view.Gravity
import android.view.WindowManager
import android.widget.FrameLayout
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageCapture
import androidx.camera.core.ImageCaptureException
import androidx.camera.core.Preview
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.video.FallbackStrategy
import androidx.camera.video.MediaStoreOutputOptions
import androidx.camera.video.Quality
import androidx.camera.video.QualitySelector
import androidx.camera.video.Recorder
import androidx.camera.video.Recording
import androidx.camera.video.VideoCapture
import androidx.camera.video.VideoRecordEvent
import androidx.camera.view.PreviewView
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * Jerry's own camera. Xiaomi's camera app hides its buttons from accessibility, so instead of
 * trying to click them Jerry takes the photo / records the video itself.
 * Video has no sound on purpose: the microphone belongs to Jerry's listening.
 */
class JerryCameraActivity : AppCompatActivity() {

    companion object {
        @Volatile var instance: JerryCameraActivity? = null
        private var pending: Pair<String, (Boolean) -> Unit>? = null
        private val main = Handler(Looper.getMainLooper())

        /** Run a camera command. [done] is called once with success/failure. */
        fun send(ctx: Context, cmd: String, done: (Boolean) -> Unit) {
            var called = false
            val once: (Boolean) -> Unit = { ok -> if (!called) { called = true; main.post { done(ok) } } }
            main.postDelayed({ once(false) }, 15_000)
            val act = instance
            if (act != null) {
                act.exec(cmd, once)
                // bring it to the front if something else is showing
                ctx.startActivity(
                    Intent(ctx, JerryCameraActivity::class.java)
                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_REORDER_TO_FRONT or Intent.FLAG_ACTIVITY_SINGLE_TOP)
                )
                return
            }
            if (cmd == "stop_video" || cmd == "switch") { once(false); return }
            pending = cmd to once
            try {
                ctx.startActivity(Intent(ctx, JerryCameraActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            } catch (_: Exception) {
                pending = null; once(false)
            }
        }
    }

    private lateinit var preview: PreviewView
    private lateinit var info: TextView
    private var provider: ProcessCameraProvider? = null
    private var imageCapture: ImageCapture? = null
    private var videoCapture: VideoCapture<Recorder>? = null
    private var recording: Recording? = null
    private var front = false
    private var bound = false
    private val waiting = ArrayList<Pair<String, (Boolean) -> Unit>>()

    @Suppress("DEPRECATION")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        preview = PreviewView(this)
        info = TextView(this).apply {
            textSize = 14f; setTextColor(0xFFFFFFFF.toInt()); setBackgroundColor(0x88000000.toInt())
            setPadding(24, 14, 24, 14); gravity = Gravity.CENTER
            text = "Jerry camera. Say: take photo, selfie, switch camera, record video."
        }
        val root = FrameLayout(this)
        root.addView(preview, FrameLayout.LayoutParams(-1, -1))
        root.addView(info, FrameLayout.LayoutParams(-1, -2, Gravity.TOP))
        setContentView(root)
        instance = this
        pending?.let { waiting.add(it); pending = null }
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) bind()
        else ActivityCompat.requestPermissions(this, arrayOf(Manifest.permission.CAMERA), 21)
    }

    override fun onRequestPermissionsResult(code: Int, perms: Array<out String>, res: IntArray) {
        super.onRequestPermissionsResult(code, perms, res)
        if (res.isNotEmpty() && res[0] == PackageManager.PERMISSION_GRANTED) bind()
        else { info.text = "Camera permission is needed."; failWaiting() }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
    }

    private fun failWaiting() {
        for ((_, d) in waiting) d(false)
        waiting.clear()
    }

    private fun bind() {
        val f = ProcessCameraProvider.getInstance(this)
        f.addListener({
            try {
                provider = f.get()
                rebind()
            } catch (e: Exception) {
                info.text = "Couldn't start the camera."
                failWaiting()
            }
        }, ContextCompat.getMainExecutor(this))
    }

    private fun rebind() {
        val p = provider ?: return
        p.unbindAll()
        val pv = Preview.Builder().build().also { it.setSurfaceProvider(preview.surfaceProvider) }
        val ic = ImageCapture.Builder().setCaptureMode(ImageCapture.CAPTURE_MODE_MINIMIZE_LATENCY).build()
        val recorder = Recorder.Builder().setQualitySelector(QualitySelector.from(Quality.HD, FallbackStrategy.lowerQualityOrHigherThan(Quality.SD))).build()
        val vc = VideoCapture.withOutput(recorder)
        val sel = if (front) CameraSelector.DEFAULT_FRONT_CAMERA else CameraSelector.DEFAULT_BACK_CAMERA
        try {
            p.bindToLifecycle(this, sel, pv, ic, vc)
            videoCapture = vc
        } catch (_: Exception) {
            try {                              // this phone can't do all three at once: photos only
                p.unbindAll()
                p.bindToLifecycle(this, sel, pv, ic)
                videoCapture = null
            } catch (e: Exception) {
                info.text = "Couldn't start the camera."
                failWaiting(); return
            }
        }
        imageCapture = ic
        bound = true
        info.text = (if (front) "Front camera" else "Back camera") + " · say: take photo, switch camera, record video"
        val list = ArrayList(waiting)
        waiting.clear()
        // give the sensor a moment to warm up before the first shot
        main.postDelayed({ for ((c, d) in list) exec(c, d) }, 700)
    }

    /** Called from [send] and when the camera becomes ready. */
    fun exec(cmd: String, done: (Boolean) -> Unit) {
        if (!bound) { waiting.add(cmd to done); return }
        when (cmd) {
            "open" -> done(true)
            "photo" -> photo(done)
            "selfie" -> {
                if (!front) { front = true; rebind2 { photo(done) } } else photo(done)
            }
            "switch" -> { front = !front; rebind2 { done(true) } }
            "video" -> video(done)
            "stop_video" -> stopVideo(done)
            else -> done(false)
        }
    }

    private fun rebind2(then: () -> Unit) {
        bound = false
        rebind()
        main.postDelayed(then, 900)
    }

    private fun photo(done: (Boolean) -> Unit) {
        val ic = imageCapture ?: run { done(false); return }
        val cv = ContentValues().apply {
            put(MediaStore.MediaColumns.DISPLAY_NAME, "Jerry_" + stamp())
            put(MediaStore.MediaColumns.MIME_TYPE, "image/jpeg")
            if (Build.VERSION.SDK_INT >= 29) put(MediaStore.MediaColumns.RELATIVE_PATH, "Pictures/Jerry")
        }
        val out = ImageCapture.OutputFileOptions.Builder(
            contentResolver, MediaStore.Images.Media.EXTERNAL_CONTENT_URI, cv
        ).build()
        ic.takePicture(out, ContextCompat.getMainExecutor(this), object : ImageCapture.OnImageSavedCallback {
            override fun onImageSaved(r: ImageCapture.OutputFileResults) { done(true) }
            override fun onError(e: ImageCaptureException) { done(false) }
        })
    }

    private fun video(done: (Boolean) -> Unit) {
        val vc = videoCapture ?: run { done(false); return }
        if (recording != null) { done(true); return }
        val cv = ContentValues().apply {
            put(MediaStore.MediaColumns.DISPLAY_NAME, "Jerry_" + stamp())
            put(MediaStore.MediaColumns.MIME_TYPE, "video/mp4")
            if (Build.VERSION.SDK_INT >= 29) put(MediaStore.MediaColumns.RELATIVE_PATH, "Movies/Jerry")
        }
        val opts = MediaStoreOutputOptions.Builder(contentResolver, MediaStore.Video.Media.EXTERNAL_CONTENT_URI)
            .setContentValues(cv).build()
        try {
            var reported = false
            recording = vc.output.prepareRecording(this, opts).start(ContextCompat.getMainExecutor(this)) { ev ->
                if (ev is VideoRecordEvent.Start && !reported) { reported = true; info.text = "● Recording (no sound)"; done(true) }
                if (ev is VideoRecordEvent.Finalize) {
                    recording = null
                    info.text = "Video saved."
                    stopWaiter?.invoke(!ev.hasError())
                    stopWaiter = null
                    if (!reported) { reported = true; done(false) }
                }
            }
        } catch (_: Exception) {
            recording = null; done(false)
        }
    }

    private var stopWaiter: ((Boolean) -> Unit)? = null

    private fun stopVideo(done: (Boolean) -> Unit) {
        val r = recording
        if (r == null) { done(false); return }
        stopWaiter = done
        r.stop()
    }

    private fun stamp() = SimpleDateFormat("yyyyMMdd_HHmmss", Locale.US).format(Date())

    override fun onDestroy() {
        try { recording?.stop() } catch (_: Exception) {}
        if (instance === this) instance = null
        bound = false
        failWaiting()
        super.onDestroy()
    }
}
