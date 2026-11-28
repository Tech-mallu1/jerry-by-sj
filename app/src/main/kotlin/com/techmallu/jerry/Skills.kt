package com.techmallu.jerry

import android.content.Context
import android.os.Handler
import android.os.Looper
import org.json.JSONArray
import org.json.JSONObject

/** Things you taught Jerry in learning mode: a name and the steps you showed. */
object Skills {
    private const val KEY = "skills_json"
    private val main = Handler(Looper.getMainLooper())
    @Volatile private var cancelled = false

    class Skill(val name: String, val steps: JSONArray)

    fun all(ctx: Context): MutableList<Skill> {
        val out = ArrayList<Skill>()
        try {
            val arr = JSONArray(Prefs.str(ctx, KEY, "[]"))
            for (i in 0 until arr.length()) {
                val o = arr.getJSONObject(i)
                out.add(Skill(o.getString("name"), o.getJSONArray("steps")))
            }
        } catch (_: Exception) {}
        return out
    }

    private fun save(ctx: Context, list: List<Skill>) {
        val arr = JSONArray()
        for (s in list) arr.put(JSONObject().put("name", s.name).put("steps", s.steps))
        Prefs.setStr(ctx, KEY, arr.toString())
        refreshBrain(ctx)
    }

    /** Tell the Python brain which phrases to listen for. */
    fun refreshBrain(ctx: Context) {
        val arr = JSONArray()
        for (s in all(ctx)) arr.put(JSONObject().put("name", s.name).put("steps", s.steps.length()))
        try { Brain.setSkills(arr.toString()) } catch (_: Throwable) {}
    }

    fun add(ctx: Context, name: String, steps: JSONArray) {
        val list = all(ctx)
        list.removeAll { it.name.equals(name, true) }
        list.add(Skill(name.trim(), steps))
        save(ctx, list)
    }

    fun remove(ctx: Context, name: String): Boolean {
        val list = all(ctx)
        val ok = list.removeAll { it.name.equals(name, true) }
        if (ok) save(ctx, list)
        return ok
    }

    fun find(ctx: Context, name: String): Skill? = all(ctx).firstOrNull { it.name.equals(name, true) }

    fun cancelRun() { cancelled = true }

    /** Replay the recorded steps one after another, waiting a sensible time between them. */
    fun run(ctx: Context, skill: Skill, done: (Boolean) -> Unit) {
        val svc = JerryAccessibilityService.instance
        if (svc == null) { done(false); return }
        cancelled = false
        var okCount = 0
        val n = skill.steps.length()
        fun step(i: Int) {
            if (cancelled || i >= n) { done(okCount > 0 || n == 0); return }
            val s = skill.steps.getJSONObject(i)
            val wait = s.optLong("d", 800).coerceIn(600L, 2_800L)
            main.postDelayed({
                if (cancelled) { done(false); return@postDelayed }
                var ok = false
                try {
                    when (s.optString("t")) {
                        "open" -> ok = Actions.openApp(ctx, s.getString("pkg"))
                        "click" -> {
                            val bb = s.optJSONArray("b")
                            val b = if (bb != null && bb.length() == 4) intArrayOf(bb.getInt(0), bb.getInt(1), bb.getInt(2), bb.getInt(3)) else null
                            ok = svc.replayClick(s.optString("label"), s.optString("rid"), b)
                        }
                        "text" -> ok = svc.typeText(s.optString("text"), true)
                        "scroll" -> ok = svc.swipe(s.optString("dir", "down"))
                    }
                } catch (_: Exception) {}
                if (ok) okCount++
                // an app needs longer to open than a button needs to react
                main.postDelayed({ step(i + 1) }, if (s.optString("t") == "open") 1_800L else 150L)
            }, wait)
        }
        step(0)
    }
}
