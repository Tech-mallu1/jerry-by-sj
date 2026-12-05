package com.techmallu.jerry

import android.content.ContentValues
import android.content.Context
import android.graphics.Paint
import android.graphics.Typeface
import android.graphics.pdf.PdfDocument
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import android.text.Layout
import android.text.StaticLayout
import android.text.TextPaint
import android.util.Xml
import org.json.JSONArray
import org.json.JSONObject
import org.xmlpull.v1.XmlPullParser
import java.io.File
import java.net.HttpURLConnection
import java.net.URL

/** Resume file (JSON in the app's private storage) and its PDF export. Edited by voice. */
object ResumeManager {
    private fun file(ctx: Context) = File(ctx.filesDir, "resume.json")

    private fun seed(): JSONObject = JSONObject().apply {
        put("name", "Sai Jyothish M S")
        put("title", "Digital Forensic Analyst | Cyber Forensics (M.Sc.)")
        put("email", "sai1punartham@gmail.com")
        put("phone", "+91 8317465687")
        put("location", "Trivandrum, Kerala, India")
        put("summary", "M.Sc. Forensic Science (Cyber Forensics) postgraduate with hands-on mobile, computer and CCTV evidence extraction at SysTools Pvt. Ltd. Strong in chain of custody, evidence documentation and technical report writing. English, Hindi, Malayalam, Tamil.")
        put("skills", JSONArray(listOf("Digital Evidence Analysis & Preservation", "Chain of Custody", "Technical Report Writing", "FTK Imager", "Cellebrite UFED 4PC & Physical Analyzer",
            "MOBILedit Forensic Express", "Magnet AXIOM", "X-Ways (carving)", "DVR Examiner (CCTV)", "Nmap & Linux basics", "MS Office")))
        put("experience", JSONArray(listOf("Junior Digital Forensic Examiner Intern, SysTools Pvt. Ltd.: evidence extraction from Android, iOS, Windows and CCTV using FTK Imager, X-Ways, Cellebrite and Axiom")))
        put("education", JSONArray(listOf(
            "M.Sc. Forensic Science (Cyber Forensics), National Forensic Sciences University (2023-2025), CGPA 8.5",
            "B.Sc. Forensic Science, Adikavi Nannaya University (2020-2023), CGPA 7.7")))
    }

    @Synchronized fun load(ctx: Context): JSONObject {
        val f = file(ctx)
        if (!f.exists()) f.writeText(seed().toString(2))
        return try { JSONObject(f.readText()) } catch (_: Exception) { seed().also { f.writeText(it.toString(2)) } }
    }

    @Synchronized private fun save(ctx: Context, j: JSONObject) { file(ctx).writeText(j.toString(2)) }
    fun update(ctx: Context, j: JSONObject) = save(ctx, j)

    private fun list(j: JSONObject, key: String): MutableList<String> {
        val a = j.optJSONArray(key) ?: JSONArray()
        return MutableList(a.length()) { a.getString(it) }
    }

    fun addSkill(ctx: Context, skill: String): String {
        val j = load(ctx); val s = list(j, "skills")
        if (s.any { it.equals(skill, true) }) return "$skill is already in your skills."
        s.add(skill); j.put("skills", JSONArray(s)); save(ctx, j)
        return "Added $skill to your resume skills."
    }

    fun removeSkill(ctx: Context, skill: String): String {
        val j = load(ctx); val s = list(j, "skills")
        val hit = s.firstOrNull { it.equals(skill, true) } ?: s.firstOrNull { it.contains(skill, true) }
            ?: return "I couldn't find $skill in your skills."
        s.remove(hit); j.put("skills", JSONArray(s)); save(ctx, j)
        return "Removed $hit from your skills."
    }

    fun setSummary(ctx: Context, v: String): String { val j = load(ctx); j.put("summary", v); save(ctx, j); return "Updated your resume summary." }
    fun setTitle(ctx: Context, v: String): String { val j = load(ctx); j.put("title", v); save(ctx, j); return "Your resume title is now $v." }

    fun read(ctx: Context): String {
        val j = load(ctx)
        return "${j.optString("title")}. ${j.optString("summary")} Skills: ${list(j, "skills").joinToString(", ")}."
    }

