package com.techmallu.jerry

import android.app.NotificationChannel
import android.app.NotificationManager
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

    /** Put [text] in one of the login boxes. The page moves when the keyboard opens, so the box is looked up again every time. */
    private fun typeField(svc: JerryAccessibilityService, my: Int, which: String, text: String): Boolean {
        val s = waitKind(my, setOf("login"), 6_000) ?: return false
        val L = s.optJSONObject("login") ?: return false
        if (!L.optBoolean("ok")) return false
        svc.tapRect(box(L.getJSONArray(which)))
        nap(450)
        return svc.typeText(text, true)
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
        if (!gotoSummary(svc, my)) { say(ctx, "I logged in, but I couldn't open the notifications page."); return }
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
        while (live(my) && submits < 5) {
            val s = waitKind(my, setOf("login", "home", "summary", "list", "result"), 25_000)
                ?: run { say(ctx, "The Thulasi page didn't load."); return false }
            if (s.optString("kind") != "login") return true
            var Lx = s.optJSONObject("login")
            if (Lx == null || !Lx.optBoolean("ok")) {               // boxes are above the visible part: scroll up and look again
                svc.swipe("up"); nap(900)
                Lx = scan()?.optJSONObject("login")
                if (Lx == null || !Lx.optBoolean("ok")) { nap(1_200); submits++; continue }
            }
            val L: JSONObject = Lx!!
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
                code = askForCode(ctx, svc, L, my) ?: return false
                if (code.isEmpty()) return true
            }
            // 2) type everything, then press Log In
            note("Thulasi: logging in")
            if (!typeField(svc, my, "user", cred.first) || !typeField(svc, my, "pass", cred.second) || !typeField(svc, my, "code", code)) {
                nap(1_000); submits++; continue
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
    private fun askForCode(ctx: Context, svc: JerryAccessibilityService, L: JSONObject, my: Int): String? {
        pendingCode = null
        val sp = L.getJSONArray("speaker")
        tapAt(svc, sp.getInt(0), sp.getInt(1))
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
