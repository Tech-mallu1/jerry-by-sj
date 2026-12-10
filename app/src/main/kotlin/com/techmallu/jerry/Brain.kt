package com.techmallu.jerry

import android.content.Context
import com.chaquo.python.PyObject
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import org.json.JSONObject

/** Thin bridge to the Python brain (app/src/main/python/brain.py, weather.py). */
object Brain {
    lateinit var app: Context

    @Synchronized
    private fun module(name: String): PyObject {
        if (!Python.isStarted()) Python.start(AndroidPlatform(app))
        return Python.getInstance().getModule(name)
    }

    fun warmUp() {
        module("brain"); module("weather")
    }

    private fun fallback(msg: String) =
        JSONObject().put("type", "say").put("say", msg).put("lang", "en")

    /** The six filters: which modes are switched on. Called at start and whenever a mode switch changes. */
    fun setModes(c: android.content.Context) {
        val j = JSONObject().put("google_ai", Prefs.flag(c, Prefs.AI_ON, true)).put("navigation", Prefs.flag(c, Prefs.MODE_NAV, true))
            .put("air_hand", Prefs.flag(c, Prefs.MEDIA_AIR, true)).put("job_hunt", Prefs.flag(c, Prefs.MODE_JOB, true))
            .put("learning", Prefs.flag(c, Prefs.MODE_LEARN, true)).put("automation", Prefs.flag(c, Prefs.MODE_AUTO, true))
        try { module("brain").callAttr("set_modes", j.toString()) } catch (_: Throwable) {}
    }

    fun earlyOk(text: String): Boolean = try { module("brain").callAttr("early_ok", text).toBoolean() } catch (_: Throwable) { false }

    fun syncBundle(): String = try { module("sync").callAttr("bundle_json").toString() } catch (_: Throwable) { "{}" }
    fun syncApply(json: String) { try { module("sync").callAttr("merge_json", json) } catch (_: Throwable) {} }

    fun reset() { module("brain").callAttr("reset_all") }

    fun configure(auto: Boolean, name: String = "Sai", store: String = "", proMail: Boolean = true, human: Boolean = true,
                  ai: Boolean = false, lib: String = "") {
        module("brain").callAttr("configure", JSONObject().put("auto", auto).put("confirm_screen", !auto).put("name", name)
            .put("store", store).put("pro_mail", proMail).put("human", human).put("ai", ai).put("lib", lib).toString())
    }

    // ---- Google AI Mode (the screen work is in GoogleAi.kt) and the echo filter
    fun aiModeExtract(nodes: String, question: String, screenH: Int): String = try { module("brain").callAttr("aimode_extract", nodes, question, screenH).toString() } catch (_: Throwable) { "[]" }
    fun aiModeMerge(acc: String, lines: String): String = try { module("brain").callAttr("aimode_merge", acc, lines).toString() } catch (_: Throwable) { "{\"acc\":[],\"new\":0}" }
    fun aiModePage(page: String, question: String): String = module("brain").callAttr("aimode_page", page, question).toString()
    fun aiModePrompt(question: String, turns: String): String = try { module("brain").callAttr("aimode_prompt", question, turns).toString() } catch (_: Throwable) { question }
    fun qaList(): String = try { module("brain").callAttr("qa_list", 40).toString() } catch (_: Throwable) { "[]" }
    fun aiModeFinish(question: String, lines: String): String = module("brain").callAttr("aimode_finish", question, lines).toString()
    fun echoSaid(text: String) { try { module("brain").callAttr("echo_said", text) } catch (_: Throwable) {} }
    fun echoStrip(heard: String): String = try { module("brain").callAttr("echo_strip", heard).toString() } catch (_: Throwable) { heard }

