package com.techmallu.jerry

import android.content.Context
import android.content.Intent
import android.net.Uri
import org.json.JSONArray
import java.io.File

/** Naukri + LinkedIn apps: refresh the resume, then apply to beginner cyber security / digital forensic roles.
 *  Label-driven (works on a11y text); stops a job when a form asks something Jerry can't answer, never invents answers. */
object JobHunt {
    private fun svc() = JerryAccessibilityService.instance
    private fun nap(ms: Long) { Vision.pause(ms) }
    private class N(val text: String, val b: IntArray)

    private val NAUKRI = listOf("naukriApp.appModules.login", "com.naukri.app")
    private const val LI = "com.linkedin.android"
    private val INDEED = listOf("com.indeed.android.jobsearch")
    private val APNA = listOf("com.apnatime", "com.apna.app")
    const val RESUME_NAME = "Sai_Jyothish_Resume.pdf"

    private fun nodes(): Pair<String, List<N>>? {
        val sn = try { svc()?.snapshot() } catch (_: Exception) { null } ?: return null
        val a = try { JSONArray(sn.json) } catch (_: Exception) { return null }
        val out = ArrayList<N>()
        for (i in 0 until a.length()) {
            val o = a.getJSONObject(i); val b = o.optJSONArray("b") ?: continue
            val t = listOf(o.optString("t"), o.optString("d")).filter { it.isNotBlank() }.joinToString(" | ")
            if (t.isNotEmpty()) out.add(N(t, intArrayOf(b.getInt(0), b.getInt(1), b.getInt(2), b.getInt(3))))
        }
        return sn.pkg to out
    }
    private fun tap(n: N) { Vision.tapChecked((n.b[0] + n.b[2]) / 2, (n.b[1] + n.b[3]) / 2, 90) }
    private fun find(ns: List<N>, rx: String, exact: Boolean = false): N? {
        val r = Regex(if (exact) "^(?:$rx)$" else rx, RegexOption.IGNORE_CASE)
        return ns.firstOrNull { n -> n.text.split(" | ").any { r.containsMatchIn(it.trim()) } }
    }
    private fun cur(): List<N> = nodes()?.second ?: emptyList()
    private var ctxRef: Context? = null
    private fun clickRx(rx: String, exact: Boolean = true, wait: Long = 0): Boolean {
        val end = System.currentTimeMillis() + wait
        do {
            find(cur(), rx, exact)?.let { n -> ctxRef?.let { Vision.remember(it, rx, n.b) }; tap(n); return true }
            if (wait > 0) nap(500)
        } while (System.currentTimeMillis() < end)
        // not found by text: look for the picture of a button tapped before
        ctxRef?.let { c -> Vision.find(c, rx)?.let { b -> Vision.tapChecked((b[0] + b[2]) / 2, (b[1] + b[3]) / 2); return true } }
        return false
    }

    private fun appPkg(ctx: Context, pkgs: List<String>, labelPart: String): String? {
        val pm = ctx.packageManager
        for (p in pkgs) if (try { pm.getLaunchIntentForPackage(p) != null } catch (_: Exception) { false }) return p
        return try { pm.getInstalledApplications(0).firstOrNull { pm.getApplicationLabel(it).toString().contains(labelPart, true) && pm.getLaunchIntentForPackage(it.packageName) != null }?.packageName } catch (_: Exception) { null }
    }

