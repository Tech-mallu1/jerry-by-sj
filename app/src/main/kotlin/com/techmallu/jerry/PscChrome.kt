package com.techmallu.jerry

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.net.Uri
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/**
 * Drives Thulasi in the real Chrome (the site refuses Jerry's own browser window). Chrome's page text comes from the accessibility tree
 * when it is rich enough, otherwise from OCR of a screenshot. The login form is a fixed-width desktop page that Chrome shows tiny, so
 * Jerry double-taps it until the labels are big enough to read, then taps and pastes (clipboard + root paste key, no accessibility typing).
 */
object PscChrome {
    const val PKG = "com.android.chrome"
    private fun svc() = JerryAccessibilityService.instance
    private fun nap(ms: Long) { try { Thread.sleep(ms) } catch (_: InterruptedException) {} }

    fun installed(ctx: Context) = Apps.installed(ctx, PKG)

    fun open(ctx: Context, url: String): Boolean = try {
        ctx.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)).setPackage(PKG).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        true
    } catch (_: Throwable) { false }

    fun w() = svc()?.resources?.displayMetrics?.widthPixels ?: 1080
    fun h() = svc()?.resources?.displayMetrics?.heightPixels ?: 2400

    // ---------------------------------------------------------------- seeing
    class Seen(val lines: List<Pair<String, IntArray>>, val bmp: Bitmap?)

    fun shot(): Bitmap? {
        val s = svc() ?: return null
        val latch = CountDownLatch(1); var b: Bitmap? = null
        s.screenshot { b = it; latch.countDown() }
        latch.await(5, TimeUnit.SECONDS)
        return b
    }

    fun ocr(bmp: Bitmap?): List<Pair<String, IntArray>> {
        if (bmp == null) return emptyList()
        val latch = CountDownLatch(1); var out: List<Pair<String, IntArray>> = emptyList()
        Ocr.lines(bmp) { ls -> out = ls.map { it.text to it.b }; latch.countDown() }
        latch.await(8, TimeUnit.SECONDS)
        return out
    }

    /** Is Chrome in front? */
    fun inChrome(): Boolean = try { svc()?.snapshot()?.pkg == PKG } catch (_: Exception) { false }

    private fun a11yNodes(): JSONArray? {
        val sn = try { svc()?.snapshot() } catch (_: Exception) { null } ?: return null
        if (sn.pkg != PKG) return null
        val a = try { JSONArray(sn.json) } catch (_: Exception) { return null }
        var texts = 0
        for (i in 0 until a.length()) if (a.getJSONObject(i).optString("t").length > 1) texts++
        return if (texts >= 12) a else null
    }

    /** Text boxes for psc.py. Login page from OCR gets edit boxes and a captcha picture synthesised from the label positions. */
    fun nodes(): String {
        a11yNodes()?.let { a ->
            if (!looksLikeLoginNeedingSynth(a)) return a.toString()
        }
        val bmp = shot()
        val lines = ocr(bmp)
        val arr = JSONArray()
        for ((t, b) in lines) arr.put(JSONObject().put("t", t).put("d", "").put("r", "").put("cl", "android.view.View").put("c", false).put("e", false).put("b", JSONArray(b.toList())))
        synthLogin(lines)?.forEach { arr.put(it) }
        return arr.toString()
    }

    /** A rich a11y tree of the login page lacks its input boxes sometimes; then fall through to OCR. */
    private fun looksLikeLoginNeedingSynth(a: JSONArray): Boolean {
        var login = false; var edits = 0
        for (i in 0 until a.length()) {
            val o = a.getJSONObject(i)
            val t = o.optString("t")
            if (t.contains("Registered User Login", true) || t.startsWith("Access Code", true)) login = true
            if (o.optBoolean("e") || o.optString("cl").contains("EditText")) edits++
        }
        return login && edits < 3
    }

    private fun synthLogin(lines: List<Pair<String, IntArray>>): List<JSONObject>? {
        val uid = lines.firstOrNull { Regex("^user\\s*id", RegexOption.IGNORE_CASE).containsMatchIn(it.first.trim()) } ?: return null
        val pw = lines.firstOrNull { Regex("^password", RegexOption.IGNORE_CASE).containsMatchIn(it.first.trim()) } ?: return null
        val ac = lines.firstOrNull { Regex("^access\\s*code", RegexOption.IGNORE_CASE).containsMatchIn(it.first.trim()) } ?: return null
        val lh = maxOf(8, ac.second[3] - ac.second[1])
        val left = minOf(uid.second[0], pw.second[0], ac.second[0])
        val width = maxOf(ac.second[2] - left, (10.5f * lh).toInt())
        fun edit(l: Pair<String, IntArray>, extra: Float = 1.8f): IntArray {
            val cy = ((l.second[1] + l.second[3]) / 2 + extra * lh).toInt()
            return intArrayOf(left, cy - (0.55f * lh).toInt(), left + width, cy + (0.55f * lh).toInt())
        }
        val img = intArrayOf(left, ac.second[3] + (0.2f * lh).toInt(), left + (0.95f * width).toInt(), ac.second[3] + (3.2f * lh).toInt())
        val code = edit(ac, 4.8f)
        fun ed(b: IntArray) = JSONObject().put("t", "").put("d", "").put("r", "").put("cl", "android.widget.EditText").put("c", true).put("e", true).put("b", JSONArray(b.toList()))
        return listOf(ed(edit(uid)), ed(edit(pw)), ed(code),
            JSONObject().put("t", "").put("d", "").put("r", "captcha").put("cl", "android.widget.ImageView").put("c", false).put("e", false).put("b", JSONArray(img.toList())))
    }

    // ---------------------------------------------------------------- acting
    fun tap(b: IntArray) { svc()?.tapRect(b) }

    /** Make the page big enough to read: double-tap the login form until its labels are tall enough. */
    fun zoomLogin() {
        repeat(3) {
            val lines = ocr(shot())
            val ac = lines.firstOrNull { Regex("^(access\\s*code|user\\s*id)", RegexOption.IGNORE_CASE).containsMatchIn(it.first.trim()) }
            val hdr = lines.firstOrNull { it.first.contains("Registered User", true) }
            val ref = ac ?: hdr ?: return
            if (ref.second[3] - ref.second[1] >= 26) return
            val c = hdr?.second ?: ref.second
            svc()?.doubleTapAt((c[0] + c[2]) / 2, c[3] + (h() * 0.04f).toInt())
            nap(1_200)
        }
    }

    /** Real key events through root: works in any focused web input (the clipboard paste key did not in Chrome). */
    private fun suType(text: String): Boolean {
        if (text.any { it.code > 126 || it.code < 32 }) return false
        val esc = text.replace("%", "%25").replace(" ", "%s").replace("'", "'\\''")
        val r = Priv.su("input text '$esc'")
        return r != null && r.first == 0
    }

    /** Tap a text box, then type [text]: root key events first, then clipboard paste, then accessibility typing. */
    fun typeInto(ctx: Context, box: IntArray, text: String): Boolean {
        val s = svc() ?: return false
        s.tapRect(box); nap(800)
        if (suType(text)) { nap(400); return true }
        try {
            val cm = ctx.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
            cm.setPrimaryClip(ClipData.newPlainText("jerry", text)); nap(150)
            val r = Priv.su("input keyevent 279"); nap(500)
            if (r != null && r.first == 0) return true
        } catch (_: Throwable) {}
        return s.typeText(text, true)
    }

    /** The "Enter the OTP" page that follows a correct login. Returns the text line it is anchored on, or null. */
    fun otpAnchor(): Pair<String, IntArray>? =
        ocr(shot()).firstOrNull { Regex("enter the otp|otp received", RegexOption.IGNORE_CASE).containsMatchIn(it.first) }

    fun zoomAt(x: Int, y: Int) { svc()?.doubleTapAt(x, y); nap(1_200) }

    fun clearClipboard(ctx: Context) {
        try { (ctx.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager).setPrimaryClip(ClipData.newPlainText("", "")) } catch (_: Throwable) {}
    }

    fun enter() { Priv.su("input keyevent 66"); nap(300) }

    /** Tap the first thing on screen whose text matches one of [labels]. */
    fun clickLabel(labels: List<String>, exact: Boolean): Boolean {
        val ls = labels.map { it.lowercase() }
        val a = a11yNodes()
        if (a != null) {
            for (i in 0 until a.length()) {
                val o = a.getJSONObject(i)
                val t = (o.optString("t").ifEmpty { o.optString("d") }).trim().lowercase()
                if (t.isNotEmpty() && ls.any { if (exact) t == it else t.contains(it) }) {
                    val b = o.getJSONArray("b"); svc()?.tapRect(intArrayOf(b.getInt(0), b.getInt(1), b.getInt(2), b.getInt(3))); return true
                }
            }
        }
        val lines = ocr(shot())
        val hit = lines.firstOrNull { l -> val t = l.first.trim().lowercase(); ls.any { if (exact) t == it else t.contains(it) } } ?: return false
        svc()?.tapRect(hit.second); return true
    }

    fun scrollDown() { svc()?.swipe("down"); nap(700) }
    fun back() { svc()?.back(); nap(900) }

    /** Crop the captcha picture out of the current screen and read it. */
    fun readCaptcha(imgBox: IntArray): String? {
        val bmp = shot() ?: return null
        val pad = 6
        val l = (imgBox[0] - pad).coerceIn(0, bmp.width - 2); val t = (imgBox[1] - pad).coerceIn(0, bmp.height - 2)
        val r = (imgBox[2] + pad).coerceIn(l + 1, bmp.width); val b = (imgBox[3] + pad).coerceIn(t + 1, bmp.height)
        val latch = CountDownLatch(1); var guess: List<String> = emptyList()
        Ocr.readCode(bmp, intArrayOf(l, t, r, b)) { guess = it; latch.countDown() }
        latch.await(10, TimeUnit.SECONDS)
        return guess.firstOrNull()
    }
}
