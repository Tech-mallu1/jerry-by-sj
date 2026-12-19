package com.techmallu.jerry

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.graphics.Rect
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.Executors

/**
 * Teach mode. The accessibility service reports your taps and scrolls here while Jerry is learning
 * (or waiting for you to show him a button). The Python side (teach.py) keeps the steps, names and matching.
 * Typed text, passwords and keyboard taps are never sent.
 */
object Teach {
    /** Letters read off a captcha by Google Lens; kept between runs so a later Type block holding {captcha} can type them. */
    @Volatile var captcha = ""
    @Volatile var wants = false
    @Volatile var selfUntil = 0L                      // Jerry's own taps must not be recorded
    @Volatile var running = false
    private val worker = Executors.newSingleThreadExecutor()
    private val main = Handler(Looper.getMainLooper())

    fun selfUntilClear() { selfUntil = 0L }
    fun markSelf(ms: Long = 1300L) { selfUntil = maxOf(selfUntil, SystemClock.uptimeMillis() + ms) }

    @Suppress("DEPRECATION")
    fun onClick(svc: JerryAccessibilityService, e: AccessibilityEvent) {
        if (!wants || running || TouchWatch.active || SystemClock.uptimeMillis() < selfUntil) return
        val pkg = e.packageName?.toString() ?: return
        if (pkg == svc.packageName) return
        val n = e.source ?: return
        try {
            if (n.isPassword || n.isEditable) return
            val r = Rect(); n.getBoundsInScreen(r)
            if (r.width() <= 0 || r.height() <= 0) return
            var t = n.text?.toString()?.trim().orEmpty()
            var d = n.contentDescription?.toString()?.trim().orEmpty()
            if (t.isEmpty() && d.isEmpty()) {              // the words are often on a child of the tapped box
                for (i in 0 until minOf(n.childCount, 4)) {
                    val c = n.getChild(i) ?: continue
                    try {
                        if (t.isEmpty()) t = c.text?.toString()?.trim().orEmpty()
                        if (d.isEmpty()) d = c.contentDescription?.toString()?.trim().orEmpty()
                    } finally { c.recycle() }
                }
            }
            val dm = svc.resources.displayMetrics
            val ev = JSONObject().put("pkg", pkg)
                .put("r", (n.viewIdResourceName ?: "").substringAfterLast('/'))
                .put("t", t.take(60)).put("d", d.take(100))
                .put("cl", (n.className?.toString() ?: "").substringAfterLast('.'))
                .put("b", JSONArray().put(r.left).put(r.top).put(r.right).put(r.bottom))
                .put("sw", dm.widthPixels).put("sh", dm.heightPixels)
            val ctx = svc.applicationContext
            worker.execute {
                val out = try { JSONObject(Brain.teachEvent(ev.toString())) } catch (_: Throwable) { JSONObject() }
                val say = out.optString("say")
                if (say.isNotBlank()) main.post { Speaker.speak(ctx, say, "en") }
            }
        } finally { n.recycle() }
    }

    fun onScroll(svc: JerryAccessibilityService, e: AccessibilityEvent) {
        if (!wants || running || TouchWatch.active || SystemClock.uptimeMillis() < selfUntil) return
        if (Build.VERSION.SDK_INT < 28) return
        val pkg = e.packageName?.toString() ?: return
        if (pkg == svc.packageName) return
        val dy = e.scrollDeltaY; val dx = e.scrollDeltaX
        val dir = when {
            Math.abs(dy) >= Math.abs(dx) && dy > 0 -> "down"
            Math.abs(dy) >= Math.abs(dx) && dy < 0 -> "up"
            dx > 0 -> "right"
            dx < 0 -> "left"
            else -> return
        }
        worker.execute { try { Brain.teachScroll(pkg, dir) } catch (_: Throwable) {} }
    }

