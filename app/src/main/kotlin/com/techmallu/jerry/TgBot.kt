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

    /** Get Telegram on screen inside the chat [names]. */
    private fun openChat(ctx: Context, names: List<String>): Boolean {
        val pkg = PKGS.firstOrNull { Apps.installed(ctx, it) } ?: run { say(ctx, "Telegram is not installed."); return false }
        Actions.openApp(ctx, pkg)
        nap(2_200)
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
        return click(JerryAccessibilityService.SEND_LABELS, true, 3_000)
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
        if (!openChat(ctx, TRUECALLER)) { say(ctx, "I couldn't open the Truecaller chat in Telegram."); return@launch }
        note("Truecaller: sending the number")
        if (!send(number)) { say(ctx, "I couldn't send the number in the chat."); return@launch }
        nap(2_500)
        if (number.isEmpty()) number = Brain.tgFindNumber(nodesJson() ?: "[]")      // pasted: read it from your message
        if (number.isEmpty()) { say(ctx, "I sent it, but I couldn't read the number back from the chat."); return@launch }
        var last = ""
        var stable = 0
        val end = System.currentTimeMillis() + 50_000
        while (live(my) && System.currentTimeMillis() < end) {
            nap(2_500)
            val r = try { JSONObject(Brain.tgReply(nodesJson() ?: "[]", number)) } catch (_: Exception) { continue }
            val text = r.optString("text")
            val state = r.optString("state")
            if (state == "wait") continue
            if (text == last) stable++ else { stable = 0; last = text }
            if (state == "none" || stable >= 1) break                                 // the same reply twice: the bot has finished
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
        if (!openChat(ctx, MOVIE_CHAT)) { say(ctx, "I couldn't open the movie chat in Telegram."); return@launch }
        note("Movie: asking for $name")
        if (!send(name)) { say(ctx, "I couldn't send the movie name."); return@launch }
        // wait for the quality buttons
        var optsJson = "[]"
        var count = 0
        val end = System.currentTimeMillis() + 75_000
        var stableFor = 0
        while (live(my) && System.currentTimeMillis() < end) {
            nap(3_000)
            val o = Brain.tgOptions(nodesJson() ?: "[]")
            val n = try { JSONArray(o).length() } catch (_: Exception) { 0 }
            if (n > 0 && n == count) stableFor++ else stableFor = 0
            count = n
            if (n > 0) optsJson = o
            if (n > 0 && stableFor >= 1) break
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
        val fresh = try { JSONArray(Brain.tgOptions(nodesJson() ?: "[]")) } catch (_: Exception) { opts }
        var target = opts.getJSONObject(idx).getJSONArray("b")
        for (i in 0 until fresh.length()) if (fresh.getJSONObject(i).getString("label") == label) target = fresh.getJSONObject(i).getJSONArray("b")
        svc()?.tapRect(intArrayOf(target.getInt(0), target.getInt(1), target.getInt(2), target.getInt(3)))
        note("Movie: asked for $label")
        // the bot now sends the file: press its download arrow
        var started = false
        val end2 = System.currentTimeMillis() + 60_000
        while (live(my) && !started && System.currentTimeMillis() < end2) {
            nap(3_000)
            started = click(listOf("Download", "Download file", "Download media"), false, 2_500)
        }
        say(ctx, if (started) "Downloading $name, $label. Telegram will keep going in the background."
                 else "I chose $label. Check the chat; the file may need one tap to start downloading.")
    }
}
