package com.techmallu.jerry

import android.app.Activity
import android.content.ContentUris
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.location.Geocoder
import android.location.Location
import android.location.LocationManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.MediaStore
import android.util.Size
import android.view.Gravity
import android.widget.GridLayout
import android.widget.ImageView
import android.widget.ScrollView
import android.widget.TextView
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.util.Locale
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/** Photos and videos from the phone's gallery (MediaStore), for "show me photos of yesterday" and "send my last photo to Amma". */
object Media {
    data class Item(val uri: Uri, val video: Boolean, val added: Long, val name: String)

    fun hasAccess(ctx: Context): Boolean {
        fun ok(p: String) = ctx.checkSelfPermission(p) == android.content.pm.PackageManager.PERMISSION_GRANTED
        return if (Build.VERSION.SDK_INT >= 33) ok(android.Manifest.permission.READ_MEDIA_IMAGES) || ok(android.Manifest.permission.READ_MEDIA_VIDEO)
        else ok(android.Manifest.permission.READ_EXTERNAL_STORAGE)
    }

    /** Newest first. from/to are milliseconds (0 = no limit). */
    fun query(ctx: Context, a: JSONObject): List<Item> {
        val media = a.optString("media", "both"); val bucket = a.optString("bucket"); val limit = a.optInt("limit", 60)
        val from = a.optLong("from"); val to = a.optLong("to")
        val out = ArrayList<Item>()
        fun scan(base: Uri, video: Boolean) {
            val sel = StringBuilder("1=1"); val args = ArrayList<String>()
            if (from > 0) { sel.append(" AND ${MediaStore.MediaColumns.DATE_ADDED} >= ?"); args.add((from / 1000).toString()) }
            if (to > 0) { sel.append(" AND ${MediaStore.MediaColumns.DATE_ADDED} <= ?"); args.add((to / 1000).toString()) }
            if (bucket.isNotBlank()) {
                if (Build.VERSION.SDK_INT >= 29) { sel.append(" AND ${MediaStore.MediaColumns.RELATIVE_PATH} LIKE ?"); args.add("%$bucket%") }
                else { sel.append(" AND ${MediaStore.MediaColumns.BUCKET_DISPLAY_NAME} LIKE ?"); args.add("%$bucket%") }
            }
            try {
                ctx.contentResolver.query(base, arrayOf(MediaStore.MediaColumns._ID, MediaStore.MediaColumns.DATE_ADDED, MediaStore.MediaColumns.DISPLAY_NAME),
                    sel.toString(), args.toTypedArray(), "${MediaStore.MediaColumns.DATE_ADDED} DESC")?.use { c ->
                    var n = 0
                    while (c.moveToNext() && n < limit) {
                        out.add(Item(ContentUris.withAppendedId(base, c.getLong(0)), video, c.getLong(1) * 1000, c.getString(2) ?: "")); n++
                    }
                }
            } catch (_: Throwable) {}
        }
        if (media != "video") scan(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, false)
        if (media != "image") scan(MediaStore.Video.Media.EXTERNAL_CONTENT_URI, true)
        return out.sortedByDescending { it.added }.take(limit)
    }

    /** The items on screen in the last gallery, numbered from 1, for "open photo 3" / "share photo 2 to telegram". */
    @Volatile var lastShown: List<Item> = emptyList()

    fun mime(i: Item) = if (i.video) "video/*" else "image/*"

    /** Opens one item in the system viewer or several in Jerry's own grid. Returns what to say. */
    fun show(ctx: Context, a: JSONObject): String {
        if (!hasAccess(ctx)) return "Allow photos and videos for Jerry in its settings first."
        val items = query(ctx, a)
        if (items.isEmpty()) return "I found nothing from ${a.optString("label")}."
        lastShown = items
        val play = a.optString("op") == "play"
        if (items.size == 1 || play) {
            val first = items.first()
            ctx.startActivity(Intent(Intent.ACTION_VIEW).setDataAndType(first.uri, mime(first))
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_GRANT_READ_URI_PERMISSION))
            return if (items.size == 1) "Here it is." else "Playing the newest of ${items.size}."
        }
        ctx.startActivity(Intent(ctx, GalleryActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            .putStringArrayListExtra("uris", ArrayList(items.map { it.uri.toString() }))
            .putExtra("videos", items.map { if (it.video) "1" else "0" }.joinToString("")))
        return "Found ${items.size} from ${a.optString("label")}, numbered on screen. Say open photo 1, or share photo 2 to WhatsApp."
    }
}

