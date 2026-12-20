package com.techmallu.jerry

import android.content.Context
import org.json.JSONArray

/**
 * Presses the buttons of the phone's own "Remote for Android TV" app: opens it, checks it is connected, presses the key n times.
 * The d-pad arrows have no text, so they are tapped by their place on screen; every other button is found by its label.
 */
object TvRemote {
    private fun svc() = JerryAccessibilityService.instance
    private fun nap(ms: Long) { try { Thread.sleep(ms) } catch (_: InterruptedException) {} }

    private val LABELS = mapOf(
        "power" to listOf("Power"), "input" to listOf("Input"), "settings" to listOf("Settings"),
        "ok" to listOf("OK"), "back" to listOf("Back"), "home" to listOf("Home"), "menu" to listOf("Menu"),
        "vol_up" to listOf("VOL +", "VOL+"), "vol_down" to listOf("VOL –", "VOL −", "VOL -", "VOL—"), "mute" to listOf("Mute"),
        "ch_up" to listOf("CH +", "CH+"), "ch_down" to listOf("CH –", "CH −", "CH -"), "guide" to listOf("Guide"),
        "play_pause" to listOf("Play / Pause", "Play/Pause", "Play"), "rew" to listOf("«"), "ff" to listOf("»"))
    // d-pad centres as fractions of the screen (from the remote app's layout)
    private val FRAC = mapOf(
        "power" to (0.19f to 0.22f), "input" to (0.5f to 0.22f), "settings" to (0.81f to 0.22f),
        "back" to (0.19f to 0.596f), "home" to (0.5f to 0.596f), "menu" to (0.81f to 0.596f),
        "vol_down" to (0.19f to 0.667f), "mute" to (0.5f to 0.667f), "vol_up" to (0.81f to 0.667f),
        "ch_down" to (0.19f to 0.738f), "guide" to (0.5f to 0.738f), "ch_up" to (0.81f to 0.738f),
        "rew" to (0.19f to 0.809f), "play_pause" to (0.5f to 0.809f), "ff" to (0.81f to 0.809f),
        "ok" to (0.5f to 0.407f))
    private val PAD = mapOf("up" to (0.5f to 0.304f), "down" to (0.5f to 0.51f), "left" to (0.289f to 0.406f), "right" to (0.711f to 0.406f))

    fun findPkg(ctx: Context): String? {
        val arr = try { JSONArray(Apps.json(ctx)) } catch (_: Exception) { return null }
        val apps = (0 until arr.length()).map { arr.getJSONObject(it).getString("label").lowercase() to arr.getJSONObject(it).getString("pkg") }
        return apps.firstOrNull { it.first == "remote for android tv" }?.second
            ?: apps.firstOrNull { it.first.contains("remote") && it.first.contains("android tv") }?.second
            ?: apps.firstOrNull { it.first.contains("tv remote") || it.first.contains("remote for") && it.first.contains("tv") }?.second
    }

    /** Blocking. Returns what to say ("" = nothing). Call off the main thread. */
    fun run(ctx: Context, key: String, n: Int, app: String): Pair<Boolean, String> {
        val s = svc() ?: return false to "Turn on Jerry's accessibility service first."
        val pkg = findPkg(ctx) ?: return false to "I couldn't find your Remote for Android TV app."
        Actions.openApp(ctx, pkg)
        // The app opens on a device list ("Living Room TV - paired - tap to open remote"); tap the paired TV, then wait for "Connected".
        val end = System.currentTimeMillis() + 25_000
        var ready = false
        var pickedAt = 0L
        var unreachableSince = 0L
        while (System.currentTimeMillis() < end) {
            nap(700)
            val sn = try { s.snapshot() } catch (_: Exception) { null }
            if (sn == null || sn.pkg != pkg) continue
            val j = sn.json
            if (Regex("unreachable|offline", RegexOption.IGNORE_CASE).containsMatchIn(j)) {
                if (unreachableSince == 0L) unreachableSince = System.currentTimeMillis()
                if (System.currentTimeMillis() - unreachableSince > 7_000) return false to "The TV is unreachable. Check that it is on and on the same Wi-Fi."
                continue
            }
            unreachableSince = 0L
            if (j.contains("VOL", true) && j.contains("Power") && j.contains("Connected", true) && !j.contains("Connecting", true)) { ready = true; break }
            if (j.contains("tap to open remote", true) || j.contains("Rescan Wi-Fi", true)) {
                if (System.currentTimeMillis() - pickedAt > 5_000) {
                    pickedAt = System.currentTimeMillis()
                    press(s, pkg, listOf("tap to open remote", "paired"))
                }
            }
        }
        if (!ready) return false to "I couldn't connect the remote app to your TV."
        nap(3_200)                                                       // the TV link needs a moment after "Connecting..." or the first presses are lost

        val dm = ctx.resources.displayMetrics
        var ok = true
        if (key == "app") {
            ok = tapLabel(s, pkg, listOf(app))
            if (!ok) { s.swipe("down"); nap(600); ok = tapLabel(s, pkg, listOf(app)) }
            return ok to (if (ok) "Opening $app on the TV." else "I couldn't find $app in the remote's apps.")
        }
        val pad = PAD[key]
        for (i in 0 until n) {
            val viaLabel = pad == null && key != "ok" && tapLabel(s, pkg, LABELS[key] ?: return false to "I don't know that TV button.")
            if (!viaLabel) {                                                              // d-pad arrows have no text; other buttons fall back to their place on screen
                val (fx, fy) = pad ?: FRAC[key] ?: return false to "I don't know that TV button."
                val x = (dm.widthPixels * fx).toInt(); val y = (dm.heightPixels * fy).toInt()
                s.pressAt(x, y)
            }
            nap(if (n > 1) 420 else 250)
        }
        nap(400)                                                                          // stay in the remote app: Back here would only return to the TV list
        val say = when (key) { "power" -> "Power pressed on the TV."; "mute" -> "TV mute pressed."; "play_pause" -> "Play pause pressed on the TV."; else -> "" }
        return true to say
    }

    /** A real finger tap on the centre of the button found by its label. The remote's buttons are custom-drawn and ignore accessibility clicks. */
    private fun tapLabel(s: JerryAccessibilityService, pkg: String, labels: List<String>): Boolean {
        val sn = try { s.snapshot() } catch (_: Exception) { null } ?: return false
        if (sn.pkg != pkg) return false
        val a = try { JSONArray(sn.json) } catch (_: Exception) { return false }
        val ls = labels.map { it.lowercase() }
        for (exact in listOf(true, false)) {
            for (i in 0 until a.length()) {
                val o = a.getJSONObject(i)
                val txt = (o.optString("t").ifEmpty { o.optString("d") }).trim().lowercase()
                if (txt.isEmpty() || ls.none { if (exact) txt == it else txt.contains(it) }) continue
                val b = o.optJSONArray("b") ?: continue
                val r = intArrayOf(b.getInt(0), b.getInt(1), b.getInt(2), b.getInt(3))
                if (r[2] - r[0] < 10 || r[3] - r[1] < 10) continue
                val cx = (r[0] + r[2]) / 2; val cy = (r[1] + r[3]) / 2
                s.pressAt(cx, cy); return true
            }
        }
        return false
    }

    private fun press(s: JerryAccessibilityService, pkg: String, labels: List<String>): Boolean {
        val latch = java.util.concurrent.CountDownLatch(1)
        var ok = false
        s.waitAndClick(labels, setOf(pkg), false, 2_500, 0) { ok = it; latch.countDown() }
        latch.await(4, java.util.concurrent.TimeUnit.SECONDS)
        return ok
    }
}
