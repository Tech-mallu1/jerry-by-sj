package com.techmallu.jerry

import android.content.Context
import android.provider.CallLog
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/**
 * Two jobs done through the Telegram app (Telegram X first, then the official one):
 *  - lookup: paste a number into the Truecaller chat, read the bot's reply, save the name, say it.
 *  - movie: open the movie chat (പെരുച്ചാഴി), send the movie name, read the quality options, ask you for the size
 *    (1080p if you don't answer within a minute), tap that option and start the download.
 */
object TgBot {
    private val PKGS = listOf("org.thunderdog.challegram", "org.telegram.messenger", "org.telegram.messenger.web")
    private val TRUECALLER = listOf("Truecaller", "TrueCaller", "True Caller")
    private val MOVIE_CHAT = listOf("പെരുച്ചാഴി", "Perucchazhi", "Peruchazhi")

    @Volatile private var gen = 0
    @Volatile private var running = false
    @Volatile private var pendingChoice = -1          // -1 nothing yet, -2 cancelled, >=0 the option you picked

    fun choose(idx: Int) { pendingChoice = idx }
    fun cancel() { gen++; running = false }

    private fun say(ctx: Context, msg: String) { JerryBus.heard(msg); Speaker.speak(ctx, msg, "en") }
    private fun note(msg: String) { JerryBus.heard(msg) }
    private fun nap(ms: Long) { try { Thread.sleep(ms) } catch (_: InterruptedException) {} }
    private fun live(my: Int) = gen == my

    private fun launch(ctx: Context, body: (Int) -> Unit) {
        if (running) { say(ctx, "I'm already doing something in Telegram."); return }
        val my = ++gen
        running = true
        Thread {
            try { body(my) } catch (e: Throwable) { say(ctx, "The Telegram job stopped: ${e.message ?: "something went wrong"}.") }
            finally { Brain.tgClearChoice(); if (gen == my) running = false }
        }.also { it.isDaemon = true; it.start() }
    }

    // ------------------------------------------------------------ blocking helpers
    private fun svc() = JerryAccessibilityService.instance

    private fun nodesJson(): String? = try { svc()?.snapshot()?.json } catch (_: Exception) { null }

    private fun click(labels: List<String>, exact: Boolean, timeout: Long = 4_000): Boolean {
        val s = svc() ?: return false
        val latch = CountDownLatch(1)
        var ok = false
        s.waitAndClick(labels, PKGS.toSet(), exact, timeout, 0) { ok = it; latch.countDown() }
        latch.await(timeout + 3_000, TimeUnit.MILLISECONDS)
        return ok
    }

    private fun hasEditable(json: String?): Boolean {
        val a = try { JSONArray(json ?: "[]") } catch (_: Exception) { return false }
        for (i in 0 until a.length()) { val o = a.getJSONObject(i); if (o.optBoolean("e") || o.optString("cl").contains("EditText", true)) return true }
        return false
    }

    private fun mentions(json: String?, names: List<String>): Boolean = names.any { json?.contains(it, true) == true }

    /** Screenshot -> OCR lines -> node-like JSON (Telegram X draws its own rows, so the accessibility tree has no text). */
    private fun ocrNodes(): String? {
        val s = svc() ?: return null
        val shot = CountDownLatch(1); var bmp: android.graphics.Bitmap? = null
        s.screenshot { bmp = it; shot.countDown() }
        shot.await(5, TimeUnit.SECONDS)
        val b = bmp ?: return null
        val done = CountDownLatch(1); var out = JSONArray()
        Ocr.lines(b) { ls -> ls.forEach { l -> out.put(JSONObject().put("t", l.text).put("b", JSONArray(l.b.toList())).put("c", false).put("e", false)) }; done.countDown() }
        done.await(6, TimeUnit.SECONDS)
        return out.toString()
    }

