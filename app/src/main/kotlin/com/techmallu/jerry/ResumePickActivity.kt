package com.techmallu.jerry

import android.app.Activity
import android.content.Intent
import android.os.Bundle
import java.io.File
import java.util.concurrent.CountDownLatch

/** Asks you to choose the resume file (PDF / Word) Jerry should upload. The choice is kept until you pick another. */
class ResumePickActivity : Activity() {
    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        val i = Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*")
            .putExtra(Intent.EXTRA_MIME_TYPES, arrayOf("application/pdf", "application/msword",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document"))
        try { startActivityForResult(i, 21) } catch (_: Throwable) { ResumeChoice.finish(false); finish() }
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(req: Int, res: Int, data: Intent?) {
        super.onActivityResult(req, res, data)
        val uri = data?.data
        var ok = false
        if (res == RESULT_OK && uri != null) {
            try {
                val name = (contentResolver.query(uri, arrayOf(android.provider.OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c -> if (c.moveToFirst()) c.getString(0) else null }) ?: "resume.pdf"
                val dst = File(filesDir, "chosen_resume")
                contentResolver.openInputStream(uri)?.use { i -> dst.outputStream().use { o -> i.copyTo(o) } }
                Prefs.setStr(this, "resume_chosen_name", name)
                ok = dst.length() > 0
                if (ok) ClaudeApp.say(applicationContext, "Okay, I'll use $name as your resume.")
            } catch (_: Throwable) {}
        }
        ResumeChoice.finish(ok)
        finish()
    }
}

object ResumeChoice {
    @Volatile private var latch: CountDownLatch? = null
    @Volatile private var picked = false
    fun chosen(ctx: android.content.Context): File? = File(ctx.filesDir, "chosen_resume").takeIf { it.exists() && it.length() > 0 }
    fun finish(ok: Boolean) { picked = ok; latch?.countDown() }

    /** Opens the picker and waits (up to 2 minutes) for the answer. Call from a background thread. */
    fun ask(ctx: android.content.Context): Boolean {
        val l = CountDownLatch(1); latch = l; picked = false
        try {
            ClaudeApp.say(ctx, "Please choose the resume file to upload.")
            ctx.startActivity(Intent(ctx, ResumePickActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        } catch (_: Throwable) { return false }
        try { l.await(120, java.util.concurrent.TimeUnit.SECONDS) } catch (_: Exception) {}
        return picked
    }
}
