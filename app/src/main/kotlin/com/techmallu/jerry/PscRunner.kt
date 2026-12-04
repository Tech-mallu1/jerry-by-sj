package com.techmallu.jerry

import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.net.Uri
import android.os.Build
import android.os.PowerManager
import androidx.core.app.NotificationCompat
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/**
 * KPSC Thulasi, start to finish, on a background thread: open the site, log in (your saved ID and password; the captcha is read
 * from a screenshot, and if that fails you say it), open Notifications, press Check Eligibility on every post, and tell you which
 * ones you can apply for. It never submits an application: "apply psc 175" only opens that post's Apply page.
 *
 * Screen reading is in psc.py (page kind, login boxes, posts, result); this file does the waiting and tapping.
 */
object PscRunner {
    private const val URL = "https://thulasi.psc.kerala.gov.in/thulasi/"
    @Volatile private var gen = 0
    @Volatile private var running = false
    @Volatile private var pendingCode: String? = null

    fun cancel() { gen++; running = false }

    fun supplyCode(code: String) { pendingCode = code }

    fun start(ctx: Context, mode: String, arg: String) {
        if (running) { say(ctx, "I'm already checking Thulasi."); return }
        val my = ++gen
        running = true
        Thread {
            var wl: PowerManager.WakeLock? = null
            try {
                @Suppress("DEPRECATION")
                wl = (ctx.getSystemService(Context.POWER_SERVICE) as PowerManager)
                    .newWakeLock(PowerManager.SCREEN_DIM_WAKE_LOCK or PowerManager.ACQUIRE_CAUSES_WAKEUP, "jerry:psc").also { it.acquire(12 * 60_000L) }
                work(ctx.applicationContext, mode, arg, my)
            } catch (e: Throwable) {
                say(ctx, "The Thulasi check stopped: ${e.message ?: "something went wrong"}.")
            } finally {
                try { wl?.release() } catch (_: Throwable) {}
                Brain.pscNeedCode(false)
                if (gen == my) running = false
            }
        }.also { it.isDaemon = true; it.start() }
    }

    // ------------------------------------------------------------ small blocking helpers (this thread only)
    private fun say(ctx: Context, msg: String) { JerryBus.heard(msg); Speaker.speak(ctx, msg, "en") }
    private fun note(msg: String) { JerryBus.heard(msg) }
    private fun nap(ms: Long) { try { Thread.sleep(ms) } catch (_: InterruptedException) {} }
    private fun live(my: Int) = gen == my

    private fun scan(): JSONObject? {
        val snap = try { JerryAccessibilityService.instance?.snapshot() } catch (_: Exception) { null } ?: return null
        return try { JSONObject(Brain.pscScan(snap.json)) } catch (_: Exception) { null }
    }

    private fun waitKind(my: Int, kinds: Set<String>, timeoutMs: Long): JSONObject? {
        val end = System.currentTimeMillis() + timeoutMs
        while (live(my) && System.currentTimeMillis() < end) {
            val s = scan()
            if (s != null && s.optString("kind") in kinds) return s
            nap(700)
        }
        return null
    }

    private fun box(a: JSONArray) = IntArray(4) { a.getInt(it) }

    private fun tapAt(svc: JerryAccessibilityService, x: Int, y: Int) = svc.tapRect(intArrayOf(x - 14, y - 14, x + 14, y + 14))

    private fun clickLabel(svc: JerryAccessibilityService, labels: List<String>, exact: Boolean, timeout: Long): Boolean {
        val latch = CountDownLatch(1)
        var ok = false
        svc.waitAndClick(labels, null, exact, timeout, 0) { ok = it; latch.countDown() }
        latch.await(timeout + 3_000, TimeUnit.MILLISECONDS)
        return ok
    }

    private fun shot(svc: JerryAccessibilityService): Bitmap? {
        if (Build.VERSION.SDK_INT < 30) return null
        val latch = CountDownLatch(1)
        var b: Bitmap? = null
        svc.screenshot { b = it; latch.countDown() }
        latch.await(8, TimeUnit.SECONDS)
        return b
    }

    /** Paste [text] into the focused box with the root shell (works when the page does not accept typed text). */
    private fun paste(ctx: Context, text: String): Boolean = try {
        val cm = ctx.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
        cm.setPrimaryClip(ClipData.newPlainText("jerry", text))
        Priv.su("input keycombination 113 29")            // select all, so a retry replaces what is there
        nap(150)
        val r = Priv.su("input keyevent 279")
        nap(350)
        r != null && r.first == 0
    } catch (_: Throwable) { false }