    // ---- screen hash, state diff, pop-up blockers, skill cards
    fun screenHash(snap: String, pkg: String): String = try { module("brain").callAttr("screen_hash", snap, pkg).toString() } catch (_: Throwable) { "" }
    fun screenDiff(a: String, b: String): Double = try { module("brain").callAttr("screen_diff", a, b).toDouble() } catch (_: Throwable) { 100.0 }
    fun screenBlocker(snap: String, pkg: String, expected: String, labels: String): String =
        try { module("brain").callAttr("screen_blocker", snap, pkg, expected, labels).toString() } catch (_: Throwable) { "" }
    fun captchaFrom(lines: String): String = try { module("brain").callAttr("captcha_from", lines).toString() } catch (_: Throwable) { "" }
    fun analyzeReport(lines: String, keyword: String): String = try { module("brain").callAttr("analyze_report", lines, keyword).toString() } catch (_: Throwable) { "I read the page but could not summarise it." }
    fun typingActive(): Boolean = try { module("brain").callAttr("typing_active").toBoolean() } catch (_: Throwable) { false }
    fun typingIdle(): String = try { module("brain").callAttr("typing_idle").toString() } catch (_: Throwable) { "" }
    fun chartLists(): String = try { module("brain").callAttr("chart_lists").toString() } catch (_: Throwable) { "{}" }
    fun chartSave(name: String, blocks: String): String = try { module("brain").callAttr("chart_save", name, blocks).toString() } catch (e: Throwable) { "I couldn't save that." }
    fun chartDelete(name: String): String = try { module("brain").callAttr("chart_delete", name).toString() } catch (e: Throwable) { "I couldn't delete that." }
    fun skillExport(name: String): String = try { module("brain").callAttr("skill_export", name).toString() } catch (_: Throwable) { "" }
    fun skillImport(text: String): String = try { module("brain").callAttr("skill_import", text).toString() } catch (e: Throwable) { "I couldn't add that skill card." }

    // ---- library (dictionaries, books) and the Gmail address scan: slow, run on a thread
    fun libDownload(key: String): String = try { module("brain").callAttr("lib_download", key).toString() } catch (e: Throwable) { "That download failed: " + (e.message ?: "") }
    fun pscScan(nodesJson: String): String = try { module("brain").callAttr("psc_scan", nodesJson).toString() } catch (_: Throwable) { "{\"kind\":\"unknown\"}" }
    fun pscFinish(resultsJson: String): String = try { module("brain").callAttr("psc_finish", resultsJson, "en").toString() } catch (_: Throwable) { "I finished, but I couldn't make the summary." }
    fun pscNeedCode(on: Boolean) { try { module("brain").callAttr("psc_need_code", on) } catch (_: Throwable) {} }
    fun tgFindNumber(nodesJson: String): String = try { module("brain").callAttr("tg_find_number", nodesJson).toString() } catch (_: Throwable) { "" }
    fun tgReply(nodesJson: String, marker: String): String = try { module("brain").callAttr("tg_reply", nodesJson, marker).toString() } catch (_: Throwable) { "{}" }
    fun tgFinishLookup(number: String, reply: String): String = try { module("brain").callAttr("tg_finish_lookup", number, reply).toString() } catch (_: Throwable) { "I got a reply but couldn't read it." }
    fun tgOptions(nodesJson: String): String = try { module("brain").callAttr("tg_options", nodesJson).toString() } catch (_: Throwable) { "[]" }
    fun tgAsk(optsJson: String): String = try { module("brain").callAttr("tg_ask", optsJson).toString() } catch (_: Throwable) { "Which quality?" }
    fun tgDefault(optsJson: String): Int = try { module("brain").callAttr("tg_default", optsJson).toInt() } catch (_: Throwable) { 0 }
    fun tgClearChoice() { try { module("brain").callAttr("tg_clear_choice") } catch (_: Throwable) {} }
    fun tgKnown(number: String): String = try { module("brain").callAttr("tg_known_say", number).toString() } catch (_: Throwable) { "" }
    fun pscFind(no: String): String = try { module("brain").callAttr("psc_find", no).toString() } catch (_: Throwable) { "{}" }
    fun libStatus(): String = try { module("brain").callAttr("lib_status").toString() } catch (_: Throwable) { "{}" }
    fun libAddFile(name: String, path: String): String = try { module("brain").callAttr("lib_add_file", name, path).toString() } catch (e: Throwable) { "I couldn't add that file." }
    fun gmailScan(user: String, pass: String): String = try { module("brain").callAttr("gmail_scan", user, pass, 0).toString() } catch (e: Throwable) { "The Gmail scan failed: " + (e.message ?: "") }

    // ---- GitHub push / build watch and the Claude app (web calls are in ghpush.py)
    fun ghPush(zip: String, repo: String, branch: String, token: String): String = module("brain").callAttr("gh_push", zip, repo, branch, token).toString()
    fun ghRun(repo: String, token: String, sha: String): String = module("brain").callAttr("gh_run", repo, token, sha).toString()
    fun ghFailure(repo: String, token: String, runId: String, number: String): String = module("brain").callAttr("gh_failure", repo, token, runId, number).toString()
    fun ghUpdateJson(repo: String, branch: String, token: String): String = module("brain").callAttr("gh_update_json", repo, branch, token).toString()
    fun claudeLimitSeconds(nodes: String, secsOfDay: Int): Long = try { module("brain").callAttr("claude_limit_seconds", nodes, secsOfDay).toLong() } catch (_: Throwable) { 0L }
    fun claudeSendBounds(nodes: String): String = try { module("brain").callAttr("claude_send_bounds", nodes).toString() } catch (_: Throwable) { "" }

