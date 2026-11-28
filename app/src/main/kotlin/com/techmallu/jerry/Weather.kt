package com.techmallu.jerry

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.location.Location
import android.location.LocationManager
import androidx.core.content.ContextCompat
import androidx.work.Constraints
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.Worker
import androidx.work.WorkerParameters
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.TimeUnit

object WeatherFetcher {
    // Used until a location is known (Kochi). Allow location permission for your own place.
    private const val DEF_LAT = 9.9312
    private const val DEF_LON = 76.2673

    fun location(ctx: Context): Pair<Double, Double> {
        if (ContextCompat.checkSelfPermission(ctx, Manifest.permission.ACCESS_COARSE_LOCATION) == PackageManager.PERMISSION_GRANTED) {
            val lm = ctx.getSystemService(Context.LOCATION_SERVICE) as LocationManager
            var best: Location? = null
            for (p in listOf(LocationManager.NETWORK_PROVIDER, LocationManager.PASSIVE_PROVIDER, LocationManager.GPS_PROVIDER)) {
                try {
                    val l = lm.getLastKnownLocation(p)
                    if (l != null && (best == null || l.time > best.time)) best = l
                } catch (_: Exception) {}
            }
            if (best != null) {
                Prefs.setStr(ctx, "lat", best.latitude.toString())
                Prefs.setStr(ctx, "lon", best.longitude.toString())
                return best.latitude to best.longitude
            }
        }
        val lat = Prefs.str(ctx, "lat", "").toDoubleOrNull()
        val lon = Prefs.str(ctx, "lon", "").toDoubleOrNull()
        return if (lat != null && lon != null) lat to lon else DEF_LAT to DEF_LON
    }

    private fun fetch(lat: Double, lon: Double): String? = try {
        val url = URL(
            "https://api.open-meteo.com/v1/forecast?latitude=$lat&longitude=$lon" +
                "&current=temperature_2m,weather_code,precipitation,wind_speed_10m" +
                "&hourly=weather_code,precipitation_probability&forecast_hours=4&timezone=auto"
        )
        val c = url.openConnection() as HttpURLConnection
        c.connectTimeout = 8000; c.readTimeout = 8000
        try { c.inputStream.bufferedReader().use { it.readText() } } finally { c.disconnect() }
    } catch (_: Exception) { null }

    /** Called by the background worker: speaks only when something new (rain, thunder...) is coming. */
    fun checkAndAnnounce(ctx: Context) {
        val (lat, lon) = location(ctx)
        val json = fetch(lat, lon) ?: return
        val lang = Announcer.pickLang(ctx)
        val r = Brain.weatherAlert(json, lang)
        val kind = r.optString("kind", "none")
        if (kind == "none") { Prefs.setStr(ctx, "w_kind", ""); return }
        val lastKind = Prefs.str(ctx, "w_kind", "")
        val lastTime = Prefs.long(ctx, "w_time", 0)
        val now = System.currentTimeMillis()
        if (kind == lastKind && now - lastTime < 3 * 3600_000L) return
        Prefs.setStr(ctx, "w_kind", kind)
        Prefs.setLong(ctx, "w_time", now)
        Announcer.say(ctx, r.optString("say"), lang)
    }

    /** Blocking: the weather sentence for the wake-up briefing (call from a background thread). */
    fun reportText(ctx: Context, lang: String): String? {
        val (lat, lon) = location(ctx)
        val json = fetch(lat, lon) ?: return null
        return Brain.weatherReport(json, lang)
    }

    /** "What's the weather?" - runs on a background thread, [cb] gets the sentence to speak. */
    fun report(ctx: Context, lang: String, cb: (String) -> Unit) {
        Thread {
            val (lat, lon) = location(ctx)
            val json = fetch(lat, lon)
            cb(
                if (json == null) {
                    if (lang == "ml") "ഇപ്പോൾ കാലാവസ്ഥ ലഭിച്ചില്ല. ഇന്റർനെറ്റ് പരിശോധിക്കൂ." else "I couldn't get the weather. Please check your internet."
                } else Brain.weatherReport(json, lang)
            )
        }.start()
    }
}

class WeatherWorker(ctx: Context, p: WorkerParameters) : Worker(ctx, p) {
    override fun doWork(): Result {
        try { WeatherFetcher.checkAndAnnounce(applicationContext) } catch (_: Throwable) {}
        return Result.success()
    }
}

object WeatherScheduler {
    private const val NAME = "jerry_weather"

    fun apply(ctx: Context) {
        val wm = WorkManager.getInstance(ctx)
        if (Prefs.flag(ctx, Prefs.ANN_WEATHER, true)) {
            val req = PeriodicWorkRequestBuilder<WeatherWorker>(15, TimeUnit.MINUTES)
                .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
                .build()
            wm.enqueueUniquePeriodicWork(NAME, ExistingPeriodicWorkPolicy.KEEP, req)
        } else {
            wm.cancelUniqueWork(NAME)
        }
    }
}