    private fun openUrl(ctx: Context, pkg: String, url: String) {
        ctx.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)).setPackage(pkg).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP))
    }
    private fun launch(ctx: Context, pkg: String) {
        ctx.packageManager.getLaunchIntentForPackage(pkg)?.let { ctx.startActivity(it.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }
    }

    /** Put the resume where the file picker can find it: Download/Sai_Jyothish_Resume.pdf. */
    fun stageResume(ctx: Context): Boolean = try {
        val tmp = File(ctx.cacheDir, RESUME_NAME)
        val mine = ResumeChoice.chosen(ctx)
        if (mine != null) mine.copyTo(tmp, true)
        else ctx.assets.open("resume.pdf").use { i -> tmp.outputStream().use { o -> i.copyTo(o) } }
        val r = Priv.su("cp '${tmp.absolutePath}' '/sdcard/Download/$RESUME_NAME' && chmod 666 '/sdcard/Download/$RESUME_NAME'")
        if (r != null && r.first == 0) true else {
            val dl = android.os.Environment.getExternalStoragePublicDirectory(android.os.Environment.DIRECTORY_DOWNLOADS)
            tmp.copyTo(File(dl, RESUME_NAME), true); true
        }
    } catch (_: Throwable) { false }

    // ------------------------------------------------------------ resume refresh
    private fun pickFromPicker(): Boolean {
        nap(1500)
        val end = System.currentTimeMillis() + 15_000
        while (System.currentTimeMillis() < end) {
            val ns = cur()
            find(ns, "Sai_Jyothish_Resume", false)?.let { tap(it); nap(1500); return true }
            if (find(ns, "Downloads?", true) != null && find(ns, "Sai_Jyothish_Resume", false) == null) clickRx("Downloads?", true)
            else if (find(ns, "Show roots|Open from|Browse", false) != null) clickRx("Show roots|Open from", false)
            nap(700)
        }
        return false
    }

    private fun naukriUpdate(ctx: Context, pkg: String): Boolean {
        launch(ctx, pkg); nap(4000)
        if (!clickRx("Profile|View profile|Me|My Naukri", true, 8000)) return false
        nap(2000)
        var found = clickRx("Update resume|Update Resume|Upload resume|Upload Resume", false, 3000)
        if (!found) { repeat(4) { if (!found) { svc()?.swipe("down"); nap(700); found = clickRx("Update resume|Upload resume", false) } } }
        if (!found) return false
        nap(1500)
        clickRx("Choose file|Browse|Upload from device|Select file|Files", false, 3000)
        if (!pickFromPicker()) return false
        nap(2500)
        clickRx("Save|Upload|Update|Done|Ok|Got it", true, 3000)
        nap(3000)
        // confirmed only when the app says so; otherwise the caller asks you to choose a resume
        var seen = false
        repeat(4) { if (!seen) { seen = find(cur(), "uploaded|updated successfully|successfully updated|Updated today|Last updated|Resume updated", false) != null; if (!seen) nap(900) } }
        return seen
    }

    private fun linkedinUpdate(ctx: Context): Boolean = true     // LinkedIn keeps the resume in Easy Apply; it is chosen at apply time (below).

    // ------------------------------------------------------------ apply loops
    private val BAD = Regex("applied|viewed|promoted|sponsor", RegexOption.IGNORE_CASE)

    private fun naukriApply(ctx: Context, pkg: String, kw: String, max: Int): Int {
        openUrl(ctx, pkg, "https://www.naukri.com/" + kw.trim().replace(Regex("[^a-zA-Z0-9]+"), "-").lowercase() + "-jobs?experience=0")
        nap(6000)
        val seen = HashSet<String>(); var applied = 0; var scrolls = 0
        while (applied < max && scrolls < 14) {
            val ns = cur()
            val card = ns.firstOrNull { n -> n.text.length in 12..160 && n.b[1] > 350 && n.b[3] - n.b[1] > 90 && !BAD.containsMatchIn(n.text) && seen.add(n.text) &&
                Regex("analyst|forensic|security|soc|cyber|intern|trainee|associate", RegexOption.IGNORE_CASE).containsMatchIn(n.text) }
            if (card == null) { svc()?.swipe("down"); nap(900); scrolls++; continue }
            tap(card); nap(3000)
            if (clickRx("Apply|Easy Apply|Apply now|Quick Apply", true, 4000)) {
                nap(2500)
                repeat(4) {
                    val c = cur()
                    if (find(c, "Applied|Application sent|applied successfully|Successfully applied", false) != null) { applied++; JobLog.add(ctx, "Naukri", card.text); return@repeat }
                    clickRx("Submit|Continue|Next|Apply", true)
                    nap(1800)
                }
            }
            svc()?.back(); nap(1200)
            if (nodes()?.first?.let { it !in NAUKRI && !it.startsWith("naukri") } == true) { launch(ctx, pkg); nap(2000) }
        }
        return applied
    }

    private fun linkedinApply(ctx: Context, kw: String, max: Int): Int {
        openUrl(ctx, LI, "https://www.linkedin.com/jobs/search/?keywords=" + Uri.encode(kw) + "&location=India&f_TPR=r604800&f_E=1%2C2&f_AL=true")
        nap(7000)
        val seen = HashSet<String>(); var applied = 0; var scrolls = 0
        while (applied < max && scrolls < 14) {
            val ns = cur()
            val card = ns.firstOrNull { n -> n.text.length in 12..220 && n.b[1] > 350 && n.b[3] - n.b[1] > 90 && !BAD.containsMatchIn(n.text) && seen.add(n.text) &&
                Regex("analyst|forensic|security|soc|cyber|intern|trainee|associate", RegexOption.IGNORE_CASE).containsMatchIn(n.text) }
            if (card == null) { svc()?.swipe("down"); nap(900); scrolls++; continue }
            tap(card); nap(3500)
            if (clickRx("Easy Apply|Easy apply", false, 4000)) {
                nap(2500)
                var done = false; var guard = 0
                while (!done && guard++ < 9) {
                    val c = cur()
                    if (find(c, "Application sent|Your application was sent", false) != null) { applied++; JobLog.add(ctx, "LinkedIn", card.text); done = true; break }
                    if (find(c, "Please enter|Enter a valid|required|Make a selection", false) != null) {          // a question Jerry cannot answer
                        svc()?.back(); nap(800); clickRx("Discard", true, 2000); break
                    }
                    if (find(c, "Upload resume|Upload a resume|Choose resume", false) != null && find(c, "Sai_Jyothish_Resume", false) == null) {
                        if (clickRx("Upload resume|Upload a resume|Choose resume", false)) { pickFromPicker(); nap(1500) }
                    }
                    when {
                        clickRx("Submit application", false) -> nap(2500)
                        clickRx("Review", true) -> nap(1500)
                        clickRx("Next|Continue", true) -> nap(1500)
                        else -> { nap(1200) }
                    }
                }
                clickRx("Done|Dismiss|Not now", true, 1500)
            }
            svc()?.back(); nap(1200)
            if (nodes()?.first != LI) { openUrl(ctx, LI, "https://www.linkedin.com/jobs/"); nap(2500) }
        }
        return applied
    }

    /**
     * Indeed and Apna: search inside the app, open each matching beginner job and press its apply button.
     * Both ask their own questions in some jobs; Jerry presses Continue through plain steps and backs out of a question it cannot answer.
     */
    private fun portalApply(ctx: Context, pkg: String, name: String, kw: String, max: Int): Int {
        if (name == "Indeed") openUrl(ctx, pkg, "https://in.indeed.com/jobs?q=" + Uri.encode(kw) + "&fromage=7&explvl=entry_level")
        else {
            launch(ctx, pkg); nap(4500)
            if (clickRx("Search|Search jobs|Search for jobs|Find jobs", false, 4000)) {
                nap(900); svc()?.typeText(kw, true); nap(500); svc()?.imeEnter()
            }
        }
        nap(6500)
        val seen = HashSet<String>(); var applied = 0; var scrolls = 0
        while (applied < max && scrolls < 14) {
            val ns = cur()
            val card = ns.firstOrNull { n -> n.text.length in 12..220 && n.b[1] > 350 && n.b[3] - n.b[1] > 90 && !BAD.containsMatchIn(n.text) && seen.add(n.text) &&
                Regex("analyst|forensic|security|soc|cyber|intern|trainee|associate", RegexOption.IGNORE_CASE).containsMatchIn(n.text) }
            if (card == null) { svc()?.swipe("down"); nap(900); scrolls++; continue }
            tap(card); nap(3200)
            if (clickRx("Apply now|Easily apply|Easy apply|Apply|Quick apply|Apply for this job", false, 4000)) {
                nap(2200)
                var guard = 0
                while (guard++ < 9) {
                    val c = cur()
                    if (find(c, "Application submitted|application has been submitted|Applied successfully|Successfully applied|Application sent|You have applied", false) != null) { applied++; JobLog.add(ctx, name, card.text); break }
                    if (find(c, "Please enter|Enter a valid|required|Make a selection|Answer|Select an option", false) != null) {   // a question Jerry cannot answer
                        svc()?.back(); nap(800); clickRx("Discard|Leave|Exit", true, 1500); break
                    }
                    if (find(c, "Upload resume|Upload a resume|Upload CV|Choose resume|Choose a file", false) != null) {
                        if (clickRx("Upload resume|Upload a resume|Upload CV|Choose resume|Choose a file", false)) { pickFromPicker(); nap(1500) }
                    }
                    when {
                        clickRx("Submit your application|Submit application|Submit", false) -> nap(2500)
                        clickRx("Continue|Next|Review", true) -> nap(1500)
                        else -> nap(1200)
                    }
                }
                clickRx("Done|Dismiss|Not now|Close", true, 1200)
            }
            svc()?.back(); nap(1200)
            if (nodes()?.first != pkg) { launch(ctx, pkg); nap(2500) }
        }
        return applied
    }

    /** site: naukri | linkedin | indeed | apna | both (= all four).  Returns (ok, spoken summary). */
    fun run(ctx: Context, site: String, apply: Boolean, interactive: Boolean = true): Pair<Boolean, String> {
        if (svc() == null) return false to "Turn on Jerry's accessibility service first."
        ctxRef = ctx
        val per = Prefs.str(ctx, "jobhunt_max", "8").toIntOrNull()?.coerceIn(1, 25) ?: 8
        val kws = listOf("digital forensics", "cyber security fresher", "soc analyst fresher", "cyber forensic")
        val parts = ArrayList<String>()
        if (site == "naukri" || site == "both") {
            val p = appPkg(ctx, NAUKRI, "naukri")
            if (p == null) parts.add("Naukri isn't installed") else {
                var upd = stageResume(ctx) && naukriUpdate(ctx, p)
                if (!upd && interactive) {                       // not confirmed: ask which resume to upload, then try once more
                    parts.add("the resume update wasn't confirmed, so I asked you to choose one")
                    if (ResumeChoice.ask(ctx)) upd = stageResume(ctx) && naukriUpdate(ctx, p)
                }
                if (upd) parts.add("Naukri resume updated")
                else parts.add("Naukri resume NOT updated" + (if (interactive) "" else " (say 'choose resume' to pick one)"))
                if (apply && !upd) parts.add("I did not apply on Naukri until the resume is updated")
                else if (apply) { var n = 0; for (k in kws) { if (n >= per) break; n += naukriApply(ctx, p, k, per - n) }; parts.add("applied to $n on Naukri") }
            }
        }
        if (site == "linkedin" || site == "both") {
            if (appPkg(ctx, listOf(LI), "linkedin") == null) parts.add("LinkedIn isn't installed") else {
                linkedinUpdate(ctx); stageResume(ctx)
                if (apply) { var n = 0; for (k in kws) { if (n >= per) break; n += linkedinApply(ctx, k, per - n) }; parts.add("applied to $n on LinkedIn") }
            }
        }
        for ((key, pkgs, nm) in listOf(Triple("indeed", INDEED, "Indeed"), Triple("apna", APNA, "Apna"))) {
            if (site != key && site != "both") continue
            val p = appPkg(ctx, pkgs, key)
            if (p == null) { parts.add("$nm isn't installed"); continue }
            stageResume(ctx)
            if (apply) { var n = 0; for (k in kws) { if (n >= per) break; n += portalApply(ctx, p, nm, k, per - n) }; parts.add("applied to $n on $nm") }
            else parts.add("$nm has nothing to update; the resume is chosen when applying")
        }
        val s = parts.joinToString("; ").replaceFirstChar { it.uppercase() } + "."
        Prefs.setStr(ctx, "jobhunt_last", s + " (" + java.text.SimpleDateFormat("d MMM, h:mm a", java.util.Locale.US).format(java.util.Date()) + ")")
        return true to s
    }
}