    /** Tell the brain which app is in front, whether media plays and the battery level (for rules). */
    fun setState(pkg: String, media: Boolean, battery: Int) {
        try { module("brain").callAttr("set_state", pkg, media, battery) } catch (_: Throwable) {}
    }

    // ---- learned skills and the card file (usable from the settings screen, before a session has started)
    private var memReady = false
    private fun mem(): PyObject {
        val m = module("memory")
        if (!memReady) {
            m.callAttr("init", java.io.File(app.filesDir, "brain_memory.json").absolutePath)
            try { module("teach").callAttr("init", java.io.File(app.filesDir, "teach.json").absolutePath) } catch (_: Throwable) {}
            memReady = true
        }
        return m
    }

    fun skillsJson(): String = try { mem().callAttr("skills_json").toString() } catch (e: Throwable) { "[]" }

    /** Returns "" when saved, otherwise the message to show (for example "Give the skill a name."). */
    fun skillSave(json: String, oldName: String = ""): String = try {
        mem().callAttr("skill_save_json", json, oldName).toString().let { if (it == "ok") "" else it }
    } catch (e: Throwable) { "Could not save." }

    fun skillDelete(name: String) { try { mem().callAttr("skill_delete", name) } catch (_: Throwable) {} }

    /** New relevant job / vacancy items out of a JSON list [{"title","url","src"}]; remembers what it has seen. */
    fun freshJobs(json: String): String = try { mem(); module("skills100").callAttr("fresh_json", json).toString() } catch (e: Throwable) { "[]" }

    fun shopScreen(linesJson: String, query: String, site: String): String = module("shop").callAttr("parse_screen_json", linesJson, query, site).toString()
    fun shopSummary(resultsJson: String, query: String): String = module("shop").callAttr("summary_json", resultsJson, query).toString()
    fun phoneHighlight(feature: String): String = module("phones").callAttr("highlight_json", feature).toString()
    fun shopLines(resultsJson: String, sitesJson: String): String = module("shop").callAttr("lines_json", resultsJson, sitesJson).toString()
    fun shopBest(resultsJson: String): String = module("shop").callAttr("best_json", resultsJson).toString()
    fun phoneLink(html: String): String = module("phones").callAttr("first_link", html).toString()
    fun phoneAnswerText(text: String, feature: String, query: String): String = module("phones").callAttr("answer_text", text, feature, query).toString()
    fun phoneAnswer(html: String, feature: String, query: String = ""): String = module("phones").callAttr("answer_json", html, feature, query).toString()

    fun exportCard(): String = try { mem().callAttr("export_card").toString() } catch (e: Throwable) { "" }

    fun importCard(text: String): String = try { mem().callAttr("import_card", text).toString() } catch (e: Throwable) { "Could not load that file." }

    /** A button wasn't found: ask the memory which visible button looks closest ("" if none). */
    fun heal(appKey: String, wantedJson: String, nodesJson: String): String = try {
        module("memory").callAttr("heal_json", appKey, wantedJson, nodesJson).toString()
    } catch (e: Throwable) { "" }

    fun learnAlias(appKey: String, wanted: String, found: String) {
        try { module("memory").callAttr("learn_alias", appKey, wanted, found) } catch (_: Throwable) {}
    }

    fun appKey(pkg: String): String = try {
        module("mind").callAttr("key_for_pkg", pkg).toString().let { if (it == "None") "" else it }
    } catch (e: Throwable) { "" }

    fun setContext(contactsJson: String, appsJson: String) {
        module("brain").callAttr("set_context", contactsJson, appsJson)
    }

    fun handle(text: String): JSONObject = try {
        mem()
        JSONObject(module("brain").callAttr("handle", text).toString()).also { teachRefresh() }
    } catch (e: Exception) {
        fallback("Sorry, something went wrong.")
    }