    /** Writes a PDF (several pages if needed) to Downloads and returns a sentence for the user. */
    fun exportPdf(ctx: Context): String? {
        val j = load(ctx)
        val pdf = PdfDocument()
        val pageW = 595; val pageH = 842; val left = 40f; val width = pageW - 80; val bottom = pageH - 40f
        val title = TextPaint(Paint.ANTI_ALIAS_FLAG).apply { typeface = Typeface.DEFAULT_BOLD; textSize = 20f }
        val head = TextPaint(Paint.ANTI_ALIAS_FLAG).apply { typeface = Typeface.DEFAULT_BOLD; textSize = 12f }
        val body = TextPaint(Paint.ANTI_ALIAS_FLAG).apply { textSize = 10.5f }
        var pageNo = 1
        var page = pdf.startPage(PdfDocument.PageInfo.Builder(pageW, pageH, pageNo).create())
        var y = 48f
        fun block(text: String, paint: TextPaint, indent: Float = 0f, after: Float = 4f) {
            val lay = StaticLayout.Builder.obtain(text, 0, text.length, paint, width - indent.toInt())
                .setAlignment(Layout.Alignment.ALIGN_NORMAL).setLineSpacing(0f, 1.1f).build()
            if (y + lay.height > bottom) {
                pdf.finishPage(page); pageNo++
                page = pdf.startPage(PdfDocument.PageInfo.Builder(pageW, pageH, pageNo).create()); y = 48f
            }
            val c = page.canvas
            c.save(); c.translate(left + indent, y); lay.draw(c); c.restore()
            y += lay.height + after
        }
        fun section(name: String, items: List<String>, bullets: Boolean = true) {
            if (items.isEmpty()) return
            y += 8f
            block(name.uppercase(), head, after = 3f)
            page.canvas.drawLine(left, y - 1f, left + width, y - 1f, Paint().apply { strokeWidth = 0.6f })
            y += 3f
            for (it in items) block(if (bullets) "• $it" else it, body, indent = if (bullets) 6f else 0f)
        }
        block(j.optString("name"), title, after = 2f)
        block(j.optString("title"), head, after = 2f)
        block(listOf(j.optString("email"), j.optString("phone"), j.optString("location")).filter { it.isNotBlank() }.joinToString("  |  "), body)
        section("Professional summary", listOf(j.optString("summary")), bullets = false)
        section("Technical skills", listOf(list(j, "skills").joinToString("  •  ")), bullets = false)
        section("Experience", list(j, "experience"))
        section("Education", list(j, "education"))
        section("Projects and certifications", list(j, "projects"))
        pdf.finishPage(page)
        return try {
            val name = "Resume_${j.optString("name").replace(Regex("[^A-Za-z0-9]+"), "_").trim('_')}.pdf"
            val where: String
            if (Build.VERSION.SDK_INT >= 29) {
                val cv = ContentValues().apply {
                    put(MediaStore.Downloads.DISPLAY_NAME, name)
                    put(MediaStore.Downloads.MIME_TYPE, "application/pdf")
                    put(MediaStore.Downloads.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS)
                }
                val uri = ctx.contentResolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, cv) ?: return null
                ctx.contentResolver.openOutputStream(uri)?.use { pdf.writeTo(it) } ?: return null
                where = "your Downloads folder"
            } else {
                val dir = ctx.getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS) ?: ctx.filesDir
                File(dir, name).outputStream().use { pdf.writeTo(it) }
                where = "the app's Downloads folder"
            }
            "Your resume is saved as $name in $where."
        } catch (_: Exception) { null } finally { pdf.close() }
    }
}

/** Headlines from Google News RSS (no key). Call from a background thread. */
object NewsFetcher {
    private const val BASE = "https://news.google.com/rss"
    private const val LOC = "hl=en-IN&gl=IN&ceid=IN:en"
    private fun url(feed: String) = when (feed) {
        "cyber" -> "$BASE/search?q=cybersecurity+OR+ransomware+OR+vulnerability+when:1d&$LOC"
        "forensics" -> "$BASE/search?q=%22digital+forensics%22+OR+%22cyber+forensics%22+when:7d&$LOC"
        else -> "$BASE/headlines/section/topic/TECHNOLOGY?$LOC"
    }
    private fun label(feed: String) = when (feed) { "cyber" -> "cybersecurity"; "forensics" -> "digital forensics"; else -> "tech" }

    /** (title, link) pairs from a Google News search, newest first. Call off the main thread. */
    fun items(query: String, max: Int = 10): List<Pair<String, String>> = try {
        val u = BASE + "/search?q=" + java.net.URLEncoder.encode(query, "UTF-8") + "&" + LOC
        val conn = URL(u).openConnection() as HttpURLConnection
        conn.connectTimeout = 8000; conn.readTimeout = 8000
        conn.setRequestProperty("User-Agent", "Mozilla/5.0")
        val out = ArrayList<Pair<String, String>>()
        conn.inputStream.use { st ->
            val p = Xml.newPullParser(); p.setInput(st, "UTF-8")
            var inItem = false; var title = ""; var link = ""
            var ev = p.eventType
            while (ev != XmlPullParser.END_DOCUMENT && out.size < max) {
                if (ev == XmlPullParser.START_TAG) {
                    if (p.name == "item") { inItem = true; title = ""; link = "" }
                    else if (inItem && p.name == "title") title = p.nextText().substringBeforeLast(" - ").trim()
                    else if (inItem && p.name == "link") link = p.nextText().trim()
                } else if (ev == XmlPullParser.END_TAG && p.name == "item") { inItem = false; if (title.isNotEmpty()) out.add(Pair(title, link)) }
                ev = p.next()
            }
        }
        conn.disconnect(); out
    } catch (_: Exception) { emptyList() }