/** Simple thumbnail grid. Tap to open in the system viewer. */
class GalleryActivity : Activity() {
    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        val uris = intent.getStringArrayListExtra("uris") ?: arrayListOf()
        val vids = intent.getStringExtra("videos") ?: ""
        val d = resources.displayMetrics.density
        val cell = (resources.displayMetrics.widthPixels / 3)
        val grid = GridLayout(this).apply { columnCount = 3 }
        val col = android.widget.LinearLayout(this).apply { orientation = android.widget.LinearLayout.VERTICAL; setBackgroundColor(0xFF000000.toInt()) }
        col.addView(TextView(this).apply { text = "${uris.size} items"; setTextColor(0xFFFFFFFF.toInt()); setPadding((16 * d).toInt(), (24 * d).toInt(), 0, (8 * d).toInt()) })
        col.addView(grid)
        setContentView(ScrollView(this).apply { addView(col); setBackgroundColor(0xFF000000.toInt()) })
        val main = Handler(Looper.getMainLooper())
        uris.forEachIndexed { k, s ->
            val uri = Uri.parse(s); val video = vids.getOrNull(k) == '1'
            val iv = ImageView(this).apply {
                scaleType = ImageView.ScaleType.CENTER_CROP; setBackgroundColor(0xFF222222.toInt())
                layoutParams = GridLayout.LayoutParams().apply { width = cell - 2; height = cell - 2; setMargins(1, 1, 1, 1) }
                setOnClickListener {
                    startActivity(Intent(Intent.ACTION_VIEW).setDataAndType(uri, if (video) "video/*" else "image/*").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION))
                }
            }
            val cellV = android.widget.FrameLayout(this).apply { layoutParams = iv.layoutParams }
            iv.layoutParams = android.widget.FrameLayout.LayoutParams(-1, -1)
            cellV.addView(iv)
            cellV.addView(TextView(this).apply {
                text = "${k + 1}"; setTextColor(0xFFFFFFFF.toInt()); textSize = 16f; typeface = android.graphics.Typeface.DEFAULT_BOLD
                setBackgroundColor(0xB3000000.toInt()); setPadding((8 * d).toInt(), (2 * d).toInt(), (8 * d).toInt(), (2 * d).toInt())
            }, android.widget.FrameLayout.LayoutParams(-2, -2, android.view.Gravity.TOP or android.view.Gravity.START))
            grid.addView(cellV)
            Thread {
                val bmp: Bitmap? = try {
                    if (Build.VERSION.SDK_INT >= 29) contentResolver.loadThumbnail(uri, Size(320, 320), null)
                    else contentResolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it, null, BitmapFactory.Options().apply { inSampleSize = 8 }) }
                } catch (_: Throwable) { null }
                if (bmp != null) main.post { iv.setImageBitmap(bmp) }
            }.start()
        }
    }
}

/** Where am I: GPS or network position, with a street-level name when the phone can look one up. */
object Where {
    private fun hasFine(ctx: Context) = ctx.checkSelfPermission(android.Manifest.permission.ACCESS_FINE_LOCATION) == android.content.pm.PackageManager.PERMISSION_GRANTED
    private fun hasAny(ctx: Context) = hasFine(ctx) || ctx.checkSelfPermission(android.Manifest.permission.ACCESS_COARSE_LOCATION) == android.content.pm.PackageManager.PERMISSION_GRANTED