    /** One step of "join the updates channel": tap the banner, or the JOIN / REQUEST TO JOIN button on the channel page. True if it tapped something. */
    private fun joinStep(): Boolean {
        val lines = ocrList(); val h = screenH()
        val inChat = lines.any { it.first.contains("Message", true) } || lines.any { it.first.trim() == "START" }
        val page = lines.lastOrNull { it.second[1] >= (h * 0.80f).toInt() && Regex("^(request to join|join)( channel| group)?$", RegexOption.IGNORE_CASE).containsMatchIn(it.first.trim()) }
        if (!inChat && page != null) { svc()?.tapRect(page.second); nap(2_500); svc()?.back(); nap(1_500); return true }
        val banner = lines.lastOrNull { it.second[1] >= (h * 0.45f).toInt() && Regex("updates?\\s*channel", RegexOption.IGNORE_CASE).containsMatchIn(it.first) }
        if (banner != null && lines.any { it.first.contains("please join", true) }) { svc()?.tapRect(banner.second); nap(2_500); return true }
        return false
    }

    private fun ocrList(): List<Pair<String, IntArray>> {
        val a = try { JSONArray(ocrNodes() ?: "[]") } catch (_: Exception) { return emptyList() }
        return (0 until a.length()).map { val o = a.getJSONObject(it); val b = o.getJSONArray("b"); o.optString("t") to intArrayOf(b.getInt(0), b.getInt(1), b.getInt(2), b.getInt(3)) }
    }

    /** Accessibility nodes, topped up with OCR lines when the screen has little readable text. */
    private fun readScreen(): String {
        val a = nodesJson() ?: "[]"
        if ((try { svc()?.snapshot()?.pkg } catch (_: Exception) { null }) == "org.thunderdog.challegram") return ocrNodes() ?: a   // Telegram X: only OCR sees the text
        val n = try { JSONArray(a) } catch (_: Exception) { JSONArray() }
        var texts = 0
        for (i in 0 until n.length()) if (n.getJSONObject(i).optString("t").isNotBlank()) texts++
        if (texts >= 6) return a
        val o = ocrNodes() ?: return a
        val m = try { JSONArray(a) } catch (_: Exception) { JSONArray() }
        val oc = JSONArray(o)
        for (i in 0 until oc.length()) m.put(oc.getJSONObject(i))
        return m.toString()
    }

    private fun screenW() = svc()?.resources?.displayMetrics?.widthPixels ?: 1080
    private fun screenH() = svc()?.resources?.displayMetrics?.heightPixels ?: 2400

    /** Tap the first line of text on screen that matches [re] (OCR). Returns the line's box or null. */
    private fun tapOcr(re: Regex, below: Int = 0): IntArray? {
        val a = try { JSONArray(ocrNodes() ?: "[]") } catch (_: Exception) { return null }
        for (i in 0 until a.length()) {
            val o = a.getJSONObject(i); val b = o.getJSONArray("b")
            if (b.getInt(1) >= below && re.containsMatchIn(o.optString("t"))) {
                val r = intArrayOf(b.getInt(0), b.getInt(1), b.getInt(2), b.getInt(3)); svc()?.tapRect(r); return r
            }
        }
        return null
    }

    /** Telegram X: search icon (top right) -> type [query] -> tap the first result under "Chats and Contacts". */
    private fun searchOpen(query: String): Boolean {
        val s = svc() ?: return false
        s.tapRect(intArrayOf((screenW() * 0.91f).toInt(), (screenH() * 0.05f).toInt(), (screenW() * 0.99f).toInt(), (screenH() * 0.09f).toInt()))
        nap(900)
        if (!s.typeText(query, true)) return false
        nap(1_800)
        val r = tapOcr(Regex("monthly users|subscribers|members", RegexOption.IGNORE_CASE))      // the bot row: tap its title above
        if (r != null) { svc()?.tapRect(intArrayOf(r[0], r[1] - 90, r[2], r[3] - 20)) }
        else s.tapRect(intArrayOf(screenW() / 4, (screenH() * 0.15f).toInt(), screenW() * 3 / 4, (screenH() * 0.20f).toInt()))
        nap(2_000)
        return hasEditable(nodesJson()) || ocrNodes()?.contains("Message", true) == true
    }

