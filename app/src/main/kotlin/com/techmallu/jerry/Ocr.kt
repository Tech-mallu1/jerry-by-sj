package com.techmallu.jerry

import android.graphics.Bitmap
import android.graphics.Rect
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.Text
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.devanagari.DevanagariTextRecognizerOptions
import com.google.mlkit.vision.text.latin.TextRecognizerOptions

/** Reads words off a screenshot (offline, ML Kit) and says where they are, for apps whose screens have no readable buttons. */
object Ocr {
    private fun norm(s: String) = s.lowercase().replace(Regex("\\s+"), " ").trim()

    /** Best on-screen line for one of the words: an exact line first, then a line that contains it (shortest wins). */
    fun pick(text: Text, words: List<String>): Rect? {
        val want = words.map { norm(it) }.filter { it.isNotEmpty() }
        val lines = text.textBlocks.flatMap { it.lines }.filter { it.boundingBox != null }
        for (w in want) lines.firstOrNull { norm(it.text) == w }?.let { return it.boundingBox }
        for (w in want) lines.filter { norm(it.text).contains(w) }.minByOrNull { it.text.length }?.let { return it.boundingBox }
        for (w in want) text.textBlocks.flatMap { it.lines }.flatMap { it.elements }.firstOrNull { norm(it.text) == w && it.boundingBox != null }?.let { return it.boundingBox }
        return null
    }

    class Line(val text: String, val b: IntArray)

    /** Every line of text on the screenshot with its box. */
    fun lines(bmp: Bitmap, cb: (List<Line>) -> Unit) {
        try {
            TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS).process(InputImage.fromBitmap(bmp, 0))
                .addOnSuccessListener { t ->
                    cb(t.textBlocks.flatMap { it.lines }.mapNotNull { l -> l.boundingBox?.let { Line(l.text, intArrayOf(it.left, it.top, it.right, it.bottom)) } })
                }
                .addOnFailureListener { cb(emptyList()) }
        } catch (_: Throwable) { cb(emptyList()) }
    }

    /** Read the letters and digits in one area of a screenshot (a captcha). Tries a plain and a high-contrast copy; cb gets the best guesses, best first. */
    fun readCode(bmp: Bitmap, area: IntArray, cb: (List<String>) -> Unit) {
        val l = area[0].coerceIn(0, bmp.width - 2); val t = area[1].coerceIn(0, bmp.height - 2)
        val w = (area[2] - area[0]).coerceIn(2, bmp.width - l); val h = (area[3] - area[1]).coerceIn(2, bmp.height - t)
        val crop = try { Bitmap.createBitmap(bmp, l, t, w, h) } catch (_: Throwable) { cb(emptyList()); return }
        val big = Bitmap.createScaledBitmap(crop, w * 3, h * 3, true)
        val grey = Bitmap.createBitmap(big.width, big.height, Bitmap.Config.ARGB_8888)
        val cm = android.graphics.ColorMatrix().apply {
            setSaturation(0f)
            postConcat(android.graphics.ColorMatrix(floatArrayOf(2.4f, 0f, 0f, 0f, -150f, 0f, 2.4f, 0f, 0f, -150f, 0f, 0f, 2.4f, 0f, -150f, 0f, 0f, 0f, 1f, 0f)))
        }
        android.graphics.Canvas(grey).drawBitmap(big, 0f, 0f, android.graphics.Paint().apply { colorFilter = android.graphics.ColorMatrixColorFilter(cm) })
        val found = ArrayList<String>()
        val client = TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS)
        fun clean(t: Text) = t.text.replace(Regex("[^A-Za-z0-9]"), "")
        fun second() {
            client.process(InputImage.fromBitmap(grey, 0))
                .addOnSuccessListener { t -> found.add(clean(t)); cb(rank(found)) }
                .addOnFailureListener { cb(rank(found)) }
        }
        try {
            client.process(InputImage.fromBitmap(big, 0))
                .addOnSuccessListener { t -> found.add(clean(t)); second() }
                .addOnFailureListener { second() }
        } catch (_: Throwable) { cb(emptyList()) }
    }

    /** Captcha codes seen are 5 or 6 characters: those first, then the rest. */
    private fun rank(c: List<String>): List<String> =
        c.filter { it.length in 5..6 }.distinct() + c.filter { it.length !in 5..6 && it.length in 4..8 }.distinct()

    /** cb gets [l, t, r, b] of the match or null. Latin letters first, then Devanagari (Hindi). */
    fun find(bmp: Bitmap, words: List<String>, cb: (IntArray?) -> Unit) {
        val img = try { InputImage.fromBitmap(bmp, 0) } catch (_: Throwable) { cb(null); return }
        fun out(r: Rect?) = cb(r?.let { intArrayOf(it.left, it.top, it.right, it.bottom) })
        try {
            TextRecognition.getClient(TextRecognizerOptions.DEFAULT_OPTIONS).process(img)
                .addOnSuccessListener { t ->
                    val r = pick(t, words)
                    if (r != null) out(r)
                    else try {
                        TextRecognition.getClient(DevanagariTextRecognizerOptions.Builder().build()).process(img)
                            .addOnSuccessListener { t2 -> out(pick(t2, words)) }
                            .addOnFailureListener { cb(null) }
                    } catch (_: Throwable) { cb(null) }
                }
                .addOnFailureListener { cb(null) }
        } catch (_: Throwable) { cb(null) }
    }
}
