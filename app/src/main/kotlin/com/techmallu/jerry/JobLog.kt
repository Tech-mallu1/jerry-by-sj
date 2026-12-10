package com.techmallu.jerry

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** Every job Jerry applied to during job hunt: when, which site, which job. Answers "have you applied for anything?". */
object JobLog {
    private fun file(ctx: Context) = File(ctx.filesDir, "job_log.json")
    private fun read(ctx: Context): JSONArray = try { JSONArray(file(ctx).readText()) } catch (_: Throwable) { JSONArray() }

    @Synchronized fun add(ctx: Context, site: String, title: String) {
        try {
            val a = read(ctx)
            a.put(JSONObject().put("t", System.currentTimeMillis()).put("site", site).put("job", title.replace(Regex("\\s+"), " ").trim().take(120)))
            file(ctx).writeText(a.toString())
        } catch (_: Throwable) {}
    }

    fun summary(ctx: Context): String {
        val a = read(ctx)
        if (a.length() == 0) return "No. I haven't applied to any job yet."
        val by = LinkedHashMap<String, Int>()
        for (i in 0 until a.length()) { val s = a.getJSONObject(i).optString("site"); by[s] = (by[s] ?: 0) + 1 }
        val day = SimpleDateFormat("d MMM", Locale.ENGLISH)
        val last = (maxOf(0, a.length() - 5) until a.length()).reversed().joinToString(". ") {
            val o = a.getJSONObject(it); "${o.optString("job").take(70)} on ${o.optString("site")}, ${day.format(Date(o.optLong("t")))}"
        }
        val today = SimpleDateFormat("yyyyMMdd", Locale.ENGLISH).let { f -> val t = f.format(Date()); (0 until a.length()).count { f.format(Date(a.getJSONObject(it).optLong("t"))) == t } }
        return "Yes. I have applied to ${a.length()} jobs so far: " + by.entries.joinToString(", ") { "${it.value} on ${it.key}" } +
            ". $today of them today. The latest: $last."
    }
}
