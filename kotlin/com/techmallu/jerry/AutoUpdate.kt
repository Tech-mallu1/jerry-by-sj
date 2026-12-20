package com.techmallu.jerry

import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageInstaller
import android.os.Build
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.Worker
import androidx.work.WorkerParameters
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.util.concurrent.TimeUnit

/**
 * Update Jerry from a JSON manifest you host (for example a raw file in your GitHub repo):
 *   {"versionCode": 19, "versionName": "1.8.1", "url": "https://.../app-debug.apk", "sha256": "optional", "notes": "what changed"}
 * With Device Owner the install is silent. Without it, Android shows its normal install screen.
 * The new APK must be signed with the SAME key as the installed one, or Android refuses it.
 */
object AutoUpdate {
    const val KEY_URL = "update_url"
    const val KEY_AUTO = "update_auto"
    const val KEY_LAST = "update_last_msg"

    class Info(val code: Long, val name: String, val url: String, val sha: String, val notes: String)

    fun installedCode(ctx: Context): Long {
        val pi = ctx.packageManager.getPackageInfo(ctx.packageName, 0)
        return if (Build.VERSION.SDK_INT >= 28) pi.longVersionCode else @Suppress("DEPRECATION") pi.versionCode.toLong()
    }

    fun installedName(ctx: Context): String = ctx.packageManager.getPackageInfo(ctx.packageName, 0).versionName ?: "?"

    private fun http(u: String): HttpURLConnection =
        (URL(u).openConnection() as HttpURLConnection).apply { connectTimeout = 15000; readTimeout = 30000; instanceFollowRedirects = true }

    /** Reads the manifest. Returns (info or null, message). Call off the main thread. */
    fun fetch(ctx: Context): Pair<Info?, String> {
        val u = Prefs.str(ctx, KEY_URL, "").trim()
        val tok = GitHubSync.token(ctx)
        if (u.isEmpty() && tok.isEmpty()) return Pair(null, "Set the update address in the Jerry app first.")
        return try {
            // with a GitHub token the file comes straight from the API, which is not delayed like the raw web address
            val viaApi = if (tok.isNotEmpty()) try { Brain.ghUpdateJson(GitHubSync.repo(ctx), GitHubSync.branch(ctx), tok) } catch (_: Throwable) { "" } else ""
            val body = if (viaApi.isNotBlank()) viaApi else http(u).inputStream.bufferedReader().readText()
            val j = JSONObject(body)
            Pair(Info(j.getLong("versionCode"), j.optString("versionName", "?"), j.getString("url"),
                j.optString("sha256"), j.optString("notes")), "")
        } catch (t: Throwable) { Pair(null, "I couldn't read the update file.") }
    }

    /** Spoken summary of what's there; also tells you whether an install is possible. */
    fun check(ctx: Context): String {
        val (info, err) = fetch(ctx)
        if (info == null) return err
        return if (info.code > installedCode(ctx)) {
            val how = if (Priv.isOwner(ctx)) "I can install it silently. Say install the update." else "Say install the update and confirm the Android screen."
            "Version ${info.name} is available. You have ${installedName(ctx)}. $how"
        } else "You are on the latest version, ${installedName(ctx)}."
    }

    /** Downloads, checks the hash, and commits a package-installer session. Returns a message when it fails. */
    fun installLatest(ctx: Context): String? {
        val (info, err) = fetch(ctx)
        if (info == null) return err
        if (info.code <= installedCode(ctx)) return "You are already on the latest version."
        val f = File(ctx.cacheDir, "jerry-update.apk")
        try {
            val c = http(info.url)
            c.inputStream.use { i -> f.outputStream().use { o -> i.copyTo(o) } }
        } catch (t: Throwable) { return "The download failed. Check your internet." }
        if (info.sha.isNotBlank()) {
            val md = MessageDigest.getInstance("SHA-256")
            f.inputStream().use { i -> val b = ByteArray(8192); while (true) { val n = i.read(b); if (n < 0) break; md.update(b, 0, n) } }
            val hex = md.digest().joinToString("") { "%02x".format(it) }
            if (!hex.equals(info.sha.trim(), ignoreCase = true)) { f.delete(); return "The download did not match its checksum, so I stopped." }
        }
        return try {
            Speaker.speak(ctx, "Updating Jerry to version ${info.name}. I will be back in a moment.", "en")
            val pi = ctx.packageManager.packageInstaller
            val params = PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL)
            if (Build.VERSION.SDK_INT >= 31) params.setRequireUserAction(PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED)
            val id = pi.createSession(params)
            pi.openSession(id).use { s ->
                s.openWrite("jerry.apk", 0, f.length()).use { out ->
                    f.inputStream().use { it.copyTo(out) }
                    s.fsync(out)
                }
                val intent = Intent(ctx, InstallResultReceiver::class.java).setPackage(ctx.packageName)
                val pend = PendingIntent.getBroadcast(ctx, id, intent, PendingIntent.FLAG_MUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
                s.commit(pend.intentSender)
            }
            Prefs.setStr(ctx, KEY_LAST, "Updating to ${info.name}")
            null
        } catch (t: Throwable) { "The install could not start: " + (t.message ?: "unknown error") }
    }
}

/** Receives the installer's answer. With Device Owner the app is simply replaced; otherwise we open Android's confirm screen. */
class InstallResultReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        when (intent.getIntExtra(PackageInstaller.EXTRA_STATUS, -1)) {
            PackageInstaller.STATUS_PENDING_USER_ACTION -> {
                @Suppress("DEPRECATION")
                val i = intent.getParcelableExtra<Intent>(Intent.EXTRA_INTENT)
                if (i != null) ctx.startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            }
            PackageInstaller.STATUS_SUCCESS -> Prefs.setStr(ctx, AutoUpdate.KEY_LAST, "Updated")
            else -> {
                val m = intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE) ?: "unknown"
                Prefs.setStr(ctx, AutoUpdate.KEY_LAST, "Update failed: $m")
                Speaker.speak(ctx, "The update did not install. $m", "en")
            }
        }
    }
}

class UpdateWorker(ctx: Context, p: WorkerParameters) : Worker(ctx, p) {
    override fun doWork(): Result {
        val c = applicationContext
        try {
            if (Prefs.flag(c, AutoUpdate.KEY_AUTO, false) && Priv.isOwner(c)) AutoUpdate.installLatest(c)
            else Prefs.setStr(c, AutoUpdate.KEY_LAST, AutoUpdate.check(c))
        } catch (_: Throwable) {}
        return Result.success()
    }
}

object UpdateScheduler {
    private const val NAME = "jerry_update"
    fun apply(ctx: Context) {
        val wm = WorkManager.getInstance(ctx)
        if (Prefs.str(ctx, AutoUpdate.KEY_URL, "").isNotBlank()) {
            wm.enqueueUniquePeriodicWork(NAME, ExistingPeriodicWorkPolicy.KEEP,
                PeriodicWorkRequestBuilder<UpdateWorker>(24, TimeUnit.HOURS).build())
        } else wm.cancelUniqueWork(NAME)
    }
}