    private fun clearClip(ctx: Context) {
        try { (ctx.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager).setPrimaryClip(ClipData.newPlainText("", "")) } catch (_: Throwable) {}
    }

    /** Put [text] in one of the login boxes. The page moves when the keyboard opens, so the box is looked up again every time. */
    private fun typeField(ctx: Context, svc: JerryAccessibilityService, my: Int, which: String, text: String): Boolean {
        val s = waitKind(my, setOf("login"), 6_000) ?: return false
        val L = s.optJSONObject("login") ?: return false
        if (!L.optBoolean("ok")) return false
        svc.tapRect(box(L.getJSONArray(which)))
        nap(500)
        return svc.typeText(text, true) || paste(ctx, text)
    }

    /** What Jerry can see right now, in a few words (for when it gets stuck). */
    private fun diag(svc: JerryAccessibilityService): String {
        val snap = try { svc.snapshot() } catch (_: Exception) { null } ?: return "I can't read the screen at all."
        val arr = try { JSONArray(snap.json) } catch (_: Exception) { JSONArray() }
        var edits = 0
        for (i in 0 until arr.length()) { val o = arr.getJSONObject(i); if (o.optBoolean("e") || o.optString("cl").contains("EditText", true)) edits++ }
        return "I can see ${arr.length()} items on the screen and $edits text boxes."
    }

    // ---- reading the login page as a picture, for when the page's own controls can't be read or typed into
    private class Geo(val l: Int, val p: Double, val user: IntArray, val pass: IntArray?, val acc: IntArray, val login: IntArray?)

    private fun geometry(svc: JerryAccessibilityService): Geo? {
        val bmp = shot(svc) ?: return null
        val latch = CountDownLatch(1)
        var lines: List<Ocr.Line> = emptyList()
        Ocr.lines(bmp) { lines = it; latch.countDown() }
        latch.await(10, TimeUnit.SECONDS)
        fun find(rx: String) = lines.firstOrNull { Regex(rx, RegexOption.IGNORE_CASE).containsMatchIn(it.text.trim()) }?.b
        val user = find("^user\\s*id") ?: return null
        val acc = find("access\\s*code") ?: return null
        val pass = find("^pass\\s*word")
        val p = if (pass != null) (pass[1] - user[1]).toDouble() else (acc[1] - user[1]) / 2.0
        if (p < 8) return null
        return Geo(user[0], p, user, pass, acc, find("^log\\s*in\\s*$"))
    }

    private fun ocrLogin(ctx: Context, svc: JerryAccessibilityService, cred: Pair<String, String>, my: Int): Boolean {
        var zoom = 0
        var codeFails = 0
        var rounds = 0
        while (live(my) && rounds++ < 8) {
            val g = geometry(svc) ?: run { nap(1_500); null } ?: continue
            if (g.p < 42 && zoom < 2) {                              // the page is zoomed out: double-tap the login box to zoom in
                svc.doubleTapAt(g.l + (1.5 * g.p).toInt(), g.user[3] + (0.34 * g.p).toInt())
                zoom++; nap(1_500); continue
            }
            note("Thulasi: reading the login page")
            val capTop = g.acc[3] + (0.05 * g.p).toInt(); val capBot = g.acc[3] + (0.85 * g.p).toInt()
            val bmp = shot(svc) ?: continue
            val latch = CountDownLatch(1)
            var guess: List<String> = emptyList()
            Ocr.readCode(bmp, intArrayOf(g.l - 4, capTop, g.l + (3.3 * g.p).toInt(), capBot)) { guess = it; latch.countDown() }
            latch.await(10, TimeUnit.SECONDS)
            var code = guess.firstOrNull()
            if (code == null && codeFails < 3) {
                codeFails++
                tapAt(svc, g.l + (3.2 * g.p).toInt(), g.acc[3] + (0.7 * g.p).toInt()); nap(1_300)
                continue
            }
            if (code == null) {
                code = askForCode(ctx, svc, intArrayOf(g.l + (3.2 * g.p).toInt(), g.acc[3] + (0.2 * g.p).toInt()), my) ?: return false
                if (code.isEmpty()) return true
            }
            val items = listOf(Triple("user", cred.first, 0.0), Triple("pass", cred.second, 0.0), Triple("code", code, 0.0))
            var typed = true
            for ((which, text, _) in items) {
                val gg = geometry(svc) ?: run { typed = false; null } ?: break
                val y = when (which) {
                    "user" -> gg.user[3] + 0.34 * gg.p
                    "pass" -> (gg.pass?.get(3) ?: (gg.user[3] + gg.p.toInt())) + 0.34 * gg.p
                    else -> gg.acc[3] + 1.07 * gg.p
                }
                tapAt(svc, gg.l + (1.3 * gg.p).toInt(), y.toInt()); nap(550)
                if (!(svc.typeText(text, true) || paste(ctx, text))) { typed = false; break }
            }
            if (!typed) { nap(1_000); continue }
            nap(300)
            val r = Priv.su("input keyevent 66")                       // Enter in the access code box submits the form
            if (r == null || r.first != 0) {
                val gg = geometry(svc)
                val lb = gg?.login
                if (lb != null) svc.tapRect(lb) else if (gg != null) tapAt(svc, gg.l + (0.9 * gg.p).toInt(), (gg.acc[3] + 1.75 * gg.p).toInt())
                else svc.imeEnter()
            }
            nap(3_500)
            if (geometry(svc) == null) { clearClip(ctx); return true }   // the login labels are gone: we are in
            codeFails++
        }
        clearClip(ctx)
        return false
    }

