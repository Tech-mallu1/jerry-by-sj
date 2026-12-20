package com.techmallu.jerry

import android.Manifest
import android.app.Activity
import android.content.ContentUris
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Color
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.MediaStore
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.EditText
import android.widget.HorizontalScrollView
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import com.google.android.gms.tasks.Tasks
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.face.FaceDetection
import com.google.mlkit.vision.face.FaceDetectorOptions
import org.json.JSONObject
import java.util.Calendar

/**
 * "My life timeline": finds photos from your gallery with exactly one face in them, groups them by year, you tap
 * which one is you for each year, and Jerry plays them in order (with your age if you give your birth year).
 * Everything runs on the phone; no photo or face leaves it.
 */
class TimelineActivity : Activity() {
    private class Cand(val uri: Uri, val year: Int, val face: Float)

    private val main = Handler(Looper.getMainLooper())
    private lateinit var list: LinearLayout
    private lateinit var status: TextView
    private var picks = JSONObject()          // year -> uri string
    private var selfieUri: Uri? = null
    @Volatile private var scanning = false

    private val KEY = "timeline_sel"; private val BIRTH = "timeline_birth"

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        val d = resources.displayMetrics.density
        picks = try { JSONObject(Prefs.str(this, KEY, "{}")) } catch (_: Exception) { JSONObject() }
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setBackgroundColor(Color.parseColor("#0B1220")); setPadding((12 * d).toInt(), (24 * d).toInt(), (12 * d).toInt(), (12 * d).toInt()) }
        root.addView(TextView(this).apply { text = "My life timeline"; setTextColor(Color.WHITE); textSize = 22f })
        status = TextView(this).apply { setTextColor(Color.parseColor("#9CA3AF")); textSize = 13f; text = "Tap Scan. Jerry finds photos of one person in your gallery, year by year. Tap the one that is you." }
        root.addView(status)
        fun btn(t: String, on: () -> Unit) = TextView(this).apply {
            text = t; setTextColor(Color.WHITE); textSize = 14f; gravity = Gravity.CENTER
            setPadding((12 * d).toInt(), (9 * d).toInt(), (12 * d).toInt(), (9 * d).toInt()); setBackgroundColor(Color.parseColor("#33FFFFFF"))
            setOnClickListener { on() }
            layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { setMargins((4 * d).toInt(), (8 * d).toInt(), (4 * d).toInt(), (4 * d).toInt()) }
        }
        val birth = EditText(this).apply { hint = "Birth year (optional, e.g. 2000)"; setTextColor(Color.WHITE); setHintTextColor(Color.GRAY); inputType = InputType.TYPE_CLASS_NUMBER
            setText(Prefs.str(this@TimelineActivity, BIRTH, "")); textSize = 14f }
        root.addView(birth)
        val row = LinearLayout(this)
        row.addView(btn("Scan gallery") { birthSave(birth); ensureAccessThenScan() })
        row.addView(btn("Take selfie") { birthSave(birth); takeSelfie() })
        row.addView(btn("Play") { birthSave(birth); play() })
        root.addView(row)
        list = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        root.addView(ScrollView(this).apply { addView(list) }, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        setContentView(root)
        showPicked()
    }

    private fun birthSave(e: EditText) { Prefs.setStr(this, BIRTH, e.text.toString().trim()) }

    private fun ensureAccessThenScan() {
        if (Media.hasAccess(this)) { scan(); return }
        val p = if (Build.VERSION.SDK_INT >= 33) Manifest.permission.READ_MEDIA_IMAGES else Manifest.permission.READ_EXTERNAL_STORAGE
        requestPermissions(arrayOf(p), 7)
    }

    override fun onRequestPermissionsResult(code: Int, perms: Array<out String>, res: IntArray) {
        super.onRequestPermissionsResult(code, perms, res)
        if (code == 7 && Media.hasAccess(this)) scan() else status.text = "I need permission to read your photos."
    }

    private fun showPicked() {
        list.removeAllViews()
        val ys = picks.keys().asSequence().map { it.toInt() }.sorted().toList()
        if (ys.isEmpty()) return
        list.addView(TextView(this).apply { text = "Chosen so far: " + ys.joinToString(", "); setTextColor(Color.parseColor("#22D3EE")); textSize = 13f })
    }

    // ---------------------------------------------------------------- scan
    private fun scan() {
        if (scanning) return
        scanning = true
        status.text = "Scanning your photos for faces…"
        list.removeAllViews()
        Thread {
            val found = HashMap<Int, ArrayList<Cand>>()
            try {
                val det = FaceDetection.getClient(FaceDetectorOptions.Builder()
                    .setPerformanceMode(FaceDetectorOptions.PERFORMANCE_MODE_FAST).setMinFaceSize(0.12f).build())
                val base = MediaStore.Images.Media.EXTERNAL_CONTENT_URI
                val dateCol = MediaStore.Images.Media.DATE_TAKEN
                val rows = ArrayList<Pair<Long, Long>>()        // id, millis
                contentResolver.query(base, arrayOf(MediaStore.Images.Media._ID, dateCol, MediaStore.Images.Media.DATE_ADDED, MediaStore.Images.Media.DISPLAY_NAME),
                    null, null, "$dateCol DESC")?.use { c ->
                    while (c.moveToNext() && rows.size < 6000) {
                        val name = (c.getString(3) ?: "").lowercase()
                        if (name.startsWith("screenshot") || name.contains("screen_")) continue
                        var t = c.getLong(1); if (t <= 0) t = c.getLong(2) * 1000
                        rows.add(c.getLong(0) to t)
                    }
                }
                // spread the work: at most ~40 images per year, so a big gallery is still quick
                val perYear = HashMap<Int, Int>(); var done = 0
                val cal = Calendar.getInstance()
                for ((id, t) in rows) {
                    cal.timeInMillis = t; val y = cal.get(Calendar.YEAR)
                    if (y < 1990) continue
                    if ((perYear[y] ?: 0) >= 40) continue
                    perYear[y] = (perYear[y] ?: 0) + 1
                    val uri = ContentUris.withAppendedId(base, id)
                    val bmp = decode(uri, 640) ?: continue
                    val faces = try { Tasks.await(det.process(InputImage.fromBitmap(bmp, 0))) } catch (_: Exception) { emptyList() }
                    if (faces.size == 1) {
                        val f = faces[0].boundingBox.width() / bmp.width.toFloat()
                        found.getOrPut(y) { ArrayList() }.add(Cand(uri, y, f))
                    }
                    bmp.recycle(); done++
                    if (done % 10 == 0) main.post { status.text = "Scanned $done photos… ${found.values.sumOf { it.size }} single-face photos so far" }
                }
                det.close()
            } catch (_: Throwable) {}
            main.post { scanning = false; render(found) }
        }.start()
    }

    private fun decode(uri: Uri, max: Int): Bitmap? = try {
        val o = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        contentResolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it, null, o) }
        var s = 1; while (o.outWidth / s > max * 2 || o.outHeight / s > max * 2) s *= 2
        contentResolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it, null, BitmapFactory.Options().apply { inSampleSize = s }) }
    } catch (_: Throwable) { null }

    private fun render(found: Map<Int, List<Cand>>) {
        list.removeAllViews()
        val d = resources.displayMetrics.density
        if (found.isEmpty()) { status.text = "I didn't find single-person photos. Take a selfie, or check photo permission."; return }
        status.text = "Tap the photo that is you in each year (tap again to unselect). Then press Play."
        for (y in found.keys.sortedDescending()) {
            list.addView(TextView(this).apply { text = "$y"; setTextColor(Color.WHITE); textSize = 16f; setPadding(0, (10 * d).toInt(), 0, (2 * d).toInt()) })
            val strip = LinearLayout(this)
            val cands = found[y]!!.sortedByDescending { it.face }.take(12)
            for (cnd in cands) {
                val iv = ImageView(this).apply {
                    scaleType = ImageView.ScaleType.CENTER_CROP
                    layoutParams = LinearLayout.LayoutParams((84 * d).toInt(), (84 * d).toInt()).apply { setMargins((3 * d).toInt(), 0, (3 * d).toInt(), 0) }
                    setBackgroundColor(Color.DKGRAY)
                }
                fun mark() { iv.setPadding(if (picks.optString("$y") == cnd.uri.toString()) (4 * d).toInt() else 0, 0, 0, 0)
                    iv.setBackgroundColor(if (picks.optString("$y") == cnd.uri.toString()) Color.parseColor("#22D3EE") else Color.DKGRAY) }
                Thread { val bm = decode(cnd.uri, 200); main.post { iv.setImageBitmap(bm); mark() } }.start()
                iv.setOnClickListener {
                    if (picks.optString("$y") == cnd.uri.toString()) picks.remove("$y") else picks.put("$y", cnd.uri.toString())
                    Prefs.setStr(this, KEY, picks.toString())
                    for (i in 0 until strip.childCount) strip.getChildAt(i).let { v -> if (v is ImageView) v.setBackgroundColor(Color.DKGRAY) }
                    mark()
                }
                strip.addView(iv)
            }
            list.addView(HorizontalScrollView(this).apply { addView(strip) })
        }
    }

    // ---------------------------------------------------------------- selfie
    private fun takeSelfie() {
        try {
            val v = ContentValues().apply {
                put(MediaStore.Images.Media.DISPLAY_NAME, "jerry_selfie_${System.currentTimeMillis()}.jpg")
                put(MediaStore.Images.Media.MIME_TYPE, "image/jpeg")
                if (Build.VERSION.SDK_INT >= 29) put(MediaStore.Images.Media.RELATIVE_PATH, "Pictures/Jerry")
            }
            val u = contentResolver.insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, v) ?: return
            selfieUri = u
            val i = Intent(MediaStore.ACTION_IMAGE_CAPTURE).putExtra(MediaStore.EXTRA_OUTPUT, u)
                .putExtra("android.intent.extras.CAMERA_FACING", 1).putExtra("android.intent.extras.LENS_FACING_FRONT", 1)
                .putExtra("android.intent.extra.USE_FRONT_CAMERA", true)
            startActivityForResult(i, 9)
        } catch (_: Exception) { status.text = "I couldn't open the camera." }
    }

    @Deprecated("simple result handling")
    override fun onActivityResult(code: Int, res: Int, data: Intent?) {
        super.onActivityResult(code, res, data)
        if (code == 9) {
            val u = selfieUri
            if (res == RESULT_OK && u != null) {
                val y = Calendar.getInstance().get(Calendar.YEAR)
                picks.put("$y", u.toString()); Prefs.setStr(this, KEY, picks.toString())
                status.text = "Added today's selfie as $y."; showPicked()
            } else if (u != null) try { contentResolver.delete(u, null, null) } catch (_: Exception) {}
        }
    }

    // ---------------------------------------------------------------- play
    private fun play() {
        val ys = picks.keys().asSequence().map { it.toInt() }.sorted().toList()
        if (ys.isEmpty()) { status.text = "Pick at least one photo first (Scan gallery)."; return }
        val birth = Prefs.str(this, BIRTH, "").toIntOrNull()
        val holder = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setBackgroundColor(Color.BLACK); gravity = Gravity.CENTER }
        val iv = ImageView(this).apply { scaleType = ImageView.ScaleType.FIT_CENTER }
        val cap = TextView(this).apply { setTextColor(Color.WHITE); textSize = 26f; gravity = Gravity.CENTER; setPadding(0, 20, 0, 40) }
        holder.addView(iv, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f)); holder.addView(cap)
        setContentView(holder)
        var i = 0
        val step = object : Runnable {
            override fun run() {
                if (i >= ys.size) { i = 0 }
                val y = ys[i++]
                cap.text = if (birth != null && y >= birth) "$y  ·  age ${y - birth}" else "$y"
                Thread { val bm = decode(Uri.parse(picks.optString("$y")), 1200); main.post { iv.setImageBitmap(bm) } }.start()
                main.postDelayed(this, 1800)
            }
        }
        holder.setOnClickListener { main.removeCallbacksAndMessages(null); recreate() }
        main.post(step)
    }

    override fun onDestroy() { main.removeCallbacksAndMessages(null); super.onDestroy() }
}