    // ---- teach mode (taps Jerry is asked to watch) and the alarm summary
    fun teachRefresh() {
        Teach.wants = try { module("teach").callAttr("wants_json").toString() == "1" } catch (_: Throwable) { false }
        if (Teach.wants) TouchWatch.start(app) else if (TouchWatch.active) TouchWatch.stop()
    }
    fun teachEvent(json: String): String = try { mem(); module("teach").callAttr("event", json).toString().also { teachRefresh() } } catch (_: Throwable) { "{}" }
    fun teachScroll(pkg: String, dir: String): String = try { mem(); module("teach").callAttr("scroll_event", pkg, dir).toString() } catch (_: Throwable) { "{}" }
    fun markTap(pkg: String, x: Int, y: Int, sw: Int, sh: Int): String = try { mem(); module("teach").callAttr("mark_tap", pkg, x, y, sw, sh).toString() } catch (_: Throwable) { "Got the spot. Name?" }
    fun teachList(): String = try { mem(); module("teach").callAttr("list_json").toString() } catch (_: Throwable) { "[]" }
    fun teachDelete(kind: String, label: String): Boolean = try { mem(); module("teach").callAttr("delete_item", kind, label).toString() == "1" } catch (_: Throwable) { false }
    fun teachRename(kind: String, label: String, new: String): Boolean = try { mem(); module("teach").callAttr("rename_item", kind, label, new).toString() == "1" } catch (_: Throwable) { false }
    fun teachRemark(label: String): String = try { mem(); module("teach").callAttr("start_remark", label).toString() } catch (_: Throwable) { "" }
    fun teachOverride(set: String = ""): Boolean = try { mem(); module("teach").callAttr("override_json", set).toString() == "1" } catch (_: Throwable) { true }
    fun teachMarks(label: String): String = try { mem(); module("teach").callAttr("marks_json", label).toString() } catch (_: Throwable) { "[]" }
    // ---- looking at a product inside a shopping app
    private fun shopApp(fn: String, vararg args: Any): String = try { module("shopapp").callAttr(fn, *args).toString() } catch (_: Throwable) { "" }
    fun shopAppResult(nodesJson: String, query: String) = shopApp("result_bounds", nodesJson, query)
    fun shopAppAsk(textsJson: String, site: String, query: String, pkg: String) = shopApp("ask", textsJson, site, query, pkg)
    fun shopAppSearch(nodesJson: String) = shopApp("search_bounds", nodesJson)
    fun shopAppPrice(nodesJson: String, query: String, name: String) = shopApp("price_say", nodesJson, query, name)
    fun shopAppListed(nodesJson: String, query: String) = shopApp("price_of", nodesJson, query)
    fun shopAppImage(nodesJson: String) = shopApp("image_bounds", nodesJson)
    fun shopAppSpecs(textsJson: String, name: String) = shopApp("spec_summary", textsJson, name).ifEmpty { "I couldn't read the specifications." }
    fun teachMatch(sampleJson: String, nodesJson: String, pkg: String, force: Boolean = false): String = try { module("teach").callAttr("match_json", sampleJson, nodesJson, pkg, if (force) "1" else "0").toString() } catch (_: Throwable) { "" }
    fun alarmSummary(mineJson: String, nodesJson: String, next: String, lang: String): String = try {
        module("teach").callAttr("alarm_summary", mineJson, nodesJson, next, lang).toString()
    } catch (_: Throwable) { "I couldn't read the alarms." }

    fun handleScreen(op: String, target: String, nodesJson: String, appLabel: String, screenCtx: String = "", pkg: String = ""): JSONObject = try {
        mem()
        JSONObject(module("brain").callAttr("handle_screen", op, target, nodesJson, appLabel, screenCtx, pkg).toString()).also { teachRefresh() }
    } catch (e: Exception) {
        fallback("Sorry, I couldn't read the screen.")
    }

    fun weatherReport(json: String, lang: String): String = try {
        JSONObject(module("weather").callAttr("report", json, lang).toString()).optString("say")
    } catch (e: Exception) {
        "I couldn't get the weather right now."
    }

    fun describeColors(samplesJson: String, lang: String): String = try {
        JSONObject(module("brain").callAttr("describe_colors", samplesJson, lang).toString()).optString("say")
    } catch (e: Exception) {
        if (lang == "ml") "നിറം തിരിച്ചറിയാൻ കഴിഞ്ഞില്ല." else "I couldn't work out the colours."
    }

    fun weatherAlert(json: String, lang: String): JSONObject = try {
        JSONObject(module("weather").callAttr("alert", json, lang).toString())
    } catch (e: Exception) {
        JSONObject().put("kind", "none").put("say", "")
    }
}
