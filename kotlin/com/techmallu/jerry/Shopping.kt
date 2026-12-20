package com.techmallu.jerry

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Handler
import android.os.Looper
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

/**
 * Price check: opens each shop's search page (in its app when installed), waits for it to load, reads the prices off the
 * screen through the accessibility service, and lets Python rank them. Also looks up phone specs on GSMArena.
 */
object Shopping {
    private val main = Handler(Looper.getMainLooper())

    private fun notify(ctx: Context, title: String, text: String) {
        try {
            val nm = ctx.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
            if (Build.VERSION.SDK_INT >= 26) nm.createNotificationChannel(NotificationChannel("shop", "Shopping", NotificationManager.IMPORTANCE_HIGH))
            nm.notify(7010, Notification.Builder(ctx, "shop").setSmallIcon(android.R.drawable.ic_dialog_info)
                .setContentTitle(title).setContentText(text).setStyle(Notification.BigTextStyle().bigText(text))
                .setContentIntent(PendingIntent.getActivity(ctx, 7011, Intent(ctx, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)).build())
        } catch (_: Throwable) {}
    }

    private fun lines(): List<String> {
        val out = ArrayList<String>()
        try {
            val svc = JerryAccessibilityService.instance ?: return out
            val arr = JSONArray(svc.snapshot()?.json ?: "[]")
            for (k in 0 until arr.length()) {
                val o = arr.getJSONObject(k)
                for (key in listOf("t", "d")) { val s = o.optString(key).trim(); if (s.isNotEmpty() && s !in out) out.add(s) }
            }
        } catch (_: Throwable) {}
        return out
    }

    /** Runs on the main thread; [done] gets the final spoken summary. */
    fun priceCheck(ctx: Context, query: String, sites: List<String>, urls: JSONObject, done: (String) -> Unit) {
        if (JerryAccessibilityService.instance == null) { done("Turn on Jerry in Accessibility settings so I can read the shop pages."); return }
        val results = JSONObject()
        fun next(i: Int) {
            if (i >= sites.size) {
                val text = try { Brain.shopSummary(results.toString(), query) } catch (_: Throwable) { "I couldn't compare the prices." }
                notify(ctx, "Price check: $query", text)
                JerryAccessibilityService.instance?.home()
                done(text); return
            }
            val site = sites[i]
            try {
                ctx.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(urls.getString(site))).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            } catch (_: Throwable) { next(i + 1); return }
            // let the page load, read, scroll once and read again so a few results are on screen
            main.postDelayed({
                val first = lines()
                JerryAccessibilityService.instance?.swipe("down")
                main.postDelayed({
                    val all = ArrayList(first); for (l in lines()) if (l !in all) all.add(l)
                    try { results.put(site, JSONArray(Brain.shopScreen(JSONArray(all).toString(), query, site))) } catch (_: Throwable) {}
                    next(i + 1)
                }, 1800)
            }, 9000)
        }
        next(0)
    }

    private fun get(u: String): String? = try {
        val c = URL(u).openConnection() as HttpURLConnection
        c.connectTimeout = 9000; c.readTimeout = 9000
        c.setRequestProperty("User-Agent", "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 Chrome/120 Mobile Safari/537.36")
        c.setRequestProperty("Accept-Language", "en-IN,en;q=0.8")
        val body = c.inputStream.bufferedReader().use { it.readText() }; c.disconnect(); body
    } catch (_: Throwable) { null }

    /** Off the main thread. Returns the answer text. */
    fun phoneInfo(query: String, feature: String): String {
        val q = java.net.URLEncoder.encode(query, "UTF-8")
        val search = get("https://m.gsmarena.com/results.php3?sQuickSearch=yes&sName=$q")
            ?: return "I couldn't reach the spec site. Check your internet."
        val link = try { Brain.phoneLink(search) } catch (_: Throwable) { "" }
        if (link.isBlank()) return "I couldn't find a phone called $query. Try the full model name."
        val page = get("https://m.gsmarena.com/$link") ?: return "I found the phone but couldn't load its page."
        return try { Brain.phoneAnswer(page, feature) } catch (_: Throwable) { "I couldn't read the spec page." }
    }
}
