package com.techmallu.jerry

import android.content.Context
import android.os.Handler
import android.os.Looper
import org.json.JSONObject

/**
 * Drives the phone's own Mi Camera (com.android.camera) through the accessibility service.
 * Every action tries the on-screen label first and falls back to a tap at a remembered screen position
 * (fractions of the screen, taken from the Mi Camera layout). Hardware volume-key shutter is not
 * possible from an accessibility service, so the shutter is always a tap.
 */
object MiCamera {
    const val PKG = "com.android.camera"
    private val ui = Handler(Looper.getMainLooper())
    private val TIMER = Regex("^\\d{1,2}:\\d{2}$")

    // bottom carousel: label to x position (y is the same row for all)
    private val CAROUSEL = mapOf(
        "Documents" to 0.16f, "Video" to 0.35f, "Photo" to 0.50f,
        "Portrait" to 0.67f, "Night" to 0.83f, "More" to 0.95f
    )
    private const val CAROUSEL_Y = 0.755f

    // the "More" grid: label to (x, y)
    private val GRID = mapOf(
        "64MP" to (0.21f to 0.215f), "Short video" to (0.50f to 0.215f), "Panorama" to (0.79f to 0.215f),
        "VLOG" to (0.21f to 0.349f), "Slow motion" to (0.50f to 0.349f), "Time-lapse" to (0.79f to 0.349f),
        "Movie effects" to (0.21f to 0.483f), "Long exposure" to (0.50f to 0.483f), "Dual video" to (0.79f to 0.483f),
        "Clone" to (0.21f to 0.618f)
    )
    private val SHUTTER_XY = 0.50f to 0.851f
    private val FLIP_XY = 0.786f to 0.851f
    private val GALLERY_XY = 0.213f to 0.851f
    private val ZOOM_Y = 0.687f
    private val ZOOM_X = mapOf("0.6" to 0.38f, "1X" to 0.50f, "1" to 0.50f, "2" to 0.62f)

    private fun svc() = JerryAccessibilityService.instance
    private fun later(ms: Long, f: () -> Unit) { ui.postDelayed({ try { f() } catch (_: Exception) {} }, ms) }

    fun run(ctx: Context, a: JSONObject, done: (Boolean) -> Unit) {
        val s = svc()
        if (s == null) { done(false); return }
        val cmd = a.optString("cmd", "open")
        if (!Actions.openApp(ctx, PKG)) { done(false); return }
        if (cmd == "open") { later(1_200) { done(true) }; return }
        waitForeground(s, 2_500) { up ->
            if (!up) { done(false); return@waitForeground }
            later(500) { normalise(s, cmd) { perform(s, cmd, a, done) } }
        }
    }

    private fun waitForeground(s: JerryAccessibilityService, ms: Long, cb: (Boolean) -> Unit) {
        val end = System.currentTimeMillis() + ms
        fun poll() {
            if (s.foregroundPkg() == PKG) cb(true)
            else if (System.currentTimeMillis() > end) cb(false)
            else later(250) { poll() }
        }
        poll()
    }

    private fun recording(s: JerryAccessibilityService) = s.screenHasRegex(TIMER)

    /** Get to a known starting state: stop any recording, close the More grid. */
    private fun normalise(s: JerryAccessibilityService, cmd: String, next: () -> Unit) {
        if (recording(s) && cmd != "video_stop") {
            shutter(s)
            later(700) { next() }
            return
        }
        next()
    }

    private fun shutter(s: JerryAccessibilityService) {
        if (!s.clickByLabel("id:shutter") && !s.clickByLabel("Shutter")) s.tapNorm(SHUTTER_XY.first, SHUTTER_XY.second)
    }

    private fun gridOpen(s: JerryAccessibilityService) = s.screenHasText("VLOG") && s.screenHasText("64MP")

    private fun carousel(s: JerryAccessibilityService, name: String) {
        if (gridOpen(s)) {
            // leave the grid first
            if (!s.clickByLabel("Photo")) s.tapNorm(0.50f, CAROUSEL_Y)
        }
        if (!s.clickByLabel(name)) s.tapNorm(CAROUSEL.getValue(name), CAROUSEL_Y)
    }

    private fun selectMode(s: JerryAccessibilityService, mode: String, next: () -> Unit) {
        val m = mode.trim()
        val carouselName = CAROUSEL.keys.firstOrNull { it.equals(m, true) }
        if (carouselName != null) {
            carousel(s, carouselName)
            later(700) { next() }
            return
        }
        val gridName = GRID.keys.firstOrNull { it.equals(m, true) }
        if (gridName == null) { next(); return }
        if (!gridOpen(s)) {
            if (!s.clickByLabel("More")) s.tapNorm(CAROUSEL.getValue("More"), CAROUSEL_Y)
            later(800) { pickGrid(s, gridName, next) }
        } else pickGrid(s, gridName, next)
    }

    private fun pickGrid(s: JerryAccessibilityService, name: String, next: () -> Unit) {
        if (!s.clickByLabel(name)) {
            val p = GRID.getValue(name)
            s.tapNorm(p.first, p.second)
        }
        later(800) { next() }
    }

    private fun perform(s: JerryAccessibilityService, cmd: String, a: JSONObject, done: (Boolean) -> Unit) {
        when (cmd) {
            "photo" -> selectMode(s, "Photo") {
                if (a.optBoolean("shoot", true)) { shutter(s); later(900) { done(true) } } else done(true)
            }
            "selfie" -> selectMode(s, "Photo") {
                flip(s)
                later(1_000) { shutter(s); later(900) { done(true) } }
            }
            "switch" -> { flip(s); later(900) { done(true) } }
            "mode" -> selectMode(s, a.optString("mode", "Photo")) {
                if (a.optBoolean("shoot", false)) { shutter(s); later(900) { done(true) } } else done(true)
            }
            "video_start" -> selectMode(s, "Video") {
                shutter(s)
                later(900) {
                    if (recording(s)) done(true)
                    else { shutter(s); later(900) { done(recording(s)) } }     // retry once
                }
            }
            "video_stop" -> {
                if (!recording(s)) { done(true); return }
                shutter(s)
                later(800) { done(!recording(s)) }
            }
            "zoom" -> {
                val z = a.optString("zoom", "1X")
                val key = if (z == "1") "1X" else z
                val label = when (key) { "0.6" -> "0.6"; "2" -> "2"; else -> "1X" }
                if (!s.clickByLabel(label)) s.tapNorm(ZOOM_X[key] ?: 0.50f, ZOOM_Y)
                later(500) { done(true) }
            }
            "flash" -> { if (!s.clickByLabel("Flash")) s.tapNorm(0.073f, 0.082f); later(400) { done(true) } }
            "hdr" -> { if (!s.clickByLabel("HDR")) s.tapNorm(0.285f, 0.082f); later(400) { done(true) } }
            "gallery" -> {
                if (!s.clickByLabel("Gallery") && !s.clickByLabel("id:thumbnail")) s.tapNorm(GALLERY_XY.first, GALLERY_XY.second)
                later(900) { done(true) }
            }
            else -> done(false)
        }
    }

    private fun flip(s: JerryAccessibilityService) {
        if (!s.clickByLabel("Switch camera") && !s.clickByLabel("Front and back camera") && !s.clickByLabel("id:camera_picker"))
            s.tapNorm(FLIP_XY.first, FLIP_XY.second)
    }
}
