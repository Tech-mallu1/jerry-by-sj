package com.techmallu.jerry

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import org.json.JSONObject
import java.io.File

/**
 * Puts the newest Jerry zip into the GitHub repository, watches the build, then either updates Jerry or sends the build error to Claude.
 * All the GitHub work is in ghpush.py; this file finds the zip, runs the steps in order and talks.
 * The token is kept only in Jerry's settings. Nothing runs without one.
 */
object GitHubSync {
    @Volatile private var running = false

    fun token(ctx: Context) = Prefs.str(ctx, Prefs.GH_TOKEN, "").trim()
    fun repo(ctx: Context) = Prefs.str(ctx, Prefs.GH_REPO, "").trim().ifEmpty { "Tech-mallu1/jerry-by-sj" }
    fun branch(ctx: Context) = Prefs.str(ctx, Prefs.GH_BRANCH, "").trim().ifEmpty { "main" }

    fun pickedZip(ctx: Context) = File(ctx.cacheDir, "picked.zip")

    /** The newest zip in Downloads (needs root on Android 11+) or the one picked in settings. */
    private fun findZip(ctx: Context, picked: Boolean): File? {
        val pk0 = pickedZip(ctx)
        if (picked && pk0.exists() && pk0.length() > 0) return pk0
        // "All files access": read the newest zip in Download directly (no root)
        if (android.os.Build.VERSION.SDK_INT >= 30 && android.os.Environment.isExternalStorageManager()) {
            val z = File("/sdcard/Download").listFiles { f -> f.isFile && f.name.endsWith(".zip", true) }?.maxByOrNull { it.lastModified() }
            if (z != null && z.length() > 0) return z
        }
        if (Priv.hasRoot()) {
            val r = Priv.su("ls -t /sdcard/Download/*.zip 2>/dev/null | head -1")
            val p = r?.second?.trim().orEmpty()
            if (p.startsWith("/")) {
                val out = File(ctx.cacheDir, "newest.zip")
                val c = Priv.su("cat '${p.replace("'", "")}' > '${out.absolutePath}' && chmod 666 '${out.absolutePath}'")
                if (c != null && c.first == 0 && out.length() > 0) return out
            }
        }
        val pk = pickedZip(ctx)
        return if (pk.exists() && pk.length() > 0) pk else null
    }

    /** mode: push | claude | status. [first] gets the first spoken result; later results are announced. */
    fun start(ctx: Context, mode: String, first: (String) -> Unit) {
        if (token(ctx).isEmpty()) return first("Add your GitHub token in Jerry's settings first.")
        if (running) return first("I'm already working on a build.")
        running = true
        Thread {
            var firstSent = false
            fun f(m: String) { if (!firstSent) { firstSent = true; first(m) } else ClaudeApp.say(ctx, m) }
            try {
                if (mode == "status") { f(status(ctx)); return@Thread }
                val t0 = System.currentTimeMillis()
                if (mode == "claude") {
                    if (android.os.Build.VERSION.SDK_INT >= 30 && !android.os.Environment.isExternalStorageManager() && !Priv.hasRoot()) {
                        f("Allow All files access for Jerry in settings, so I can read the zip after Claude downloads it.")
                        try { ctx.startActivity(android.content.Intent(android.provider.Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION, android.net.Uri.parse("package:" + ctx.packageName)).addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK)) } catch (_: Throwable) {}
                        return@Thread
                    }
                    var why: String? = null
                    val latch = java.util.concurrent.CountDownLatch(1)
                    android.os.Handler(android.os.Looper.getMainLooper()).post {
                        ClaudeApp.fetchZip(ctx, Prefs.str(ctx, "claude_chat", "").ifBlank { "Jerry android assistant" }) { m -> why = m; latch.countDown() }
                    }
                    if (!latch.await(120, java.util.concurrent.TimeUnit.SECONDS)) { f("Claude took too long to show the zip."); return@Thread }
                    if (why != null) { f(why!!); return@Thread }
                    Thread.sleep(6000)                                   // let the download finish
                }
                val found = findZip(ctx, mode == "picked")
                val fresh = if (mode == "claude" && found != null && found.lastModified() < t0 - 5000) null else found
                val zipFile = fresh ?: run {
                    f(if (mode == "claude") "I pressed Download but no new zip appeared in the Download folder." else "I couldn't find a zip. Download it from Claude, or pick one in Jerry's settings.")
                    return@Thread
                }
                val r = JSONObject(Brain.ghPush(zipFile.absolutePath, repo(ctx), branch(ctx), token(ctx)))
                if (!r.optBoolean("ok")) { f(r.optString("error", "The push failed.")); return@Thread }
                if (r.optBoolean("noop")) { f("GitHub already has exactly this zip."); return@Thread }
                val v = r.optString("version")
                f("Pushed ${if (v.isEmpty()) "the zip" else "version $v"} to GitHub. I'll watch the build.")
                watch(ctx, r.getString("sha"), v)
            } catch (t: Throwable) {
                f("Something went wrong: " + (t.message ?: "unknown"))
            } finally { running = false }
        }.also { it.isDaemon = true }.start()
    }

