package com.techmallu.jerry

import android.content.Context
import java.net.HttpURLConnection
import java.net.URL

/** Sync with Jerry PC over Wi-Fi: send this phone's learning items and astrology profiles, get the PC's back, merge both ways. Logins never travel. */
object PcSync {
    fun run(ctx: Context): Pair<Boolean, String> {
        val host = Prefs.str(ctx, "pc_host", "").trim()
        val port = Prefs.str(ctx, "pc_port", "8765").trim().ifBlank { "8765" }
        val token = Prefs.str(ctx, "pc_token", "").trim()
        if (host.isEmpty() || token.isEmpty()) return false to "Enter the PC address and token in Jerry settings, under PC sync."
        return try {
            val body = Brain.syncBundle()
            val c = URL("http://$host:$port/bundle").openConnection() as HttpURLConnection
            c.requestMethod = "POST"; c.connectTimeout = 6000; c.readTimeout = 15000; c.doOutput = true
            c.setRequestProperty("X-Jerry-Token", token); c.setRequestProperty("Content-Type", "application/json; charset=utf-8")
            c.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
            if (c.responseCode == 401) return false to "The PC says the token is wrong."
            val reply = c.inputStream.bufferedReader(Charsets.UTF_8).readText()
            Brain.syncApply(reply)
            val n = try { org.json.JSONObject(reply).optJSONArray("learning")?.length() ?: 0 } catch (_: Exception) { 0 }
            Prefs.setStr(ctx, "pc_last", "Synced " + java.text.SimpleDateFormat("d MMM, h:mm a", java.util.Locale.US).format(java.util.Date()) + ", $n learning items")
            true to "Synced with the PC. $n learning items now on both."
        } catch (e: Throwable) { false to "I couldn't reach the PC. Check it is on the same Wi-Fi and Jerry PC is open." }
    }
}
