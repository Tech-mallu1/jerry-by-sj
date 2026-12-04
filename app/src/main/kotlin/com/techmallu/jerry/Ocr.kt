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