    private fun bestEffortDownload(ctx: Context) {
        val svc = JerryAccessibilityService.instance ?: return
        val latch = java.util.concurrent.CountDownLatch(1)
        android.os.Handler(android.os.Looper.getMainLooper()).post {
            if (ClaudeApp.open(ctx)) svc.waitAndClick(listOf("Download"), setOf(ClaudeApp.PKG), false, 6000, 2500) { latch.countDown() } else latch.countDown()
        }
        latch.await(15, java.util.concurrent.TimeUnit.SECONDS)
        Thread.sleep(5000)
    }

    private fun status(ctx: Context): String {
        val sha = Prefs.str(ctx, "gh_last_sha", "")
        if (sha.isEmpty()) return "I haven't pushed anything yet."
        val r = JSONObject(Brain.ghRun(repo(ctx), token(ctx), sha))
        if (!r.optBoolean("found")) return r.optString("error", "The build hasn't started yet.")
        return when {
            r.optString("status") != "completed" -> "The build is still running."
            r.optString("conclusion") == "success" -> "The build finished fine."
            else -> "The build failed."
        }
    }

    private fun watch(ctx: Context, sha: String, version: String) {
        Prefs.setStr(ctx, "gh_last_sha", sha)
        val end = System.currentTimeMillis() + 40 * 60_000L
        while (System.currentTimeMillis() < end) {
            Thread.sleep(20_000)
            val r = try { JSONObject(Brain.ghRun(repo(ctx), token(ctx), sha)) } catch (_: Throwable) { continue }
            if (!r.optBoolean("found")) continue
            if (r.optString("status") != "completed") continue
            if (r.optString("conclusion") == "success") return onSuccess(ctx, version)
            return onFailure(ctx, r.getLong("id"), r.optString("number"))
        }
        ClaudeApp.say(ctx, "The build is taking too long. I stopped watching. Ask me for the build status later.")
    }

    private fun onSuccess(ctx: Context, version: String) {
        ClaudeApp.say(ctx, "The build finished. Checking for the new version.")
        val want = AutoUpdate.installedCode(ctx)
        for (i in 0 until 12) {                       // the update file is written by the build a moment after it ends
            val (info, _) = AutoUpdate.fetch(ctx)
            if (info != null && info.code > want) {
                val err = AutoUpdate.installLatest(ctx)
                if (err != null) ClaudeApp.say(ctx, err)
                return
            }
            Thread.sleep(10_000)
        }
        ClaudeApp.say(ctx, "The build is done but I don't see a newer version yet. Say check for update in a minute.")
    }

    private fun onFailure(ctx: Context, runId: Long, number: String) {
        val j = try { JSONObject(Brain.ghFailure(repo(ctx), token(ctx), runId.toString(), number)) } catch (_: Throwable) { JSONObject() }
        val text = j.optString("text")
        if (text.isEmpty()) { ClaudeApp.say(ctx, "The build failed, but I couldn't read the details."); return }
        try {
            (ctx.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager).setPrimaryClip(ClipData.newPlainText("Build error", text))
        } catch (_: Throwable) {}
        ClaudeApp.say(ctx, "The build failed. I'm sending the error to Claude.")
        val latch = java.util.concurrent.CountDownLatch(1)
        android.os.Handler(android.os.Looper.getMainLooper()).post {
            ClaudeApp.type(ctx, text, true) { err ->
                ClaudeApp.say(ctx, err?.let { "$it The error is copied, so you can paste it." } ?: "Sent. When Claude gives a new zip, say update from Claude.")
                latch.countDown()
            }
        }
        latch.await(60, java.util.concurrent.TimeUnit.SECONDS)
    }
}