    /** Replay a saved workflow: open its app, then tap/scroll each step, waiting for each button to show up. */
    fun run(ctx: Context, flow: JSONObject, finished: (Boolean, String) -> Unit) {
        val svc = JerryAccessibilityService.instance
        if (svc == null) { finished(false, "Turn on Jerry's screen access first."); return }
        val steps = flow.optJSONArray("steps") ?: JSONArray()
        val pkg = flow.optString("pkg")
        running = true
        markSelf(120_000L)
        if (pkg.isNotBlank()) {
            ctx.packageManager.getLaunchIntentForPackage(pkg)?.let {
                it.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP)
                try { ctx.startActivity(it) } catch (_: Throwable) {}
            }
        }
        var i = 0
        var tries = 0
        // analyze charts: {keyword} is filled in, and the lines read off the screen are collected for the spoken summary
        val vars = flow.optJSONObject("vars")
        val keyword = vars?.optString("keyword") ?: ""
        fun sub(s: String, enc: Boolean = false): String = s.replace("{captcha}", captcha).replace("{keyword}", if (enc) Uri.encode(keyword) else keyword)
        val collected = ArrayList<String>()
        var counter = 0
        var loopAt = -1; var loopN = 0; var skipped = 0; var loopSummary = ""
        fun endOfLoop(from: Int): Int { for (k in from until steps.length()) if (steps.getJSONObject(k).optString("k") == "endloop") return k; return -1 }
        fun words(s: String): List<String> = Regex("[a-z0-9]+").findAll(s.lowercase()).map { it.value }.toList()
        fun readLines() {
            val sn = try { svc.snapshot() } catch (_: Throwable) { null } ?: return
            try {
                val arr = JSONArray(sn.json)
                for (k in 0 until arr.length()) {
                    val o = arr.getJSONObject(k)
                    for (t in listOf(o.optString("t"), o.optString("d"))) {
                        val x = t.trim()
                        if (x.length in 1..300 && x !in collected) collected.add(x)
                    }
                }
            } catch (_: Throwable) {}
        }
        fun end(ok: Boolean, msg: String) {
            running = false; selfUntil = 0L
            val m = if (ok && collected.isNotEmpty()) Brain.analyzeReport(JSONArray(collected).toString(), keyword) else msg
            finished(ok, m)
        }
        lateinit var step: Runnable
        step = Runnable {
            if (i >= steps.length()) { end(true, if (loopSummary.isNotEmpty()) loopSummary else "Done."); return@Runnable }
            val st = steps.getJSONObject(i)
            when (st.optString("k")) {
                "scroll" -> { svc.swipe(st.optString("dir", "down")); i++; tries = 0; main.postDelayed(step, 1000); return@Runnable }
                // flowchart blocks
                "open" -> { Actions.openApp(ctx, st.optString("pkg")); i++; tries = 0; main.postDelayed(step, 2200); return@Runnable }
                "close" -> { Actions.closeApp(ctx, st.optString("pkg")); i++; tries = 0; main.postDelayed(step, 900); return@Runnable }
                "wait" -> { i++; tries = 0; main.postDelayed(step, st.optLong("ms", 1000)); return@Runnable }
                "report" -> { i++; tries = 0; main.postDelayed(step, 100); return@Runnable }
                "read" -> {
                    readLines()
                    if (counter < st.optInt("scrolls", 0)) { counter++; svc.swipe("down"); main.postDelayed(step, 1100) }
                    else { counter = 0; i++; tries = 0; main.postDelayed(step, 300) }
                    return@Runnable
                }
                "gallery" -> {
                    if (counter < st.optInt("n", 3)) { counter++; svc.swipeRow(0.30f, true); main.postDelayed({ readLines() }, 700); main.postDelayed(step, 1000) }
                    else { counter = 0; i++; tries = 0; main.postDelayed(step, 300) }
                    return@Runnable
                }
                "pick" -> {
                    val kt = words(sub(st.optString("text", "{keyword}")))
                    Thread {
                        var best: IntArray? = null; var bestScore = 0.0
                        val matches = ArrayList<String>()
                        val sn = try { svc.snapshot() } catch (_: Throwable) { null }
                        if (sn != null && kt.isNotEmpty()) try {
                            val arr = JSONArray(sn.json)
                            for (k in 0 until arr.length()) {
                                val o = arr.getJSONObject(k); val b = o.optJSONArray("b") ?: continue
                                val txt = o.optString("t").ifBlank { o.optString("d") }
                                if (txt.length < 8 || txt.length > 200 || b.getInt(1) < 250) continue      // too short, too long, or the search bar
                                val tw = words(txt)
                                val sc = kt.count { it in tw }.toDouble() / kt.size
                                if (sc >= 0.6) {
                                    matches.add(txt)
                                    if (sc > bestScore + 1e-9) { bestScore = sc; best = intArrayOf(b.getInt(0), b.getInt(1), b.getInt(2), b.getInt(3)) }
                                }
                            }
                        } catch (_: Throwable) {}
                        main.post {
                            val hit = best
                            if (hit != null) {
                                for (m in matches.take(6)) collected.add("RESULT:$m")
                                svc.tapRect(hit); i++; tries = 0; main.postDelayed(step, 3500)
                            } else if (++tries > 6) end(false, "I couldn't find a result matching ${kt.joinToString(" ")}.")
                            else { svc.swipe("down"); main.postDelayed(step, 1200) }
                        }
                    }.start()
                    return@Runnable
                }
                "loop" -> {
                    // For each match of a button/text on screen (top to bottom): tap the n-th one, then run the steps up to "endloop"
                    val want = sub(st.optString("text")).lowercase().trim()
                    val maxN = st.optInt("max", 40)
                    val endAt = endOfLoop(i + 1)
                    loopAt = i
                    Thread {
                        var hit: IntArray? = null
                        for (attempt in 0..2) {
                            val kept = ArrayList<IntArray>()
                            val sn = try { svc.snapshot() } catch (_: Throwable) { null }
                            if (sn != null && want.isNotEmpty()) try {
                                val arr = JSONArray(sn.json)
                                for (k in 0 until arr.length()) {
                                    val o = arr.getJSONObject(k); val b = o.optJSONArray("b") ?: continue
                                    if (b.length() != 4) continue
                                    val txt = (o.optString("t") + " " + o.optString("d")).lowercase()
                                    if (!txt.contains(want)) continue
                                    val box = intArrayOf(b.getInt(0), b.getInt(1), b.getInt(2), b.getInt(3))
                                    val cx = (box[0] + box[2]) / 2; val cy = (box[1] + box[3]) / 2
                                    if (kept.none { Math.abs((it[0] + it[2]) / 2 - cx) < 24 && Math.abs((it[1] + it[3]) / 2 - cy) < 24 }) kept.add(box)
                                }
                            } catch (_: Throwable) {}
                            kept.sortWith(compareBy({ it[1] / 12 }, { it[0] }))
                            if (loopN < kept.size) { hit = kept[loopN]; break }
                            svc.swipe("down"); try { Thread.sleep(900) } catch (_: Throwable) {}
                        }
                        main.post {
                            val h = hit
                            if (h == null || loopN >= maxN) {
                                loopSummary = "Went through $loopN. $skipped skipped, ${loopN - skipped} carried on."
                                loopAt = -1; i = if (endAt >= 0) endAt + 1 else steps.length(); tries = 0; main.postDelayed(step, 300)
                            } else { svc.tapRect(h); i++; tries = 0; main.postDelayed(step, 1500) }
                        }
                    }.start()
                    return@Runnable
                }
                "endloop" -> { loopN++; if (loopAt >= 0) i = loopAt else i++; tries = 0; main.postDelayed(step, 900); return@Runnable }
                "if_text" -> {
                    // If the screen shows the text: tap Back and go to the next item / go to the next item / stop. Otherwise carry on.
                    val want = sub(st.optString("text")).lowercase().trim()
                    val act = st.optString("do", "back_next")
                    val rx = Regex("(^|[^a-z0-9])" + Regex.escape(want) + "($|[^a-z0-9])")
                    val waitMs = st.optLong("wait", 6) * 1000
                    Thread {
                        val until = SystemClock.uptimeMillis() + waitMs
                        var found = false
                        do {
                            val sn = try { svc.snapshot() } catch (_: Throwable) { null }
                            if (sn != null && want.isNotEmpty()) try {
                                val arr = JSONArray(sn.json)
                                for (k in 0 until arr.length()) {
                                    val o = arr.getJSONObject(k)
                                    if (rx.containsMatchIn(o.optString("t").lowercase()) || rx.containsMatchIn(o.optString("d").lowercase())) { found = true; break }
                                }
                            } catch (_: Throwable) {}
                            if (found) break
                            try { Thread.sleep(800) } catch (_: Throwable) {}
                        } while (SystemClock.uptimeMillis() < until)
                        if (found && act == "back_next") { try { if (!svc.clickByLabel("back")) svc.back() } catch (_: Throwable) {} }
                        main.post {
                            if (!found) { i++; tries = 0; main.postDelayed(step, 300) }
                            else if (act == "stop") end(true, "Stopped. The screen shows ${st.optString("text")}.")
                            else {
                                skipped++
                                val e = endOfLoop(i + 1)
                                if (e < 0) end(true, "That one is ${st.optString("text")}.") else { i = e; tries = 0; main.postDelayed(step, 1500) }
                            }
                        }
                    }.start()
                    return@Runnable
                }
                "otp_screen" -> {
                    // the newest one-time-password message is the lowest one on screen: scroll to the bottom, read the screen, pick the lowest
                    Thread {
                        fun sleep(ms: Long) { try { Thread.sleep(ms) } catch (_: Throwable) {} }
                        for (k in 0 until 3) { svc.swipe("down"); sleep(800) }
                        var code = ""
                        for (n in 0 until 20) {
                            val sn = try { svc.snapshot() } catch (_: Throwable) { null }
                            if (sn != null) code = Brain.otpFrom(sn.json)
                            if (code.isNotEmpty()) break
                            sleep(1000)
                        }
                        if (code.isNotEmpty()) try {
                            val cm = ctx.getSystemService(Context.CLIPBOARD_SERVICE) as android.content.ClipboardManager
                            cm.setPrimaryClip(android.content.ClipData.newPlainText("otp", code))
                        } catch (_: Throwable) {}
                        main.post {
                            if (code.isEmpty()) end(false, "I couldn't find a one time password on the screen.")
                            else { captcha = code; i++; tries = 0; main.postDelayed(step, 500) }
                        }
                    }.start()
                    return@Runnable
                }
                "paste_captcha" -> {
                    // put the captcha letters into the focused box: tap the clipboard suggestion on the keyboard (it shows the copied
                    // letters), otherwise type them straight in
                    val code = captcha
                    if (code.isEmpty()) { end(false, "There is no captcha to put in yet."); return@Runnable }
                    Thread {
                        var ok = try { svc.clickIme(listOf(code)) } catch (_: Throwable) { false }
                        if (!ok) ok = try { svc.typeText(code, true) } catch (_: Throwable) { false }
                        main.post {
                            if (ok) { i++; tries = 0; main.postDelayed(step, 700) }
                            else if (++tries > 4) end(false, "I couldn't put the captcha in the box.")
                            else main.postDelayed(step, 800)
                        }
                    }.start()
                    return@Runnable
                }
                "type" -> {
                    if (sub(st.optString("text")).isBlank() && captcha.isNotEmpty()) { svc.typeText(captcha, true); i++; tries = 0; main.postDelayed(step, 600); return@Runnable }
                    if (!svc.typeText(sub(st.optString("text")), true) && ++tries <= 6) { main.postDelayed(step, 600); return@Runnable }
                    i++; tries = 0; main.postDelayed(step, 600); return@Runnable
                }
                "url" -> {
                    val u = Uri.parse(sub(st.optString("url").replace("{keyword}", "%7Bkeyword%7D"), false).replace("%7Bkeyword%7D", Uri.encode(keyword)))
                    val it = Intent(Intent.ACTION_VIEW, u).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                    try { ctx.startActivity(Intent(it).setPackage("com.android.chrome")) } catch (_: Throwable) { try { ctx.startActivity(it) } catch (_: Throwable) {} }
                    i++; tries = 0; main.postDelayed(step, 3800); return@Runnable
                }
                "click_text" -> {
                    val want = sub(st.optString("text"))
                    Thread {
                        val ok = try { svc.clickByLabel(want) || svc.clickIme(listOf(want)) || ClickText.run(ctx, want) } catch (_: Throwable) { false }
                        main.post {
                            if (ok) { i++; tries = 0; main.postDelayed(step, 3000) }
                            else if (++tries > st.optInt("max", 8)) end(false, "I couldn't find $want on the screen.")
                            else { svc.swipe(st.optString("dir", "down")); main.postDelayed(step, 1200) }
                        }
                    }.start()
                    return@Runnable
                }
                "zoom" -> {
                    // find the text on screen and double-tap it: Chrome zooms into that part of the page
                    val want = sub(st.optString("text")).lowercase().trim()
                    Thread {
                        var best: IntArray? = null; var bestLen = Int.MAX_VALUE
                        val sn = try { svc.snapshot() } catch (_: Throwable) { null }
                        if (sn != null && want.isNotEmpty()) try {
                            val arr = JSONArray(sn.json)
                            for (k in 0 until arr.length()) {
                                val o = arr.getJSONObject(k); val b = o.optJSONArray("b") ?: continue
                                for (t in listOf(o.optString("t"), o.optString("d"))) {
                                    val x = t.lowercase().trim()
                                    if (x.isNotEmpty() && x.contains(want) && x.length < bestLen) { bestLen = x.length; best = intArrayOf(b.getInt(0), b.getInt(1), b.getInt(2), b.getInt(3)) }
                                }
                            }
                        } catch (_: Throwable) {}
                        main.post {
                            val hit = best
                            if (hit != null) { svc.doubleTapAt((hit[0] + hit[2]) / 2, (hit[1] + hit[3]) / 2); i++; tries = 0; main.postDelayed(step, 1500) }
                            else if (++tries > 4) end(false, "I couldn't find ${st.optString("text")} on the screen.")
                            else main.postDelayed(step, 900)
                        }
                    }.start()
                    return@Runnable
                }
                "captcha_photo" -> {
                    // What you did by hand: screenshot -> Google Photos -> newest photo -> 3 dots -> Google Lens -> read the letters -> back to the app
                    val origPkg = try { svc.foregroundPkg() } catch (_: Throwable) { "" }
                    val dm = ctx.resources.displayMetrics
                    Thread {
                        fun sleep(ms: Long) { try { Thread.sleep(ms) } catch (_: Throwable) {} }
                        fun fail(msg: String) { main.post { end(false, msg) } }
                        fun nodes(): Pair<String, List<JSONObject>> {
                            val sn = try { svc.snapshot() } catch (_: Throwable) { null } ?: return Pair("", emptyList())
                            val out = ArrayList<JSONObject>()
                            try { val a = JSONArray(sn.json); for (k in 0 until a.length()) out.add(a.getJSONObject(k)) } catch (_: Throwable) {}
                            return Pair(sn.pkg ?: "", out)
                        }
                        fun box(o: JSONObject): IntArray? { val b = o.optJSONArray("b") ?: return null; return if (b.length() == 4) intArrayOf(b.getInt(0), b.getInt(1), b.getInt(2), b.getInt(3)) else null }
                        fun clickAny(labels: List<String>, ms: Long): Boolean {
                            val until = SystemClock.uptimeMillis() + ms
                            while (SystemClock.uptimeMillis() < until) {
                                for (o in nodes().second) {
                                    val txt = (o.optString("t") + "|" + o.optString("d")).lowercase()
                                    val b = box(o) ?: continue
                                    if (labels.any { l -> txt.split("|").any { it.trim() == l } }) { svc.tapRect(b); return true }
                                }
                                sleep(700)
                            }
                            return false
                        }
                        val api = android.os.Build.VERSION.SDK_INT
                        if (api < 28 || !svc.performGlobalAction(android.accessibilityservice.AccessibilityService.GLOBAL_ACTION_TAKE_SCREENSHOT)) { fail("I couldn't take the screenshot."); return@Thread }
                        sleep(3000)
                        if (!Actions.openApp(ctx, "com.google.android.apps.photos")) { fail("Google Photos isn't installed."); return@Thread }
                        sleep(6500)       // Photos needs time to load (3 s more than before)
                        // the newest picture: the first square thumbnail at the top of the grid (not a video)
                        var thumb: IntArray? = null
                        for (attempt in 0 until 6) {
                            val cands = nodes().second.mapNotNull { o ->
                                val b = box(o) ?: return@mapNotNull null
                                val w = b[2] - b[0]; val h = b[3] - b[1]
                                val d = o.optString("d").lowercase()
                                if (w > dm.widthPixels * 0.15 && w < dm.widthPixels * 0.5 && Math.abs(w - h) <= w * 0.12 && b[1] > dm.heightPixels * 0.12 && !d.contains("video")) b else null
                            }.sortedWith(compareBy({ it[1] / 40 }, { it[0] }))
                            if (cands.isNotEmpty()) { thumb = cands[0]; break }
                            sleep(900)
                        }
                        if (thumb == null) { fail("I couldn't find the newest photo in Google Photos."); return@Thread }
                        svc.tapRect(thumb)
                        sleep(2500)
                        // the 3 dots, top right
                        val dots = nodes().second.firstOrNull { o -> val d = o.optString("d").lowercase(); (d == "more options" || d == "more") && (box(o)?.get(1) ?: 9999) < dm.heightPixels * 0.2 }
                        if (dots != null) svc.tapRect(box(dots)!!) else svc.tapAt(dm.widthPixels * 0.95f, dm.heightPixels * 0.065f)
                        sleep(1200)
                        if (!clickAny(listOf("google lens", "lens"), 6000)) { fail("I couldn't find Google Lens in the photo menu."); return@Thread }
                        // read the answer
                        var code = ""
                        var found: List<JSONObject> = emptyList()
                        for (n in 0 until 40) {
                            sleep(1000)
                            val (pkg, list) = nodes()
                            if (pkg == origPkg) continue
                            val lines = JSONArray()
                            for (o in list) { lines.put(o.optString("t")); lines.put(o.optString("d")) }
                            code = Brain.captchaFrom(lines.toString())
                            if (code.isNotEmpty()) { found = list; break }
                        }
                        if (code.isNotEmpty()) {
                            // select the letters (long press) and press Copy, like by hand; if that fails put them on the clipboard directly
                            var copied = false
                            val letters = found.firstOrNull { o -> o.optString("t").trim() == code || o.optString("d").trim() == code }
                            val lb = letters?.let { box(it) }
                            if (lb != null) {
                                svc.holdAt((lb[0] + lb[2]) / 2f, (lb[1] + lb[3]) / 2f, 800)
                                sleep(1100)
                                copied = clickAny(listOf("copy"), 2500)
                            }
                            if (!copied) try {
                                val cm = ctx.getSystemService(Context.CLIPBOARD_SERVICE) as android.content.ClipboardManager
                                cm.setPrimaryClip(android.content.ClipData.newPlainText("captcha", code))
                            } catch (_: Throwable) {}
                        }
                        // back to the page
                        if (origPkg.isNotEmpty()) Actions.openApp(ctx, origPkg) else svc.home()
                        sleep(1800)
                        main.post {
                            if (code.isEmpty()) end(false, "I couldn't read the captcha.")
                            else { captcha = code; i++; tries = 0; main.postDelayed(step, 500) }
                        }
                    }.start()
                    return@Runnable
                }
                "captcha" -> {
                    // Circle to Search on the captcha picture (long-press the bottom bar, circle it), read the letters off
                    // the answer, then press back until the original app is in front again.
                    val sample = st.optJSONObject("s")
                    val dm = ctx.resources.displayMetrics
                    if (sample == null || !sample.has("x")) { end(false, "Mark the captcha picture first."); return@Runnable }
                    val origPkg = try { svc.foregroundPkg() } catch (_: Throwable) { "" }
                    val sw = sample.optInt("sw", dm.widthPixels).coerceAtLeast(1); val sh = sample.optInt("sh", dm.heightPixels).coerceAtLeast(1)
                    val cx = sample.optInt("x") * dm.widthPixels.toFloat() / sw
                    val cy = sample.optInt("y") * dm.heightPixels.toFloat() / sh
                    svc.holdAt(dm.widthPixels / 2f, dm.heightPixels - 24f, 900)
                    main.postDelayed({ svc.circleAround(cx, cy, dm.widthPixels * 0.19f, dm.heightPixels * 0.024f) }, 2600)
                    var polls = 0
                    fun goBack(n: Int) {
                        val now = try { svc.foregroundPkg() } catch (_: Throwable) { "" }
                        if (now == origPkg || n >= 5) {
                            if (captcha.isNotEmpty()) { i++; tries = 0; main.postDelayed(step, 800) }
                            else end(false, "I couldn't read the captcha.")
                        } else { svc.back(); main.postDelayed({ goBack(n + 1) }, 1000) }
                    }
                    lateinit var poll: Runnable
                    poll = Runnable {
                        Thread {
                            val sn = try { svc.snapshot() } catch (_: Throwable) { null }
                            var code = ""
                            if (sn != null && sn.pkg != origPkg) try {
                                val arr = JSONArray(sn.json); val lines = JSONArray()
                                for (k in 0 until arr.length()) { val o = arr.getJSONObject(k); lines.put(o.optString("t")); lines.put(o.optString("d")) }
                                code = Brain.captchaFrom(lines.toString())
                            } catch (_: Throwable) {}
                            main.post {
                                if (code.isNotEmpty()) { captcha = code; goBack(0) }
                                else if (++polls > 26) goBack(0)
                                else main.postDelayed(poll, 1000)
                            }
                        }.start()
                    }
                    main.postDelayed(poll, 4500)
                    return@Runnable
                }
                "click_any", "dtap", "hold", "tap_at", "swipe_h", "enter", "screen_text", "save_clip", "ig_bulk", "ig_followcheck", "pace" -> {
                    // Instagram steps (IgSteps.kt): they run off the main thread and report back here
                    Thread {
                        val r = try { IgSteps.exec(ctx, svc, st) } catch (e: Throwable) { IgSteps.Res(false, "I couldn't do that in Instagram.") }
                        main.post {
                            if (r.ok) { if (r.msg.isNotEmpty()) loopSummary = r.msg; i++; tries = 0; main.postDelayed(step, r.waitMs) }
                            else if (r.retry && ++tries <= st.optInt("max", 6)) main.postDelayed(step, 900)
                            else if (st.optBoolean("optional")) { i++; tries = 0; main.postDelayed(step, 400) }
                            else end(false, r.msg.ifBlank { "I couldn't find that in Instagram." })
                        }
                    }.start()
                    return@Runnable
                }
                "search" -> { Actions.pressSearch(); i++; tries = 0; main.postDelayed(step, 1200); return@Runnable }
                "back" -> { svc.back(); i++; tries = 0; main.postDelayed(step, 800); return@Runnable }
                "home" -> { svc.home(); i++; tries = 0; main.postDelayed(step, 800); return@Runnable }
            }
            val sample = st.optJSONObject("s")
            val snap = try { svc.snapshot() } catch (_: Throwable) { null }
            val b = if (sample != null && snap != null) Brain.teachMatch(sample.toString(), snap.json, snap.pkg, tries > 8) else ""
            if (b.isNotBlank()) {
                val a = JSONArray(b)
                svc.tapRect(intArrayOf(a.getInt(0), a.getInt(1), a.getInt(2), a.getInt(3)))
                i++; tries = 0
                main.postDelayed(step, 1400)
            } else if (++tries > 14) {
                val name = st.optString("l").ifBlank { "step ${i + 1}" }
                end(false, "I got stuck at $name. I couldn't find it on the screen.")
            } else main.postDelayed(step, 600)
        }
        main.postDelayed(step, if (pkg.isBlank()) 200 else 2000)
    }
}