    // ------------------------------------------------------------ the job
    private fun work(ctx: Context, mode: String, arg: String, my: Int) {
        val svc = JerryAccessibilityService.instance ?: run { say(ctx, "Please turn on Jerry in Accessibility settings first."); return }
        val cred = CredStore.get(ctx) ?: run { say(ctx, "Save your Thulasi user ID and password in Jerry's settings first."); return }
        try {
            ctx.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(URL)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        } catch (_: Throwable) { say(ctx, "I couldn't open the browser."); return }
        nap(3_500)
        if (!login(ctx, svc, cred, my)) return
        if (mode == "login") { say(ctx, "Logged in to Thulasi."); return }

        note("Thulasi: opening Notifications")
        if (!gotoSummary(svc, my)) { say(ctx, "I logged in, but I couldn't open the notifications page. " + diag(svc)); return }
        val results = JSONArray()
        val start = System.currentTimeMillis()
        val cats = waitKind(my, setOf("summary"), 8_000)?.optJSONArray("cats") ?: JSONArray()
        val labels = (0 until cats.length()).map { cats.getJSONObject(it).getString("label") }
        if (labels.isEmpty()) { say(ctx, "I couldn't see any notification categories."); return }
        for ((i, label) in labels.withIndex()) {
            if (!live(my) || System.currentTimeMillis() - start > 9 * 60_000L) break
            note("Thulasi: ${i + 1}/${labels.size} $label, ${results.length()} checked")
            if (!openCategory(svc, my, label)) continue
            val stop = processList(ctx, svc, my, label, mode, arg, results)
            if (stop) return
            if (!returnToSummary(svc, my)) break
        }
        if (!live(my)) return
        val text = Brain.pscFinish(results.toString())
        say(ctx, text)
        notify(ctx, text)
    }

