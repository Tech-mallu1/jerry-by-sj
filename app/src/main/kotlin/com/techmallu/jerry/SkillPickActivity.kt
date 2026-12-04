package com.techmallu.jerry

import android.app.Activity
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.os.Environment
import android.provider.MediaStore
import java.io.File

/** Invisible activity: opens the file picker so a skill card (.json) can be imported by voice ("import skill card"). */
class SkillPickActivity : Activity() {
    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        val i = Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*")
        try { startActivityForResult(i, 9) } catch (_: Throwable) { finish() }
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(req: Int, res: Int, data: Intent?) {
        super.onActivityResult(req, res, data)
        val uri = data?.data
        if (res == RESULT_OK && uri != null) {
            val ctx = applicationContext
            Thread {
                val text = try { ctx.contentResolver.openInputStream(uri)?.use { it.readBytes().toString(Charsets.UTF_8) } ?: "" } catch (_: Throwable) { "" }
                val say = if (text.isBlank()) "I couldn't read that file." else Brain.skillImport(text)
                ClaudeApp.say(ctx, say)
            }.also { it.isDaemon = true }.start()
        }
        finish()
    }

    companion object {
        /** Writes the card into the phone's Downloads folder. */
        fun saveToDownloads(ctx: Context, name: String, json: String): Boolean {
            if (json.isBlank()) return false
            return try {
                if (Build.VERSION.SDK_INT >= 29) {
                    val v = ContentValues().apply {
                        put(MediaStore.Downloads.DISPLAY_NAME, "jerry-skill-$name")
                        put(MediaStore.Downloads.MIME_TYPE, "application/json")
                        put(MediaStore.Downloads.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS)
                    }
                    val u = ctx.contentResolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, v) ?: return false
                    ctx.contentResolver.openOutputStream(u)?.use { it.write(json.toByteArray()) }
                    true
                } else {
                    val dir = ctx.getExternalFilesDir(null) ?: return false
                    File(dir, "jerry-skill-$name").writeText(json); true
                }
            } catch (_: Throwable) { false }
        }
    }
}
