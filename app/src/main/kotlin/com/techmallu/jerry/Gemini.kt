package com.techmallu.jerry

import android.content.Context
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

/**
 * Sends one spoken question to Gemini and returns the answer to speak. The request and the answer text are built in gemini.py;
 * this file only makes the web call. The API key is read from Jerry's settings and sent as a header, never logged or stored elsewhere.
 * Nothing is sent unless a key is set and Gemini is switched on.
 */
object Gemini {
    fun enabled(ctx: Context) = Prefs.flag(ctx, Prefs.AI_ON, true) && Prefs.str(ctx, Prefs.AI_KEY, "").isNotBlank()

    fun model(ctx: Context): String = Prefs.str(ctx, Prefs.AI_MODEL, "").trim()

    /** Blocking call: run on a background thread. Returns the sentence to speak. */
    fun ask(ctx: Context, question: String, model: String): String = askFull(ctx, question, model).second

    /** (text for the screen, text to speak). The screen text is empty when there was no real answer. */
    fun askFull(ctx: Context, question: String, model: String): Pair<String, String> {
        val key = Prefs.str(ctx, Prefs.AI_KEY, "").trim()
        if (key.isEmpty()) return Pair("", "Gemini isn't set up. Add your key in Jerry's settings.")
        val req = try { JSONObject(Brain.aiRequest(question, model)) } catch (_: Throwable) { return Pair("", "I couldn't prepare that question.") }
        var c: HttpURLConnection? = null
        return try {
            c = (URL(req.getString("url")).openConnection() as HttpURLConnection).apply {
                requestMethod = "POST"; connectTimeout = 10_000; readTimeout = 35_000; doOutput = true
                setRequestProperty("Content-Type", "application/json")
                setRequestProperty("x-goog-api-key", key)
            }
            c.outputStream.use { it.write(req.getJSONObject("body").toString().toByteArray(Charsets.UTF_8)) }
            val code = c.responseCode
            val body = (if (code in 200..299) c.inputStream else c.errorStream)?.bufferedReader(Charsets.UTF_8)?.use { it.readText() } ?: ""
            if (code in 200..299) {
                val j = JSONObject(Brain.aiFull(body, question))
                Pair(j.optString("show"), j.optString("say"))
            } else Pair("", Brain.aiHttpError(code, body))
        } catch (_: java.net.UnknownHostException) { Pair("", "I'm offline, so I can't ask Gemini.")
        } catch (_: java.net.SocketTimeoutException) { Pair("", "Gemini took too long to answer.")
        } catch (_: Throwable) { Pair("", "I couldn't reach Gemini.")
        } finally { try { c?.disconnect() } catch (_: Throwable) {} }
    }
}
