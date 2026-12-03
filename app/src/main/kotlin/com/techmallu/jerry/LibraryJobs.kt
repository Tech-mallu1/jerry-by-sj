package com.techmallu.jerry

import android.content.Context
import android.net.Uri
import java.io.File

/** Runs the slow library work (downloads, adding a file, the Gmail address scan) on a thread and announces the result. */
object LibraryJobs {
    @Volatile private var running = false

    fun busy() = running

    private fun run(ctx: Context, first: (String) -> Unit, work: () -> String) {
        if (running) return first("I'm already working on a library job.")
        running = true
        Thread {
            try { val r = work(); first(r) } catch (t: Throwable) { first("That failed: " + (t.message ?: "unknown")) } finally { running = false }
        }.also { it.isDaemon = true }.start()
    }

    /** key: english | hindi | webster | python | kotlin | all. */
    fun download(ctx: Context, key: String, say: (String) -> Unit) = run(ctx, say) { Brain.libDownload(key) }

    fun addFile(ctx: Context, uri: Uri, say: (String) -> Unit) {
        val name = try {
            ctx.contentResolver.query(uri, arrayOf(android.provider.OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c ->
                if (c.moveToFirst()) c.getString(0) else null
            }
        } catch (_: Throwable) { null } ?: (uri.lastPathSegment ?: "book.txt")
        val tmp = File(ctx.cacheDir, "lib_pick.bin")
        val ok = try { ctx.contentResolver.openInputStream(uri)?.use { i -> tmp.outputStream().use { o -> i.copyTo(o) } }; true } catch (_: Throwable) { false }
        if (!ok) return say("I couldn't read that file.")
        run(ctx, say) { Brain.libAddFile(name, tmp.absolutePath).also { tmp.delete() } }
    }

    fun gmailScan(ctx: Context, say: (String) -> Unit) {
        val u = Prefs.str(ctx, Prefs.GM_USER, ""); val p = Prefs.str(ctx, Prefs.GM_PASS, "")
        if (u.isBlank() || p.isBlank()) return say("Put your Gmail address and an app password in Jerry's settings first.")
        run(ctx, say) { Brain.gmailScan(u, p) }
    }

    fun status(): String = Brain.libStatus()
}