    /** Open the bot's chat straight from its @username (tg://resolve), Telegram X first. */
    private fun openByUser(ctx: Context, userIn: String): Boolean {
        val user = userIn.trim().removePrefix("@").removePrefix("https://t.me/").removePrefix("t.me/")
        if (user.isEmpty()) return false
        for (pkg in PKGS.filter { Apps.installed(ctx, it) }) {
            try {
                val i = android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse("tg://resolve?domain=$user"))
                    .setPackage(pkg).addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK)
                ctx.startActivity(i)
                nap(3_000)
                repeat(2) {
                    if (hasEditable(nodesJson())) return true
                    val ocr = ocrNodes() ?: ""
                    if (ocr.contains("Message", true) && !ocr.contains("MEDIA")) return true
                    // Telegram X opens the bot's profile first: tap the round blue message button (right edge of the cover photo)
                    if (ocr.contains("Notifications", true) || ocr.contains("MEDIA")) {
                        val w = screenW(); val h = screenH()
                        svc()?.tapRect(intArrayOf((w * 0.84f).toInt(), (h * 0.27f).toInt(), (w * 0.95f).toInt(), (h * 0.35f).toInt()))
                        nap(2_000)
                    }
                }
                if (hasEditable(nodesJson()) || (ocrNodes() ?: "").contains("Message", true)) return true
            } catch (_: Throwable) {}
        }
        return false
    }

    /** Get Telegram on screen inside the chat [names]. */
    private fun openChat(ctx: Context, names: List<String>, user: String = "", query: String = ""): Boolean {
        val pkg = PKGS.firstOrNull { Apps.installed(ctx, it) } ?: run { say(ctx, "Telegram is not installed."); return false }
        if (openByUser(ctx, user)) return true
        Actions.openApp(ctx, pkg)
        nap(2_200)
        if (query.isNotEmpty()) { repeat(2) { if (searchOpen(query)) return true; svc()?.back(); nap(700); svc()?.back(); nap(900) } }
        repeat(3) {
            val j = nodesJson()
            if (hasEditable(j) && mentions(j, names)) return true                    // already inside that chat
            if (click(names, false, 3_000)) {
                nap(1_600)
                if (hasEditable(nodesJson())) return true
            }
            if (click(listOf("Search"), false, 2_500)) {                           // not in the list: search for it
                nap(700)
                svc()?.typeText(names.first(), true)
                nap(1_800)
                if (click(names, false, 4_000)) { nap(1_600); if (hasEditable(nodesJson())) return true }
                else {                                                              // custom-drawn result: tap the first row
                    val dm = ctx.resources.displayMetrics
                    svc()?.tapRect(intArrayOf(dm.widthPixels / 4, (dm.heightPixels * 0.14f).toInt(), dm.widthPixels * 3 / 4, (dm.heightPixels * 0.18f).toInt()))
                    nap(1_800)
                    if (hasEditable(nodesJson()) || ocrNodes()?.contains("Message", true) == true) return true
                }
            }
            svc()?.back(); nap(900)
        }
        return false
    }

    /** Type [text] (or paste what is on the clipboard when [text] is empty) in the open chat and press Send. */
    private fun send(text: String): Boolean {
        val s = svc() ?: return false
        click(listOf("Message"), false, 2_000)
        nap(500)
        val ok = if (text.isNotEmpty()) (s.typeText(text, true) || pasteKey())
                 else pasteKey()
        if (!ok) return false
        nap(500)
        if (click(JerryAccessibilityService.SEND_LABELS, true, 2_500)) return true
        // Telegram X: the send arrow has no label; it sits at the right end of the message box
        val a = try { JSONArray(nodesJson() ?: "[]") } catch (_: Exception) { JSONArray() }
        for (i in 0 until a.length()) {
            val o = a.getJSONObject(i)
            if (o.optBoolean("e")) { val b = o.getJSONArray("b"); s.tapRect(intArrayOf((screenW() * 0.88f).toInt(), b.getInt(1), (screenW() * 0.99f).toInt(), b.getInt(3))); return true }
        }
        return false
    }

    private fun pasteKey(): Boolean {
        val r = Priv.su("input keyevent 279")                                      // KEYCODE_PASTE: pastes what you copied
        nap(400)
        return r != null && r.first == 0
    }

    // ------------------------------------------------------------ who is this number
    fun lookup(ctx: Context, numberIn: String, source: String) = launch(ctx) { my ->
        var number = numberIn
        if (source == "calllog" && number.isEmpty()) {
            number = lastUnknownCaller(ctx)
            if (number.isEmpty()) { say(ctx, "I couldn't find an unknown caller in your call log."); return@launch }
            Brain.tgKnown(number).takeIf { it.isNotEmpty() }?.let { say(ctx, it); return@launch }
        }
        if (!openChat(ctx, TRUECALLER, Prefs.str(ctx, Prefs.TG_TRUE_USER, "").ifBlank { "TrueCalleRobot" }, "Truecaller")) { say(ctx, "I couldn't open the Truecaller chat in Telegram."); return@launch }
        note("Truecaller: sending the number")
        if (!send(number)) { say(ctx, "I couldn't send the number in the chat."); return@launch }
        nap(2_500)
        if (number.isEmpty()) number = Brain.tgFindNumber(readScreen())      // pasted: read it from your message
        if (number.isEmpty()) { say(ctx, "I sent it, but I couldn't read the number back from the chat."); return@launch }
        var last = ""
        var stable = 0
        val end = System.currentTimeMillis() + 50_000
        while (live(my) && System.currentTimeMillis() < end) {
            nap(2_500)
            val r = try { JSONObject(Brain.tgReply(readScreen(), number)) } catch (_: Exception) { continue }
            val text = r.optString("text")
            val state = r.optString("state")
            if (state == "wait") continue
            if (text == last) stable++ else { stable = 0; last = text }
            if (state == "none" || state == "invalid" || stable >= 1) break                                 // the same reply twice: the bot has finished
        }
        say(ctx, if (last.isEmpty()) "The Truecaller chat did not answer in time." else Brain.tgFinishLookup(number, last))
    }

    /** The newest incoming or missed call from a number that is not in your contacts. */
    private fun lastUnknownCaller(ctx: Context): String = try {
        ctx.contentResolver.query(CallLog.Calls.CONTENT_URI, arrayOf(CallLog.Calls.NUMBER, CallLog.Calls.CACHED_NAME, CallLog.Calls.TYPE),
            null, null, CallLog.Calls.DATE + " DESC")?.use { c ->
            var n = 0
            var found = ""
            while (c.moveToNext() && n++ < 40 && found.isEmpty()) {
                val type = c.getInt(2)
                if ((type == CallLog.Calls.INCOMING_TYPE || type == CallLog.Calls.MISSED_TYPE) && c.getString(1).isNullOrBlank()) found = c.getString(0) ?: ""
            }
            found
        } ?: ""
    } catch (_: Throwable) { "" }

    // ------------------------------------------------------------ download a movie
    fun movie(ctx: Context, name: String) = launch(ctx) { my ->
        if (!openChat(ctx, MOVIE_CHAT, Prefs.str(ctx, Prefs.TG_MOVIE_USER, "").ifBlank { "PeruchazhiX1bot" }, "Peru")) { say(ctx, "I couldn't open the movie chat in Telegram."); return@launch }
        note("Movie: asking for $name")
        if (!send(name)) { say(ctx, "I couldn't send the movie name."); return@launch }
        // wait for the quality buttons
        var optsJson = "[]"
        var count = 0
        val end = System.currentTimeMillis() + 75_000
        var stableFor = 0
        var joinedFirst = false
        var resent = false
        while (live(my) && System.currentTimeMillis() < end) {
            nap(3_000)
            val o = Brain.tgOptions(readScreen())
            val n = try { JSONArray(o).length() } catch (_: Exception) { 0 }
            if (n > 0 && n == count) stableFor++ else stableFor = 0
            count = n
            if (n > 0) optsJson = o
            if (n > 0 && stableFor >= 1) break
            if (n == 0 && joinStep()) { joinedFirst = true; note("Movie: joining the channel first"); continue }
            if (n == 0 && joinedFirst && !resent) { resent = true; send(name) }
        }
        val opts = try { JSONArray(optsJson) } catch (_: Exception) { JSONArray() }
        if (opts.length() == 0) { say(ctx, "The chat did not send any quality options for $name."); return@launch }
        pendingChoice = -1
        say(ctx, Brain.tgAsk(optsJson))
        val until = System.currentTimeMillis() + 62_000
        while (live(my) && pendingChoice == -1 && System.currentTimeMillis() < until) nap(500)
        if (!live(my)) return@launch
        if (pendingChoice == -2) { say(ctx, "Okay, I won't download it."); return@launch }
        var idx = pendingChoice
        if (idx == -1) { idx = Brain.tgDefault(optsJson); say(ctx, "No answer, so I'm taking the 1080p one.") }
        if (idx >= opts.length()) idx = 0
        val label = opts.getJSONObject(idx).getString("label")
        // the buttons may have moved: find the same one again, then tap it
        val fresh = try { JSONArray(Brain.tgOptions(readScreen())) } catch (_: Exception) { opts }
        var target = opts.getJSONObject(idx).getJSONArray("b")
        for (i in 0 until fresh.length()) if (fresh.getJSONObject(i).getString("label") == label) target = fresh.getJSONObject(i).getJSONArray("b")
        svc()?.tapRect(intArrayOf(target.getInt(0), target.getInt(1), target.getInt(2), target.getInt(3)))
        note("Movie: asked for $label")
        // After the tap: START bar -> (maybe) "JOIN UPDATES CHANNEL" -> channel page JOIN / REQUEST TO JOIN -> back -> file card -> tap its icon
        var started = false
        val end2 = System.currentTimeMillis() + 90_000
        var tappedStart = 0
        while (live(my) && !started && System.currentTimeMillis() < end2) {
            nap(2_200)
            val lines = ocrList()
            if (lines.isEmpty()) continue
            val h = screenH(); val w = screenW()
            fun find(re: Regex, minY: Int = 0): Pair<String, IntArray>? = lines.lastOrNull { it.second[1] >= minY && re.containsMatchIn(it.first.trim()) }
            // 1. the file card: not started shows "1,021.29 MiB MKV", started shows "12% of 1,021.29 MiB"
            val sized = find(Regex("\\d[\\d,.]*\\s*(MiB|GiB)", RegexOption.IGNORE_CASE), (h * 0.12f).toInt())
            if (sized != null) {
                if (Regex("%\\s*of", RegexOption.IGNORE_CASE).containsMatchIn(sized.first)) { started = true; break }   // already downloading
                val b = sized.second
                svc()?.tapRect(intArrayOf((w * 0.04f).toInt(), b[1] - 75, (w * 0.20f).toInt(), b[3] + 5))
                nap(1_500)
                val again = ocrList().lastOrNull { Regex("%\\s*of", RegexOption.IGNORE_CASE).containsMatchIn(it.first) }
                if (again != null) { started = true; break }
                continue
            }
            // 2. the START bar at the bottom of the chat
            val start = find(Regex("^START$"), (h * 0.85f).toInt())
            if (start != null && tappedStart < 3) { tappedStart++; svc()?.tapRect(start.second); note("Movie: START"); continue }
            // 3. the join button on the channel page (no composer, no START)
            val inChat = lines.any { it.first.contains("Message", true) } || start != null
            val joinPage = find(Regex("^(request to join|join)( channel| group)?$", RegexOption.IGNORE_CASE), (h * 0.80f).toInt())
            if (!inChat && joinPage != null) { svc()?.tapRect(joinPage.second); note("Movie: joining"); nap(2_500); svc()?.back(); nap(1_500); continue }
            // 4. the "JOIN UPDATES CHANNEL" button just above the message box
            val banner = find(Regex("updates?\\s*channel", RegexOption.IGNORE_CASE), (h * 0.45f).toInt())
            if (banner != null && lines.none { it.first.contains("please join", true) && it.second[1] > banner.second[1] }) {
                svc()?.tapRect(banner.second); note("Movie: opening the updates channel"); nap(2_500); continue
            }
        }
        say(ctx, if (started) "Downloading $name, $label. Telegram will keep going in the background."
                 else "I chose $label. Check the chat; the file may need one tap to start downloading.")
    }
}