    private fun login(ctx: Context, svc: JerryAccessibilityService, cred: Pair<String, String>, my: Int): Boolean {
        var submits = 0
        var codeFails = 0
        var zoomed = 0
        var typeFails = 0
        while (live(my) && submits < 5) {
            val s = waitKind(my, setOf("login", "home", "summary", "list", "result"), if (submits == 0) 12_000 else 25_000)
            if (s == null) {                                     // the page's controls can't be read: read the picture instead
                note("Thulasi: reading the screen as a picture. " + diag(svc))
                if (ocrLogin(ctx, svc, cred, my)) return true
                say(ctx, "I couldn't log in to Thulasi. " + diag(svc) + " Open the login page and try again.")
                return false
            }
            if (s.optString("kind") != "login") return true
            var Lx = s.optJSONObject("login")
            if (Lx == null || !Lx.optBoolean("ok")) {               // boxes are above the visible part: scroll up and look again
                svc.swipe("up"); nap(900)
                Lx = scan()?.optJSONObject("login")
                if (Lx == null || !Lx.optBoolean("ok")) { nap(1_200); submits++; continue }
            }
            val L: JSONObject = Lx!!
            // zoomed out (the page opens like a desktop site): double-tap the login box so it is big enough to hit
            val ub = box(L.getJSONArray("user"))
            if (ub[3] - ub[1] < 55 && zoomed < 2) {
                val pb = box(L.getJSONArray("pass"))
                svc.doubleTapAt((ub[0] + ub[2]) / 2, (ub[3] + pb[1]) / 2)
                zoomed++; nap(1_500); continue
            }
            val err = L.optString("err").lowercase()
            if (err.isNotEmpty()) {
                if (Regex("lock|block").containsMatchIn(err)) { say(ctx, "Thulasi says the account is locked. I stopped."); return false }
                if (Regex("user|password|credential").containsMatchIn(err) && !Regex("access|code|captcha").containsMatchIn(err)) {
                    say(ctx, "Thulasi did not accept the user ID or password. Check them in Jerry's settings. I stopped so the account isn't locked."); return false
                }
            }
            // 1) the captcha, while no keyboard is covering it
            var code: String? = null
            if (codeFails < 3) {
                val bmp = shot(svc)
                if (bmp != null) {
                    val img = box(L.getJSONArray("img"))
                    val latch = CountDownLatch(1)
                    var guess: List<String> = emptyList()
                    Ocr.readCode(bmp, intArrayOf(img[0] - 6, img[1] - 6, img[2] + 6, img[3] + 6)) { guess = it; latch.countDown() }
                    latch.await(10, TimeUnit.SECONDS)
                    code = guess.firstOrNull()
                }
                if (code == null) {                                  // unreadable: ask the site for another one
                    codeFails++
                    val r = L.getJSONArray("refresh")
                    tapAt(svc, r.getInt(0), r.getInt(1)); nap(1_300)
                    continue
                }
            } else {
                code = askForCode(ctx, svc, intArrayOf(L.getJSONArray("speaker").getInt(0), L.getJSONArray("speaker").getInt(1)), my) ?: return false
                if (code.isEmpty()) return true
            }
            // 2) type everything, then press Log In
            note("Thulasi: logging in")
            if (!typeField(ctx, svc, my, "user", cred.first) || !typeField(ctx, svc, my, "pass", cred.second) || !typeField(ctx, svc, my, "code", code)) {
                typeFails++
                note("Thulasi: I couldn't type into the box. " + diag(svc))
                if (typeFails >= 2) { if (ocrLogin(ctx, svc, cred, my)) return true; say(ctx, "I couldn't type into the Thulasi login. " + diag(svc)); return false }
                nap(1_000); continue
            }
            nap(400)
            submits++
            if (!clickLabel(svc, listOf("Log In", "Login"), true, 3_000)) svc.imeEnter()
            nap(3_000)
            val after = waitKind(my, setOf("login", "home", "summary", "list", "result"), 12_000)
            if (after != null && after.optString("kind") != "login") return true
            codeFails++                                              // still on the login page: most likely a misread letter
        }
        if (live(my)) say(ctx, "I couldn't log in to Thulasi. Open it and try once by hand, then say check PSC notifications.")
        return false
    }

    /** OCR failed three times: play the audio code and wait for you to say it. "" = you logged in yourself, null = nothing came. */
    private fun askForCode(ctx: Context, svc: JerryAccessibilityService, sp: IntArray, my: Int): String? {
        pendingCode = null
        tapAt(svc, sp[0], sp[1])
        Brain.pscNeedCode(true)
        say(ctx, "I couldn't read the code. I played it. Say the letters, like capital Y, three, capital M, three, nine, five.")
        val end = System.currentTimeMillis() + 150_000
        while (live(my) && System.currentTimeMillis() < end) {
            pendingCode?.let { pendingCode = null; return it }
            val s = scan()
            if (s != null && s.optString("kind") != "login" && s.optString("kind") != "unknown") return ""     // you logged in yourself
            nap(800)
        }
        say(ctx, "I didn't get the code, so I stopped.")
        return null
    }

    private fun gotoSummary(svc: JerryAccessibilityService, my: Int): Boolean {
        if (scan()?.optString("kind") == "summary") return true
        for (labels in listOf(listOf("Notifications Apply for a Post", "Notifications"), listOf("Notifications"))) {
            clickLabel(svc, labels, false, 6_000)
            if (waitKind(my, setOf("summary"), 12_000) != null) return true
        }
        return false
    }

