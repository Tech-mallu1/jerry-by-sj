package com.techmallu.jerry

import android.content.Context
import android.graphics.Bitmap
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

/**
 * What you taught Jerry by drawing: a label + the box (as fractions of the screen) + the app it was in.
 * classify() gives every detected box a label, first from your examples (nearest in shape and place), then from simple defaults.
 */
object LabelStore {
    val BASE = listOf("video", "short", "post", "ad", "person", "button")

    private fun dir(ctx: Context) = File(ctx.filesDir, "teach").apply { mkdirs() }
    private fun idx(ctx: Context) = File(dir(ctx), "index.json")

    private fun all(ctx: Context): JSONArray = try { JSONArray(idx(ctx).readText()) } catch (_: Exception) { JSONArray() }

    fun count(ctx: Context) = all(ctx).length()

    fun labels(ctx: Context): List<String> {
        val a = all(ctx); val out = LinkedHashSet<String>(BASE)
        for (i in 0 until a.length()) out.add(a.getJSONObject(i).optString("label"))
        return out.filter { it.isNotBlank() }
    }

    /** [box] in screen pixels of a screen [sw]x[sh]; crop is saved so the examples can be exported / trained on later. */
    fun add(ctx: Context, label: String, pkg: String, box: IntArray, sw: Int, sh: Int, shot: Bitmap?) {
        val a = all(ctx)
        val id = System.currentTimeMillis()
        val o = JSONObject().put("id", id).put("label", label.lowercase().trim()).put("pkg", pkg)
            .put("l", box[0] / sw.toFloat()).put("t", box[1] / sh.toFloat())
            .put("r", box[2] / sw.toFloat()).put("b", box[3] / sh.toFloat()).put("sw", sw).put("sh", sh)
        try {
            if (shot != null) {
                val l = box[0].coerceIn(0, shot.width - 1); val t = box[1].coerceIn(0, shot.height - 1)
                val w = (box[2] - box[0]).coerceIn(2, shot.width - l); val h = (box[3] - box[1]).coerceIn(2, shot.height - t)
                val crop = Bitmap.createBitmap(shot, l, t, w, h)
                val small = Bitmap.createScaledBitmap(crop, 160, (160f * h / w).toInt().coerceIn(20, 400), true)
                File(dir(ctx), "$id.png").outputStream().use { small.compress(Bitmap.CompressFormat.PNG, 90, it) }
            }
        } catch (_: Exception) {}
        a.put(o)
        idx(ctx).writeText(a.toString())
    }

    fun clear(ctx: Context) { dir(ctx).listFiles()?.forEach { it.delete() } }

    /** Default guess from shape alone. */
    private fun guess(w: Float, h: Float): String = when {
        w < 0.62f -> "short"
        h / w in 0.45f..0.68f -> "video"
        else -> "post"
    }

    /** Label for [box] (screen pixels) on a [sw]x[sh] screen in app [pkg]. */
    fun classify(ctx: Context, pkg: String, box: IntArray, sw: Int, sh: Int): String {
        val w = (box[2] - box[0]) / sw.toFloat(); val h = (box[3] - box[1]) / sw.toFloat()   // height relative to width of screen
        val a = all(ctx)
        var best = ""; var bd = 0.35f
        for (i in 0 until a.length()) {
            val o = a.getJSONObject(i)
            if (o.optString("pkg") != pkg) continue
            val ew = o.optDouble("r") - o.optDouble("l"); val eh = (o.optDouble("b") - o.optDouble("t")) * o.optInt("sh", sh) / o.optInt("sw", sw).toDouble()
            val d = Math.abs(ew - w) + Math.abs(eh - h) + 0.15 * Math.abs(o.optDouble("l") - box[0] / sw.toDouble())
            if (d < bd) { bd = d.toFloat(); best = o.optString("label") }
        }
        return if (best.isNotEmpty()) best else guess(w, h)
    }
}
