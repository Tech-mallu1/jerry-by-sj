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
        put("title", "Cybersecurity Analyst | Digital Forensics Specialist")
        put("email", "sai1punartham@gmail.com")
        put("phone", "+91 8317465687")
        put("location", "Thiruvananthapuram, Kerala, India")
        put("summary", "M.Sc. Cyber Forensics graduate (NFSU Goa) with hands-on digital forensic examination experience at SysTools Pvt. Ltd., moving into offensive and defensive cybersecurity.")
        put("skills", JSONArray(listOf("Digital & Mobile Forensics", "Kali Linux", "Burp Suite", "Nmap & Wireshark", "SQL Injection & OWASP Top 10", "Python & Kotlin")))
        put("experience", JSONArray(listOf("Junior Digital Forensic Examiner Intern, SysTools Pvt. Ltd. (6 months)")))
        put("education", JSONArray(listOf(
            "M.Sc. Forensic Science (Cyber Forensics), National Forensic Sciences University, Goa (2025)",
            "B.Sc. Forensic Science, Adikavi Nannaya University, Andhra Pradesh")))
    }

    @Synchronized fun load(ctx: Context): JSONObject {
        val f = file(ctx)
        if (!f.exists()) f.writeText(seed().toString(2))
        return try { JSONObject(f.readText()) } catch (_: Exception) { seed().also { f.writeText(it.toString(2)) } }
    }

    @Synchronized private fun save(ctx: Context, j: JSONObject) { file(ctx).writeText(j.toString(2)) }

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