    private fun openCategory(svc: JerryAccessibilityService, my: Int, label: String): Boolean {
        val s = waitKind(my, setOf("summary"), 8_000) ?: return false
        val cats = s.optJSONArray("cats") ?: return false
        for (i in 0 until cats.length()) {
            val c = cats.getJSONObject(i)
            if (c.getString("label") == label) {
                svc.tapRect(box(c.getJSONArray("b")))
                return waitKind(my, setOf("list", "result"), 12_000) != null
            }
        }
        return false
    }

    private fun returnToSummary(svc: JerryAccessibilityService, my: Int): Boolean {
        if (scan()?.optString("kind") == "summary") return true
        if (!clickLabel(svc, listOf("Back"), true, 3_000)) svc.back()
        if (waitKind(my, setOf("summary"), 8_000) != null) return true
        return gotoSummary(svc, my)
    }

    private fun backFromResult(svc: JerryAccessibilityService, my: Int) {
        if (!clickLabel(svc, listOf("Back"), true, 3_000)) svc.back()
        nap(900)
        waitKind(my, setOf("list", "summary"), 8_000)
    }

    /** Check every post in the open category. Returns true when the job is finished early (apply mode reached its post). */
    private fun processList(ctx: Context, svc: JerryAccessibilityService, my: Int, cat: String, mode: String, arg: String, out: JSONArray): Boolean {
        val done = HashSet<String>()
        var guard = 0
        var lastSeen = ""
        while (live(my) && guard++ < 120) {
            val s = scan() ?: break
            when (s.optString("kind")) {
                "list" -> {
                    val posts = s.optJSONArray("posts") ?: JSONArray()
                    var p: JSONObject? = null
                    val seen = StringBuilder()
                    for (i in 0 until posts.length()) {
                        val q = posts.getJSONObject(i)
                        seen.append(q.getString("no")).append(',')
                        if (p == null && q.getString("no") !in done) p = q
                    }
                    if (p == null) {
                        if (seen.toString() == lastSeen) break            // scrolling changed nothing: this is the bottom
                        lastSeen = seen.toString()
                        svc.swipe("down"); nap(900)
                        continue
                    }
                    lastSeen = ""
                    val no = p.getString("no")
                    done.add(no)
                    svc.tapRect(box(p.getJSONArray("b")))
                    val r = waitKind(my, setOf("result"), 9_000)
                    if (r == null) {
                        out.put(JSONObject().put("no", no).put("title", p.optString("title")).put("dept", p.optString("dept")).put("last", p.optString("last")).put("status", "unknown").put("cat", cat))
                        continue
                    }
                    val res = r.getJSONObject("result")
                    if (res.optString("title").isEmpty()) res.put("title", p.optString("title"))
                    if (res.optString("dept").isEmpty()) res.put("dept", p.optString("dept"))
                    if (res.optString("last").isEmpty()) res.put("last", p.optString("last"))
                    out.put(JSONObject(res.toString()).put("cat", cat).also { it.remove("apply_b"); it.remove("why_b") })
                    note("Thulasi: ${out.length()} checked")
                    if (mode == "apply" && no.substringBefore('/') == arg) {
                        val ab = res.optJSONArray("apply_b")
                        if (res.optString("status") != "eligible" || ab == null) {
                            say(ctx, "You are not eligible for $no, so there is nothing to apply for."); return true
                        }
                        svc.tapRect(box(ab)); nap(2_500)
                        say(ctx, "I opened the application for $no, ${res.optString("title").lowercase()}. Read it and submit it yourself; I won't submit it for you.")
                        return true
                    }
                    backFromResult(svc, my)
                }
                "result" -> backFromResult(svc, my)
                "summary" -> return false
                else -> { nap(800); if (guard > 100) break }
            }
        }
        if (mode == "apply") return false
        return false
    }

    private fun notify(ctx: Context, text: String) {
        try {
            val nm = ctx.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
            if (Build.VERSION.SDK_INT >= 26) nm.createNotificationChannel(NotificationChannel("jerry_psc", "PSC notifications", NotificationManager.IMPORTANCE_DEFAULT))
            nm.notify(6001, NotificationCompat.Builder(ctx, "jerry_psc").setSmallIcon(R.drawable.ic_stat_jerry)
                .setContentTitle("Thulasi: eligibility check").setContentText(text).setStyle(NotificationCompat.BigTextStyle().bigText(text)).setAutoCancel(true).build())
        } catch (_: Throwable) {}
    }
}
