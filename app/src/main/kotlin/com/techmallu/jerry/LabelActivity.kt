package com.techmallu.jerry

import android.app.Activity
import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
import android.graphics.RectF
import android.os.Bundle
import android.text.InputType
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup
import android.widget.EditText
import android.widget.HorizontalScrollView
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.segmentation.subject.SubjectSegmentation
import com.google.mlkit.vision.segmentation.subject.SubjectSegmenterOptions

/**
 * "Teach by drawing": a frozen copy of the screen. Draw a box, draw a freehand outline, or tap an object (cutout),
 * or tap one of Jerry's own numbered boxes to correct it. Pick a label and Save. Jerry remembers it per app.
 */
class LabelActivity : Activity() {
    companion object {
        @Volatile var shot: Bitmap? = null
        @Volatile var boxes: List<IntArray> = emptyList()
        @Volatile var names: List<String> = emptyList()
        @Volatile var pkg: String = ""
    }

    private enum class Mode { BOX, FREE, CUT }

    private lateinit var canvasView: Canv
    private var mode = Mode.BOX
    private var label = "video"
    private lateinit var status: TextView
    private val saved = ArrayList<Pair<String, IntArray>>()      // taught in this session (shown in green)

    private inner class Canv(ctx: Context, val bmp: Bitmap) : View(ctx) {
        private val d = ctx.resources.displayMetrics.density
        private val det = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE; color = Color.parseColor("#22D3EE"); strokeWidth = 2 * d }
        private val sav = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE; color = Color.parseColor("#4ADE80"); strokeWidth = 3 * d }
        private val cur = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE; color = Color.parseColor("#FACC15"); strokeWidth = 3 * d }
        private val txt = Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.WHITE; textSize = 13 * d; isFakeBoldText = true; setShadowLayer(3 * d, 0f, 0f, Color.BLACK) }
        var scale = 1f; var ox = 0f; var oy = 0f
        var sel: RectF? = null                   // in bitmap pixels
        private val path = Path()
        private var sx = 0f; private var sy = 0f
        private var minX = 0f; private var minY = 0f; private var maxX = 0f; private var maxY = 0f

        override fun onSizeChanged(w: Int, h: Int, ow: Int, oh: Int) {
            scale = minOf(w / bmp.width.toFloat(), h / bmp.height.toFloat())
            ox = (w - bmp.width * scale) / 2f; oy = (h - bmp.height * scale) / 2f
        }
        private fun bx(x: Float) = ((x - ox) / scale).coerceIn(0f, bmp.width.toFloat())
        private fun by(y: Float) = ((y - oy) / scale).coerceIn(0f, bmp.height.toFloat())
        private fun sxp(x: Float) = x * scale + ox
        private fun syp(y: Float) = y * scale + oy

        override fun onDraw(c: Canvas) {
            c.drawColor(Color.BLACK)
            c.save(); c.translate(ox, oy); c.scale(scale, scale); c.drawBitmap(bmp, 0f, 0f, null); c.restore()
            boxes.forEachIndexed { i, b ->
                c.drawRect(sxp(b[0].toFloat()), syp(b[1].toFloat()), sxp(b[2].toFloat()), syp(b[3].toFloat()), det)
                c.drawText("${i + 1} ${names.getOrNull(i) ?: ""}", sxp(b[0].toFloat()) + 6 * d, syp(b[1].toFloat()) + 18 * d, txt)
            }
            saved.forEach { (n, b) ->
                c.drawRect(sxp(b[0].toFloat()), syp(b[1].toFloat()), sxp(b[2].toFloat()), syp(b[3].toFloat()), sav)
                c.drawText("✓ $n", sxp(b[0].toFloat()) + 6 * d, syp(b[3].toFloat()) - 8 * d, txt)
            }
            if (mode == Mode.FREE) c.drawPath(path, cur)
            sel?.let { c.drawRect(sxp(it.left), syp(it.top), sxp(it.right), syp(it.bottom), cur) }
        }

        override fun onTouchEvent(e: MotionEvent): Boolean {
            when (e.action) {
                MotionEvent.ACTION_DOWN -> {
                    sx = e.x; sy = e.y; minX = e.x; maxX = e.x; minY = e.y; maxY = e.y
                    path.reset(); path.moveTo(e.x, e.y)
                    if (mode == Mode.BOX) sel = null
                }
                MotionEvent.ACTION_MOVE -> {
                    minX = minOf(minX, e.x); maxX = maxOf(maxX, e.x); minY = minOf(minY, e.y); maxY = maxOf(maxY, e.y)
                    if (mode == Mode.BOX) sel = RectF(bx(minOf(sx, e.x)), by(minOf(sy, e.y)), bx(maxOf(sx, e.x)), by(maxOf(sy, e.y)))
                    if (mode == Mode.FREE) { path.lineTo(e.x, e.y); sel = RectF(bx(minX), by(minY), bx(maxX), by(maxY)) }
                    invalidate()
                }
                MotionEvent.ACTION_UP -> {
                    val moved = Math.hypot((e.x - sx).toDouble(), (e.y - sy).toDouble()) > 14 * d
                    if (!moved) tapAt(bx(e.x), by(e.y))
                    else status.text = "Selected. Pick a label, then Save."
                    invalidate()
                }
            }
            return true
        }

        private fun tapAt(x: Float, y: Float) {
            // a tap on one of Jerry's own boxes selects it (the smallest one that holds the point)
            val hit = boxes.filter { x >= it[0] && x <= it[2] && y >= it[1] && y <= it[3] }.minByOrNull { (it[2] - it[0]) * (it[3] - it[1]) }
            if (mode != Mode.CUT) {
                if (hit != null) { sel = RectF(hit[0].toFloat(), hit[1].toFloat(), hit[2].toFloat(), hit[3].toFloat()); status.text = "Box selected. Pick the right label, then Save." }
                return
            }
            status.text = "Cutting out…"
            cutout(bmp, x, y) { r ->
                runOnUiThread {
                    if (r != null) { sel = r; status.text = "Object found. Pick a label, then Save." }
                    else if (hit != null) { sel = RectF(hit[0].toFloat(), hit[1].toFloat(), hit[2].toFloat(), hit[3].toFloat()); status.text = "Used Jerry's box. Pick a label, then Save." }
                    else status.text = "I couldn't find an object there. Try drawing a box."
                    invalidate()
                }
            }
        }
    }

    /** Subject cut-out with the on-device model; the object whose box holds the tap. Falls back to null. */
    private fun cutout(bmp: Bitmap, x: Float, y: Float, cb: (RectF?) -> Unit) {
        try {
            val opts = SubjectSegmenterOptions.Builder().enableMultipleSubjects(
                SubjectSegmenterOptions.SubjectResultOptions.Builder().build()).build()
            SubjectSegmentation.getClient(opts).process(InputImage.fromBitmap(bmp, 0))
                .addOnSuccessListener { res ->
                    val s = res.subjects.filter { x >= it.startX && x <= it.startX + it.width && y >= it.startY && y <= it.startY + it.height }
                        .minByOrNull { it.width * it.height }
                    cb(s?.let { RectF(it.startX.toFloat(), it.startY.toFloat(), (it.startX + it.width).toFloat(), (it.startY + it.height).toFloat()) })
                }
                .addOnFailureListener { cb(null) }
        } catch (_: Throwable) { cb(null) }
    }

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        val bmp = shot
        if (bmp == null) { finish(); return }
        val d = resources.displayMetrics.density
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setBackgroundColor(Color.BLACK) }
        canvasView = Canv(this, bmp)
        root.addView(canvasView, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        status = TextView(this).apply { setTextColor(Color.WHITE); textSize = 13f; setPadding((12 * d).toInt(), (6 * d).toInt(), (12 * d).toInt(), 0)
            text = "Draw a box, or tap an object. Cyan boxes are Jerry's guesses; tap one to correct it." }
        root.addView(status)
        fun chip(t: String, on: () -> Unit) = TextView(this).apply {
            text = t; setTextColor(Color.WHITE); textSize = 14f; gravity = Gravity.CENTER
            setPadding((12 * d).toInt(), (8 * d).toInt(), (12 * d).toInt(), (8 * d).toInt())
            setBackgroundColor(Color.parseColor("#33FFFFFF")); setOnClickListener { on() }
            layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { setMargins((4 * d).toInt(), (6 * d).toInt(), (4 * d).toInt(), (6 * d).toInt()) }
        }
        val modes = LinearLayout(this).apply { gravity = Gravity.CENTER }
        modes.addView(chip("Box") { mode = Mode.BOX; status.text = "Drag a box." })
        modes.addView(chip("Outline") { mode = Mode.FREE; status.text = "Draw round it with your finger." })
        modes.addView(chip("Cutout (tap)") { mode = Mode.CUT; status.text = "Tap the object." })
        root.addView(modes)
        val chips = LinearLayout(this)
        fun fill() {
            chips.removeAllViews()
            for (l in LabelStore.labels(this)) chips.addView(chip(if (l == label) "● $l" else l) { label = l; fill(); status.text = "Label: $l" })
        }
        fill()
        root.addView(HorizontalScrollView(this).apply { addView(chips) })
        val newLabel = EditText(this).apply { hint = "or type a new label"; setTextColor(Color.WHITE); setHintTextColor(Color.GRAY); inputType = InputType.TYPE_CLASS_TEXT; textSize = 14f
            setPadding((12 * d).toInt(), 0, (12 * d).toInt(), 0) }
        root.addView(newLabel)
        val bar = LinearLayout(this).apply { gravity = Gravity.CENTER }
        bar.addView(chip("Save") {
            val r = canvasView.sel
            val name = newLabel.text.toString().trim().ifEmpty { label }
            if (r == null || r.width() < 20 || r.height() < 20) { status.text = "Select something first." }
            else {
                val box = intArrayOf(r.left.toInt(), r.top.toInt(), r.right.toInt(), r.bottom.toInt())
                LabelStore.add(this, name, pkg, box, bmp.width, bmp.height, bmp)
                saved.add(name to box); canvasView.sel = null; newLabel.setText(""); label = name.lowercase(); fill()
                status.text = "Saved “$name”. Jerry has ${LabelStore.count(this)} examples."; canvasView.invalidate()
            }
        })
        bar.addView(chip("Done") { finish() })
        root.addView(bar)
        setContentView(root)
        Toast.makeText(this, "Teaching on the frozen screen", Toast.LENGTH_SHORT).show()
    }

    override fun onDestroy() { super.onDestroy(); shot = null }
}
