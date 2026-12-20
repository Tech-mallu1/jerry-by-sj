package com.techmallu.jerry

import android.content.ContentValues
import android.content.Context
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.Worker
import androidx.work.WorkerParameters
import androidx.work.ExistingPeriodicWorkPolicy
import java.io.ByteArrayOutputStream
import java.io.File
import java.text.SimpleDateFormat
import java.util.Calendar
import java.util.Date
import java.util.Locale
import java.util.concurrent.TimeUnit
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

/**
 * Dated copy of Jerry's cards: My learning (brain_memory.json), taught spots / flowcharts / astrology profiles (teach.json and
 * the other .json files), the resume, the chosen resume file, drawn examples and the library.
 * Saved as Documents/Jerry cards/jerry-cards-YYYY-MM-DD.zip, one per day, newest 30 kept. Works without root.
 */
object CardBackup {
    const val FOLDER = "Jerry cards"
    private const val KEEP = 30

    private fun zipBytes(ctx: Context): ByteArray {
        val bos = ByteArrayOutputStream()
        ZipOutputStream(bos).use { z ->
            fun add(name: String, f: File) {
                if (!f.isFile || f.length() == 0L) return
                z.putNextEntry(ZipEntry(name)); f.inputStream().use { it.copyTo(z) }; z.closeEntry()
            }
            val root = ctx.filesDir
            root.listFiles()?.forEach { f ->
                if (f.isFile && (f.name.endsWith(".json") || f.name.endsWith(".jsonl") || f.name == "chosen_resume" || f.name == "library.db")) add(f.name, f)
            }
            File(root, "teach").walkTopDown().filter { it.isFile }.forEach { add("teach/" + it.relativeTo(File(root, "teach")).path, it) }
        }
        return bos.toByteArray()
    }

    /** Writes today's backup. Returns the file name or null. */
    fun run(ctx: Context): String? {
        return try {
            val name = "jerry-cards-" + SimpleDateFormat("yyyy-MM-dd", Locale.US).format(Date()) + ".zip"
            val data = zipBytes(ctx)
            if (Build.VERSION.SDK_INT >= 29) {
                val res = ctx.contentResolver
                val rel = Environment.DIRECTORY_DOCUMENTS + "/" + FOLDER
                val uri = MediaStore.Files.getContentUri("external")
                // replace an earlier copy from today
                res.delete(uri, "${MediaStore.MediaColumns.DISPLAY_NAME}=? AND ${MediaStore.MediaColumns.RELATIVE_PATH} LIKE ?", arrayOf(name, "$rel%"))
                val v = ContentValues().apply {
                    put(MediaStore.MediaColumns.DISPLAY_NAME, name)
                    put(MediaStore.MediaColumns.MIME_TYPE, "application/zip")
                    put(MediaStore.MediaColumns.RELATIVE_PATH, rel)
                }
                val u = res.insert(uri, v) ?: return null
                res.openOutputStream(u)?.use { it.write(data) } ?: return null
                prune(ctx)
            } else {
                val dir = File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOCUMENTS), FOLDER).apply { mkdirs() }
                File(dir, name).writeBytes(data)
            }
            name
        } catch (_: Throwable) { null }
    }

    /** Keep the newest KEEP backups (names sort by date). */
    private fun prune(ctx: Context) {
        try {
            val res = ctx.contentResolver
            val uri = MediaStore.Files.getContentUri("external")
            val rel = Environment.DIRECTORY_DOCUMENTS + "/" + FOLDER
            val rows = ArrayList<Pair<String, Long>>()
            res.query(uri, arrayOf(MediaStore.MediaColumns._ID, MediaStore.MediaColumns.DISPLAY_NAME),
                "${MediaStore.MediaColumns.RELATIVE_PATH} LIKE ? AND ${MediaStore.MediaColumns.DISPLAY_NAME} LIKE 'jerry-cards-%'", arrayOf("$rel%"), null)?.use { c ->
                while (c.moveToNext()) rows.add(c.getString(1) to c.getLong(0))
            }
            rows.sortedByDescending { it.first }.drop(KEEP).forEach { res.delete(android.content.ContentUris.withAppendedId(uri, it.second), null, null) }
        } catch (_: Throwable) {}
    }
}

class CardBackupWorker(ctx: Context, p: WorkerParameters) : Worker(ctx, p) {
    override fun doWork(): Result {
        if (!Prefs.flag(applicationContext, "cards_backup", true)) return Result.success()
        CardBackup.run(applicationContext)
        return Result.success()
    }
}

object CardBackupScheduler {
    fun apply(ctx: Context) {
        val wm = WorkManager.getInstance(ctx)
        if (!Prefs.flag(ctx, "cards_backup", true)) { wm.cancelUniqueWork("jerry_cards_backup"); return }
        val now = Calendar.getInstance()
        val at = (now.clone() as Calendar).apply { set(Calendar.HOUR_OF_DAY, 4); set(Calendar.MINUTE, 0); set(Calendar.SECOND, 0); if (before(now)) add(Calendar.DAY_OF_YEAR, 1) }
        val req = PeriodicWorkRequestBuilder<CardBackupWorker>(24, TimeUnit.HOURS)
            .setInitialDelay(at.timeInMillis - now.timeInMillis, TimeUnit.MILLISECONDS).build()
        wm.enqueueUniquePeriodicWork("jerry_cards_backup", ExistingPeriodicWorkPolicy.UPDATE, req)
    }
}
