package com.techmallu.jerry

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RadialGradient
import android.graphics.RectF
import android.graphics.Shader
import android.os.SystemClock
import android.util.AttributeSet
import android.view.View
import androidx.core.graphics.ColorUtils
import kotlin.math.min
import kotlin.math.sin

/** The glowing orb. Reads [JerryBus] itself, so the activity and the overlay share one look. */
class OrbView @JvmOverloads constructor(ctx: Context, attrs: AttributeSet? = null) : View(ctx, attrs) {

    private val glow = Paint(Paint.ANTI_ALIAS_FLAG)
    private val core = Paint(Paint.ANTI_ALIAS_FLAG)
    private val ring = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE }
    private val arc = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE; strokeCap = Paint.Cap.ROUND }
    private val oval = RectF()
    private var lvl = 0f

    private val redraw: () -> Unit = { invalidate() }

    override fun onAttachedToWindow() { super.onAttachedToWindow(); JerryBus.subscribe(redraw) }
    override fun onDetachedFromWindow() { JerryBus.unsubscribe(redraw); super.onDetachedFromWindow() }

    private fun colorFor(s: JState) = when (s) {
        JState.IDLE -> 0xFF7C8CFF.toInt()
        JState.LISTENING -> 0xFF00E5FF.toInt()
        JState.THINKING -> 0xFFFFC857.toInt()
        JState.SPEAKING -> 0xFFB388FF.toInt()
    }

    override fun onDraw(c: Canvas) {
        val w = width.toFloat(); val h = height.toFloat()
        val cx = w / 2; val cy = h / 2
        val base = min(w, h) / 2
        val st = JerryBus.state
        val color = colorFor(st)
        val now = SystemClock.uptimeMillis()
        lvl += (JerryBus.level - lvl) * 0.25f

        val pulse = when (st) {
            JState.LISTENING -> 1f + 0.16f * lvl
            JState.SPEAKING -> 1f + 0.07f * sin(now / 170.0).toFloat()
            JState.THINKING -> 1f + 0.03f * sin(now / 260.0).toFloat()
            JState.IDLE -> 0.92f
        }

        if (st != JState.IDLE) {
            val period = if (st == JState.THINKING) 1700f else 2400f
            for (i in 0..2) {
                val p = ((now / period) + i / 3f) % 1f
                ring.color = ColorUtils.setAlphaComponent(color, ((1f - p) * 90).toInt())
                ring.strokeWidth = base * 0.025f
                c.drawCircle(cx, cy, base * (0.42f + 0.56f * p), ring)
            }
        }

        val gr = base * 0.78f * pulse
        glow.shader = RadialGradient(
            cx, cy, gr,
            intArrayOf(ColorUtils.setAlphaComponent(color, if (st == JState.IDLE) 70 else 150), ColorUtils.setAlphaComponent(color, 0)),
            null, Shader.TileMode.CLAMP
        )
        c.drawCircle(cx, cy, gr, glow)

        val r = base * 0.38f * pulse
        core.shader = RadialGradient(
            cx - r * 0.25f, cy - r * 0.3f, r * 1.3f,
            intArrayOf(Color.WHITE, ColorUtils.blendARGB(color, Color.WHITE, 0.35f), ColorUtils.blendARGB(color, Color.BLACK, 0.45f)),
            floatArrayOf(0f, 0.4f, 1f), Shader.TileMode.CLAMP
        )
        c.drawCircle(cx, cy, r, core)

        if (st == JState.THINKING) {
            arc.color = ColorUtils.setAlphaComponent(Color.WHITE, 210)
            arc.strokeWidth = base * 0.05f
            val ar = r * 1.25f
            oval.set(cx - ar, cy - ar, cx + ar, cy + ar)
            c.drawArc(oval, (now / 4 % 360).toFloat(), 95f, false, arc)
        }

        if (st != JState.IDLE) postInvalidateDelayed(33)   // ~30 fps keeps the battery happy
    }
}
