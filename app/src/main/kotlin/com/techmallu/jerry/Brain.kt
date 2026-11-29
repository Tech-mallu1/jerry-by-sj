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

    fun configure(auto: Boolean, name: String = "Sai", store: String = "") {
        module("brain").callAttr("configure", JSONObject().put("auto", auto).put("confirm_screen", !auto).put("name", name)
            .put("store", store).toString())
    }

    /** A button wasn't found: ask the memory which visible button looks closest ("" if none). */
    fun heal(appKey: String, wantedJson: String, nodesJson: String): String = try {
        module("memory").callAttr("heal_json", appKey, wantedJson, nodesJson).toString()
    } catch (e: Throwable) { "" }

    fun learnAlias(appKey: String, wanted: String, found: String) {
        try { module("memory").callAttr("learn_alias", appKey, wanted, found) } catch (_: Throwable) {}
    }

    fun appKey(pkg: String): String = try {
        module("mind").callAttr("key_for_pkg", pkg).toString().let { if (it == "None") "" else it }
    } catch (e: Throwable) { "" }

    fun setContext(contactsJson: String, appsJson: String) {
        module("brain").callAttr("set_context", contactsJson, appsJson)
    }

    fun handle(text: String): JSONObject = try {
        JSONObject(module("brain").callAttr("handle", text).toString())
    } catch (e: Exception) {
        fallback("Sorry, something went wrong.")
    }

    fun handleScreen(op: String, target: String, nodesJson: String, appLabel: String, screenCtx: String = "", pkg: String = ""): JSONObject = try {
        JSONObject(module("brain").callAttr("handle_screen", op, target, nodesJson, appLabel, screenCtx, pkg).toString())
    } catch (e: Exception) {
        fallback("Sorry, I couldn't read the screen.")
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
