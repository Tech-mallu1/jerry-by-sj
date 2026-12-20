package com.techmallu.jerry

import android.content.Context
import android.content.Intent
import android.location.LocationManager
import android.net.Uri
import android.os.Build
import android.provider.Settings

/** Google Maps turn-by-turn from a voice command, with location switched on first when it is off. */
object Nav {
    fun gpsOn(ctx: Context): Boolean = try {
        val lm = ctx.getSystemService(Context.LOCATION_SERVICE) as LocationManager
        if (Build.VERSION.SDK_INT >= 28) lm.isLocationEnabled else lm.isProviderEnabled(LocationManager.GPS_PROVIDER)
    } catch (_: Throwable) { true }

    /** Returns true if location was already on. Turns it on with root (or the secure setting) otherwise. */
    fun ensureGps(ctx: Context): Boolean {
        if (gpsOn(ctx)) return true
        Priv.su("cmd location set-location-enabled true")
        Thread.sleep(700)
        if (!gpsOn(ctx)) { Priv.su("settings put secure location_mode 3"); Thread.sleep(700) }
        if (!gpsOn(ctx)) {                                                   // no root: open the switch for you
            try { ctx.startActivity(Intent(Settings.ACTION_LOCATION_SOURCE_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) } catch (_: Throwable) {}
            Thread.sleep(1_200)
            JerryAccessibilityService.instance?.waitAndClick(listOf("Use location", "Location"), null, false, 2_500, 0) { }
            Thread.sleep(2_800)
        }
        return false
    }

    fun start(ctx: Context, dest: String, mode: String, avoid: String): Boolean {
        val uri = "google.navigation:q=" + Uri.encode(dest) + "&mode=" + mode + (if (avoid.isNotEmpty()) "&avoid=$avoid" else "")
        for (pkg in listOf("com.google.android.apps.maps", null)) {
            try {
                val i = Intent(Intent.ACTION_VIEW, Uri.parse(uri)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                if (pkg != null) i.setPackage(pkg)
                ctx.startActivity(i); return true
            } catch (_: Throwable) {}
        }
        return false
    }
}