/** Every day around 9 am: refresh the resume and apply, if the phone is awake. */
class JobHuntWorker(ctx: Context, p: androidx.work.WorkerParameters) : androidx.work.Worker(ctx, p) {
    override fun doWork(): Result {
        val c = applicationContext
        if (!Prefs.flag(c, "jobhunt_daily", false)) return Result.success()
        val pm = c.getSystemService(Context.POWER_SERVICE) as android.os.PowerManager
        if (!pm.isInteractive) return Result.retry()
        val (_, say) = try { JobHunt.run(c, "both", true, false) } catch (_: Throwable) { false to "Job hunt failed." }
        Notice.show(c, say)
        return Result.success()
    }
}

object JobHuntScheduler {
    fun apply(ctx: Context) {
        val wm = androidx.work.WorkManager.getInstance(ctx)
        if (!Prefs.flag(ctx, "jobhunt_daily", false)) { wm.cancelUniqueWork("jerry_jobhunt"); return }
        val now = java.util.Calendar.getInstance()
        val at = (now.clone() as java.util.Calendar).apply { set(java.util.Calendar.HOUR_OF_DAY, 9); set(java.util.Calendar.MINUTE, 0); set(java.util.Calendar.SECOND, 0); if (before(now)) add(java.util.Calendar.DAY_OF_YEAR, 1) }
        val req = androidx.work.PeriodicWorkRequestBuilder<JobHuntWorker>(24, java.util.concurrent.TimeUnit.HOURS)
            .setInitialDelay(at.timeInMillis - now.timeInMillis, java.util.concurrent.TimeUnit.MILLISECONDS).build()
        wm.enqueueUniquePeriodicWork("jerry_jobhunt", androidx.work.ExistingPeriodicWorkPolicy.UPDATE, req)
    }
}
