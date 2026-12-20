package com.techmallu.jerry

import android.content.Context
import android.graphics.Rect
import org.json.JSONArray
import org.json.JSONObject
import java.io.BufferedReader
import java.io.InputStreamReader

/**
 * Exact touches for teach mode on a rooted phone. Some apps (cameras, games, custom views) never tell Android
 * accessibility that a button was clicked, so this reads the touch screen directly (getevent) and works out
 * where the finger went down and came up. The accessibility tree, captured the moment the finger lands,
 * says which button was under it. Keyboard taps are skipped. Without root, Teach falls back to click events.
 */
object TouchWatch {
    @Volatile var active = false
    @Volatile private var proc: Process? = null
    private var maxX = 0
    private var maxY = 0
    private var dev = ""

    private fun probe(): Boolean {
        if (dev.isNotEmpty()) return true
        val out = Priv.su("getevent -pl")?.second ?: return false
        // blocks start with "add device N: /dev/input/eventX"
        val blocks = out.split(Regex("(?m)^add device \\d+: "))
        for (b in blocks) {
            val d = Regex("^(/dev/input/event\\d+)").find(b)?.groupValues?.get(1) ?: continue
            val mx = Regex("ABS_MT_POSITION_X\\s*:.*?max (\\d+)").find(b)?.groupValues?.get(1)?.toIntOrNull() ?: continue
            val my = Regex("ABS_MT_POSITION_Y\\s*:.*?max (\\d+)").find(b)?.groupValues?.get(1)?.toIntOrNull() ?: continue
            dev = d; maxX = mx; maxY = my
            return true
        }
        return false
    }

    fun start(ctx: Context) {
        if (active) return
        if (!Priv.hasRoot()) return
        if (!probe()) return
        active = true
        val dm = ctx.resources.displayMetrics
        val sw = dm.widthPixels; val sh = dm.heightPixels
        Thread {
            try {
                val p = ProcessBuilder("su", "-c", "getevent -l $dev").redirectErrorStream(true).start()
                proc = p
                val rd = BufferedReader(InputStreamReader(p.inputStream))
                var down = false; var slot = 0
                var x = -1; var y = -1; var sx = -1; var sy = -1; var t0 = 0L
                var startSet = false
                var snap: JerryAccessibilityService.Snapshot? = null
                var ime: Rect? = null
                fun hex(l: String) = l.trim().substringAfterLast(' ').toLongOrNull(16)?.toInt() ?: -1
                while (active) {
                    val line = rd.readLine() ?: break
                    when {
                        line.contains("ABS_MT_SLOT") -> slot = hex(line)
                        slot != 0 && !line.contains("SYN_REPORT") -> {}
                        line.contains("ABS_MT_POSITION_X") -> x = hex(line)
                        line.contains("ABS_MT_POSITION_Y") -> y = hex(line)
                        line.contains("BTN_TOUCH") && line.trim().endsWith("DOWN") -> { down = true; startSet = false; t0 = System.currentTimeMillis() }
                        line.contains("ABS_MT_TRACKING_ID") -> {
                            if (line.trim().endsWith("ffffffff")) {
                                if (down) { down = false; finish(ctx, sx, sy, x, y, System.currentTimeMillis() - t0, snap, ime, sw, sh) }
                            } else if (!down) { down = true; startSet = false; t0 = System.currentTimeMillis() }
                        }
                        line.contains("BTN_TOUCH") && line.trim().endsWith("UP") -> {
                            if (down) { down = false; finish(ctx, sx, sy, x, y, System.currentTimeMillis() - t0, snap, ime, sw, sh) }
                        }
                        line.contains("SYN_REPORT") && down && !startSet && x >= 0 && y >= 0 -> {
                            startSet = true; sx = x; sy = y
                            // the screen as it is before the app reacts to the tap
                            val svc = JerryAccessibilityService.instance
                            snap = try { svc?.snapshot() } catch (_: Throwable) { null }
                            ime = try { svc?.imeRect() } catch (_: Throwable) { null }
                        }
                    }
                }
            } catch (_: Throwable) {
            } finally {
                active = false
                try { proc?.destroy() } catch (_: Throwable) {}
                proc = null
            }
        }.also { it.isDaemon = true }.start()
    }

    fun stop() {
        active = false
        try { proc?.destroy() } catch (_: Throwable) {}
        proc = null
        // the su child can outlive destroy(): stop any getevent we started
        Thread { Priv.su("pkill -f 'getevent -l'") }.start()
    }

    private fun finish(ctx: Context, sx: Int, sy: Int, ex: Int, ey: Int, ms: Long, snap: JerryAccessibilityService.Snapshot?, ime: Rect?, sw: Int, sh: Int) {
        if (!Teach.wants || Teach.running || sx < 0 || snap == null) return
        if (snap.pkg == ctx.packageName) return
        val px = sx * sw / maxOf(maxX, 1)
        val py = sy * sh / maxOf(maxY, 1)
        if (ime != null && ime.contains(px, py)) return                 // keyboard: never recorded
        val qx = ex.coerceAtLeast(0) * sw / maxOf(maxX, 1)
        val qy = ey.coerceAtLeast(0) * sh / maxOf(maxY, 1)
        val dx = qx - px; val dy = qy - py
        if (Math.hypot(dx.toDouble(), dy.toDouble()) > 45.0) {           // a swipe
            val dir = if (Math.abs(dy) >= Math.abs(dx)) (if (dy < 0) "down" else "up") else (if (dx < 0) "left" else "right")
            Brain.teachScroll(snap.pkg, dir)
            return
        }
        // the smallest button under the finger, from the screen captured just before the tap
        var best: JSONObject? = null; var bestArea = Long.MAX_VALUE
        val arr = try { JSONArray(snap.json) } catch (_: Throwable) { JSONArray() }
        for (i in 0 until arr.length()) {
            val n = arr.getJSONObject(i)
            val b = n.optJSONArray("b") ?: continue
            if (px < b.getInt(0) || px > b.getInt(2) || py < b.getInt(1) || py > b.getInt(3)) continue
            val area = (b.getInt(2) - b.getInt(0)).toLong() * (b.getInt(3) - b.getInt(1))
            if (area < bestArea && area < sw.toLong() * sh * 0.5) { best = n; bestArea = area }
        }
        val ev = JSONObject().put("pkg", snap.pkg).put("sw", sw).put("sh", sh).put("x", px).put("y", py)
        if (best != null) {
            ev.put("r", best.optString("r")).put("t", best.optString("t")).put("d", best.optString("d")).put("cl", best.optString("cl"))
                .put("b", best.getJSONArray("b"))
        } else {
            ev.put("b", JSONArray().put(px - 60).put(py - 60).put(px + 60).put(py + 60))
        }
        val out = try { JSONObject(Brain.teachEvent(ev.toString())) } catch (_: Throwable) { JSONObject() }
        val say = out.optString("say")
        if (say.isNotBlank()) android.os.Handler(android.os.Looper.getMainLooper()).post { Speaker.speak(ctx.applicationContext, say, "en") }
    }
}