    /** Blocking, up to about 12 s. Call off the main thread. */
    fun fix(ctx: Context): Location? {
        if (!hasAny(ctx)) return null
        val lm = ctx.getSystemService(Context.LOCATION_SERVICE) as LocationManager
        val providers = lm.getProviders(true).filter { it == LocationManager.GPS_PROVIDER || it == LocationManager.NETWORK_PROVIDER }
        var fresh: Location? = null
        for (p in providers.sortedBy { if (it == LocationManager.GPS_PROVIDER) 0 else 1 }) {
            val latch = CountDownLatch(1)
            try {
                if (Build.VERSION.SDK_INT >= 30) {
                    lm.getCurrentLocation(p, null, ctx.mainExecutor) { loc -> fresh = loc; latch.countDown() }
                    latch.await(8, TimeUnit.SECONDS)
                } else {
                    @Suppress("DEPRECATION")
                    lm.requestSingleUpdate(p, { loc -> fresh = loc; latch.countDown() }, Looper.getMainLooper())
                    latch.await(8, TimeUnit.SECONDS)
                }
            } catch (_: Throwable) {}
            if (fresh != null) return fresh
        }
        return providers.mapNotNull { try { lm.getLastKnownLocation(it) } catch (_: Throwable) { null } }.maxByOrNull { it.time }
    }

    fun place(ctx: Context, loc: Location): String = try {
        @Suppress("DEPRECATION")
        Geocoder(ctx, Locale.getDefault()).getFromLocation(loc.latitude, loc.longitude, 1)?.firstOrNull()?.let {
            listOfNotNull(it.featureName?.takeIf { f -> f != it.thoroughfare && !f.all { ch -> ch.isDigit() } }, it.thoroughfare, it.subLocality, it.locality, it.adminArea)
                .distinct().joinToString(", ")
        } ?: ""
    } catch (_: Throwable) { "" }

    fun link(loc: Location) = "https://maps.google.com/?q=${loc.latitude},${loc.longitude}"

    fun say(ctx: Context): String {
        if (!hasAny(ctx)) return "Allow location for Jerry in its settings first."
        val loc = fix(ctx) ?: return "I couldn't get a position. Turn on location and try outdoors or near a window."
        val p = place(ctx, loc)
        val acc = if (loc.hasAccuracy()) " Accurate to about ${loc.accuracy.toInt()} metres." else ""
        return (if (p.isNotBlank()) "You are near $p." else "I have your position but no place name.") + acc
    }

    /** The WhatsApp text for "send my location", or null. */
    fun message(ctx: Context): String? {
        val loc = fix(ctx) ?: return null
        val p = place(ctx, loc)
        return "My location" + (if (p.isNotBlank()) " ($p)" else "") + ": " + link(loc)
    }
}

/** Download, upload and delay through Cloudflare's public speed endpoints. About 35 MB of data. */
object NetSpeed {
    private fun conn(u: String) = (URL(u).openConnection() as HttpURLConnection).apply { connectTimeout = 8000; readTimeout = 12000 }

    fun run(ctx: Context): String = try {
        // delay: three tiny requests, best one
        val pings = (1..3).map { val t0 = System.nanoTime(); conn("https://speed.cloudflare.com/__down?bytes=0").apply { inputStream.close() }.disconnect(); (System.nanoTime() - t0) / 1_000_000 }
        // download: up to 8 s
        val t0 = System.nanoTime(); var bytes = 0L
        conn("https://speed.cloudflare.com/__down?bytes=25000000").let { c ->
            c.inputStream.use { s -> val buf = ByteArray(65536); while (true) { val n = s.read(buf); if (n < 0 || (System.nanoTime() - t0) > 8_000_000_000L) break; bytes += n } }
            c.disconnect()
        }
        val down = bytes * 8.0 / ((System.nanoTime() - t0) / 1e9) / 1e6
        // upload: 6 MB
        val up = try {
            val data = ByteArray(6_000_000); val u0 = System.nanoTime()
            conn("https://speed.cloudflare.com/__up").apply { requestMethod = "POST"; doOutput = true; setFixedLengthStreamingMode(data.size) }.let { c ->
                c.outputStream.use { it.write(data) }; c.responseCode; c.disconnect()
            }
            data.size * 8.0 / ((System.nanoTime() - u0) / 1e9) / 1e6
        } catch (_: Throwable) { -1.0 }
        "Download %.1f megabits per second%s. Delay %d milliseconds.".format(Locale.US, down,
            if (up > 0) ", upload %.1f".format(Locale.US, up) else "", pings.min())
    } catch (_: Throwable) { "I couldn't run the speed test. Check that you are online." }
}
