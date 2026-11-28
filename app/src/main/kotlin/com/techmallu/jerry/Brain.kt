package com.techmallu.jerry

import android.content.Context
import com.chaquo.python.PyObject
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import org.json.JSONObject

/** Thin bridge to the Python brain (app/src/main/python/brain.py, weather.py). */
object Brain {
    lateinit var app: Context

    @Synchronized
    private fun module(name: String): PyObject {
        if (!Python.isStarted()) Python.start(AndroidPlatform(app))
        return Python.getInstance().getModule(name)
    }

    fun warmUp() {
        module("brain"); module("weather")
    }

    private fun fallback(msg: String) =
        JSONObject().put("type", "say").put("say", msg).put("lang", "en")

    fun reset() { module("brain").callAttr("reset_all") }

    fun configure(confirmScreen: Boolean, name: String = "Sai") {
        module("brain").callAttr("configure", JSONObject().put("confirm_screen", confirmScreen).put("name", name).toString())
    }

    fun setSkills(json: String) {
        module("brain").callAttr("set_skills", json)
    }

    fun setContext(contactsJson: String, appsJson: String) {
        module("brain").callAttr("set_context", contactsJson, appsJson)
    }

    fun handle(text: String): JSONObject = try {
        JSONObject(module("brain").callAttr("handle", text).toString())
    } catch (e: Exception) {
        fallback("Sorry, something went wrong.")
    }

    fun handleScreen(op: String, target: String, nodesJson: String, appLabel: String, screenCtx: String = ""): JSONObject = try {
        JSONObject(module("brain").callAttr("handle_screen", op, target, nodesJson, appLabel, screenCtx).toString())
    } catch (e: Exception) {
        fallback("Sorry, I couldn't read the screen.")
    }

    /** Web research (runs Python, which uses the network: call off the main thread). Returns {ok, say, lang}. */
    fun analyze(query: String, lang: String): JSONObject = try {
        JSONObject(module("analyze").callAttr("run", query, lang).toString())
    } catch (e: Throwable) {
        JSONObject().put("ok", false).put("say", "I couldn't look that up.").put("lang", "en")
    }

    fun weatherReport(json: String, lang: String): String = try {
        JSONObject(module("weather").callAttr("report", json, lang).toString()).optString("say")
    } catch (e: Exception) {
        "I couldn't get the weather right now."
    }

    fun describeColors(samplesJson: String, lang: String): String = try {
        JSONObject(module("brain").callAttr("describe_colors", samplesJson, lang).toString()).optString("say")
    } catch (e: Exception) {
        if (lang == "ml") "നിറം തിരിച്ചറിയാൻ കഴിഞ്ഞില്ല." else "I couldn't work out the colours."
    }

    fun weatherAlert(json: String, lang: String): JSONObject = try {
        JSONObject(module("weather").callAttr("alert", json, lang).toString())
    } catch (e: Exception) {
        JSONObject().put("kind", "none").put("say", "")
    }
}
