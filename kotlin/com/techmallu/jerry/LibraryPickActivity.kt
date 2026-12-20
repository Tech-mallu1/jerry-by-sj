package com.techmallu.jerry

import android.app.Activity
import android.content.Intent
import android.os.Bundle

/** Invisible activity that opens the system file picker so a book can be added by voice ("add a book"). */
class LibraryPickActivity : Activity() {
    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        val i = Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*")
            .putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true)
        try { startActivityForResult(i, 7) } catch (_: Throwable) { finish() }
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(req: Int, res: Int, data: Intent?) {
        super.onActivityResult(req, res, data)
        if (res == RESULT_OK && data != null) {
            val uris = ArrayList<android.net.Uri>()
            data.data?.let { uris.add(it) }
            data.clipData?.let { c -> for (k in 0 until c.itemCount) uris.add(c.getItemAt(k).uri) }
            val ctx = applicationContext
            Thread {
                for (u in uris) {
                    while (LibraryJobs.busy()) Thread.sleep(500)
                    LibraryJobs.addFile(ctx, u) { m -> ClaudeApp.say(ctx, m) }
                    Thread.sleep(300)
                }
            }.also { it.isDaemon = true }.start()
        }
        finish()
    }
}