    fun brief(feed: String, max: Int = 5): String? = try {
        val conn = URL(url(feed)).openConnection() as HttpURLConnection
        conn.connectTimeout = 6000; conn.readTimeout = 6000
        conn.setRequestProperty("User-Agent", "Mozilla/5.0")
        val heads = ArrayList<String>()
        conn.inputStream.use { st ->
            val p = Xml.newPullParser()
            p.setInput(st, "UTF-8")
            var inItem = false
            var ev = p.eventType
            while (ev != XmlPullParser.END_DOCUMENT && heads.size < max) {
                if (ev == XmlPullParser.START_TAG) {
                    if (p.name == "item") inItem = true
                    else if (inItem && p.name == "title") heads.add(p.nextText().substringBeforeLast(" - ").trim())
                } else if (ev == XmlPullParser.END_TAG && p.name == "item") inItem = false
                ev = p.next()
            }
        }
        conn.disconnect()
        if (heads.isEmpty()) "I found no fresh ${label(feed)} headlines right now."
        else "Top ${label(feed)} headlines. " + heads.mapIndexed { i, t -> "${i + 1}: ${t.trimEnd('.')}." }.joinToString(" ")
    } catch (_: Exception) { null }
}


/** Every 4 hours: look for new Kerala PSC / forensic / cyber vacancy news, keep what is new, and tell you. */
class JobWatchWorker(ctx: android.content.Context, p: androidx.work.WorkerParameters) : androidx.work.Worker(ctx, p) {
    override fun doWork(): Result {
        val c = applicationContext
        if (!Prefs.flag(c, "jobwatch_on", false)) return Result.success()
        val queries = listOf(
            Pair("psc", "\"Kerala PSC\" forensic OR \"scientific officer\" OR cyber notification when:7d"),
            Pair("jobs", "cyber security OR \"digital forensics\" OR SOC analyst fresher jobs Kerala OR Kochi OR Trivandrum OR remote when:2d"),
            Pair("gov", "CERT-In OR CFSL OR NFSU OR C-DAC recruitment cyber forensic when:14d"),
            Pair("forensic", "DFSS OR CFSL OR \"forensic science\" recruitment scientific assistant when:14d"),
            Pair("bank", "RBI OR NABARD OR SEBI \"specialist officer\" IT OR cyber recruitment when:14d"),
            Pair("research", "DRDO OR ISRO OR C-DAC cyber security recruitment when:14d"),
            Pair("parks", "Technopark OR Infopark OR \"Kerala\" SOC analyst OR security analyst openings when:3d"),
            Pair("psclist", "\"Kerala PSC\" \"rank list\" OR \"short list\" OR \"Notification\" cyber OR forensic OR computer when:7d"))
        val arr = org.json.JSONArray()
        for ((src, q) in queries) for ((title, link) in NewsFetcher.items(q, 8))
            arr.put(org.json.JSONObject().put("title", title).put("url", link).put("src", src))
        val fresh = try { org.json.JSONArray(Brain.freshJobs(arr.toString())) } catch (_: Throwable) { org.json.JSONArray() }
        if (fresh.length() > 0) {
            val top = fresh.getJSONObject(0).getString("title")
            val text = "${fresh.length()} new: $top" + if (fresh.length() > 1) " (+${fresh.length() - 1} more)" else ""
            BusWatch.show(c, text)                                   // reuses the high-priority notification
            Prefs.setStr(c, "jobwatch_last", text)
        }
        return Result.success()
    }
}

object JobWatchScheduler {
    fun apply(ctx: android.content.Context) {
        val wm = androidx.work.WorkManager.getInstance(ctx)
        if (Prefs.flag(ctx, "jobwatch_on", false)) {
            val req = androidx.work.PeriodicWorkRequestBuilder<JobWatchWorker>(4, java.util.concurrent.TimeUnit.HOURS)
                .setConstraints(androidx.work.Constraints.Builder().setRequiredNetworkType(androidx.work.NetworkType.CONNECTED).build()).build()
            wm.enqueueUniquePeriodicWork("jerry_jobwatch", androidx.work.ExistingPeriodicWorkPolicy.KEEP, req)
        } else wm.cancelUniqueWork("jerry_jobwatch")
    }
}
