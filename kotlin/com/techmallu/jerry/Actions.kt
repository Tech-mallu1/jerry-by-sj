package com.techmallu.jerry

import android.Manifest
import android.content.Context
import android.content.Intent
import android.app.NotificationManager
import android.bluetooth.BluetoothAdapter
import android.content.pm.PackageManager
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraManager
import android.media.AudioManager
import android.net.Uri
import android.net.wifi.WifiManager
import android.os.Handler
import android.os.Looper
import android.os.Build
import android.provider.MediaStore
import android.provider.Settings
import android.telephony.PhoneNumberUtils
import android.telephony.TelephonyManager
import androidx.core.content.ContextCompat
import org.json.JSONArray
import org.json.JSONObject
import java.util.Locale

/** Runs an action the user already confirmed. [done] is called once with success/failure. */
object Actions {
    private const val GMAIL = "com.google.android.gm"
    private val WHATSAPP = listOf("com.whatsapp", "com.whatsapp.w4b")
    // Telegram X first (that's the one you use), then the official clients
    private val TELEGRAM = listOf("org.thunderdog.challegram", "org.telegram.messenger", "org.telegram.messenger.web")
    private const val PLAY = "com.android.vending"

    /** A short sentence for the service to speak instead of ok_say (e.g. "Wi-Fi is already on"). */
    @Volatile private var note: String = ""
    fun takeNote(): String { val n = note; note = ""; return n }
    fun setNote(msg: String, lang: String = "en") { note = msg; noteLang = lang }

    private var torchOn = false
    private val ui = Handler(Looper.getMainLooper())
    @Volatile private var noteLang: String = ""
    fun takeNoteLang(): String { val n = noteLang; noteLang = ""; return n }

    private val TILES = mapOf(
        "wifi" to listOf("Wi-Fi", "WiFi", "Wi‑Fi", "WLAN"),
        "bluetooth" to listOf("Bluetooth"),
        "airplane" to listOf("Airplane mode", "Flight mode", "Aeroplane mode", "Airplane"),
        "data" to listOf("Mobile data", "Cellular data", "Data"),
        "hotspot" to listOf("Hotspot", "Mobile hotspot", "Portable hotspot"),
        "location" to listOf("Location", "GPS"),
        "rotation" to listOf("Auto-rotate", "Auto rotate", "Rotation", "Portrait"),
        "battery_saver" to listOf("Battery saver", "Power saving", "Power saver"),
        "nfc" to listOf("NFC"),
        "dark_mode" to listOf("Dark mode", "Dark theme"),
        "dnd" to listOf("Do not disturb", "Don't disturb", "DND", "Silent"),
        "torch" to listOf("Flashlight", "Torch")
    )

    private val SETTINGS_PAGES = mapOf(
        "wifi" to Settings.ACTION_WIFI_SETTINGS,
        "bluetooth" to Settings.ACTION_BLUETOOTH_SETTINGS,
        "location" to Settings.ACTION_LOCATION_SOURCE_SETTINGS,
        "airplane" to Settings.ACTION_AIRPLANE_MODE_SETTINGS,
        "battery_saver" to Settings.ACTION_BATTERY_SAVER_SETTINGS,
        "nfc" to Settings.ACTION_NFC_SETTINGS
    )


    fun run(ctx: Context, a: JSONObject, done: (Boolean) -> Unit) {
        try {
            val kind0 = a.getString("kind")
            if (kind0 != "autoscroll") JerryAccessibilityService.instance?.stopAutoScroll()
            if (kind0 != "highlight") Highlight.hide()
            when (kind0) {
                "email" -> email(ctx, a, done)
                "whatsapp" -> whatsapp(ctx, a, done)
                "telegram" -> telegram(ctx, a, done)
                "call" -> call(ctx, a, done)
                "open_app" -> done(openApp(ctx, a.getString("package")))
                "open_self" -> done(start(ctx, Intent(ctx, MainActivity::class.java)))
                "access_on" -> {
                    // switch Jerry's screen access back on (after the payment pause); without the one-time permission open Android's settings
                    val ok = PaymentPause.enable(ctx)
                    if (!ok) start(ctx, Intent(android.provider.Settings.ACTION_ACCESSIBILITY_SETTINGS))
                    done(ok)
                }
                "scroll_click" -> {
                    val flow = JSONObject().put("pkg", "").put("steps", org.json.JSONArray().put(
                        JSONObject().put("k", "click_text").put("text", a.optString("text")).put("dir", a.optString("dir", "down")).put("max", 14)))
                    Teach.run(ctx, flow) { ok, msg -> note = if (ok) "Tapped ${a.optString("text")}." else msg; noteLang = "en"; done(ok) }
                }
                "flow_step" -> {
                    // one step of "create a flowchart": do it now, then Jerry asks for the next one
                    val flow = JSONObject().put("pkg", "").put("steps", a.optJSONArray("steps") ?: org.json.JSONArray())
                    Teach.run(ctx, flow) { ok, msg -> note = if (ok) a.optString("next_say") else msg + " Say undo to remove it, or say the step again."; noteLang = "en"; done(ok) }
                }
                "zoom_text" -> {
                    val flow = JSONObject().put("pkg", "").put("steps", org.json.JSONArray().put(
                        JSONObject().put("k", "zoom").put("text", a.optString("text"))))
                    Teach.run(ctx, flow) { ok, msg -> note = if (ok) "Zoomed towards ${a.optString("text")}." else msg; noteLang = "en"; done(ok) }
                }
                "insta" -> {
                    // Instagram voice commands: open the app, tap through the steps, then say what happened
                    val flow = JSONObject().put("pkg", "").put("steps", a.optJSONArray("steps") ?: org.json.JSONArray())
                    Teach.run(ctx, flow) { ok, msg -> note = if (ok) (if (msg == "Done." || msg.isBlank()) a.optString("done_say") else msg) else msg; noteLang = "en"; done(ok) }
                }
                "ig_stop" -> { note = if (IgBulk.active) { IgBulk.cancel(); "Stopping the Instagram job." } else "Nothing is running in Instagram."; noteLang = "en"; done(true) }
                "ig_log" -> { note = IgBulk.logText(ctx); noteLang = "en"; done(true) }
                "ig_clear" -> { IgBulk.clearMemory(ctx); note = "Cleared the Instagram log and the list of who was already handled."; noteLang = "en"; done(true) }
                "ig_nonfollow" -> {
                    val (names, why) = IgBulk.nonFollowers(ctx)
                    if (names == null) { note = why; noteLang = "en"; done(true) }
                    else if (names.isEmpty()) { note = "Everyone you follow follows you back."; noteLang = "en"; done(true) }
                    else {
                        val only = org.json.JSONArray(names)
                        val step = JSONObject().put("k", "ig_bulk").put("mode", "unfollow").put("only", only).put("cap", a.optInt("cap", 0)).put("dry", a.optBoolean("dry"))
                        val flow = JSONObject().put("pkg", "").put("steps", org.json.JSONArray().put(step))
                        Teach.run(ctx, flow) { ok, msg -> note = "${names.size} people don't follow you back. $msg"; noteLang = "en"; done(ok) }
                    }
                }
                "job_log" -> { note = JobLog.summary(ctx); noteLang = "en"; done(true) }
                "find_read" -> a11y(done) { svc -> ScreenFind.run(svc, a.optString("text")) { m -> note = m; noteLang = "en"; ui.post { done(true) } } }
                "flow_record" -> {
                    if (a.optString("op") == "stop") { note = FlowRecorder.stop(ctx); noteLang = "en"; done(true) }
                    else {
                        FlowRecorder.start(ctx, a.optString("name"), a.optString("package"), a.optString("label"))
                        if (a.optString("package").isNotBlank()) openApp(ctx, a.optString("package"))
                        note = "Recording. Do the steps yourself, then say save the flowchart."; noteLang = "en"; done(true)
                    }
                }
                "call_notes" -> {
                    val svc = JerryService.instance
                    if (svc == null) done(false) else { note = if (a.optString("op") == "stop") svc.stopNotes() else svc.startNotes(); noteLang = "en"; done(true) }
                }
                "close_app" -> {
                    var pkg = a.optString("package")
                    if (pkg.isBlank()) pkg = JerryAccessibilityService.instance?.foregroundPkg() ?: ""
                    done(closeApp(ctx, pkg))
                }
                "ui_click" -> a11y(done) {
                    if (a.optString("op") in setOf("pause", "play")) MediaGuard.suppress()
                    var ok = it.clickByLabel(a.getString("label"))
                    val rid = a.optString("rid")
                    if (!ok && rid.isNotBlank()) ok = it.clickByLabel("id:$rid")
                    if (!ok && a.optString("op") == "click") {                    // no clickable node: read the screen picture and tap the words
                        Thread { val r = try { ClickText.run(ctx, a.getString("label")) } catch (_: Throwable) { false }; ui.post { done(r) } }.start()
                        return@a11y
                    }
                    val vw = a.optJSONArray("verify")
                    if (ok && vw != null && vw.length() > 0) {
                        // layer 2 check: did the screen change the way this app normally does?
                        val words = (0 until vw.length()).map { k -> vw.getString(k) }
                        ui.postDelayed({
                            if (!it.screenHas(words)) note = tr(a, "I pressed it, but I can't tell if it worked.",
                                "അമർത്തി, പക്ഷേ ശരിയായോ എന്ന് ഉറപ്പില്ല.")
                            done(true)
                        }, 1_000)
                    } else done(ok)
                }
                "scroll" -> a11y(done) { done(it.swipe(a.getString("dir"))) }
                "back" -> a11y(done) { done(it.back()) }
                "home" -> a11y(done) { done(it.home()) }
                "double_tap" -> a11y(done) { done(it.doubleTap()) }
                "reminder" -> {
                    val id = TaskReminders.add(ctx, a.getString("text"), a.getLong("at_ms"), a.optBoolean("ml"), a.optBoolean("abs"), a.optInt("h"), a.optInt("m"))
                    done(id > 0)
                }
                "reminder_cancel" -> {
                    val n = TaskReminders.cancel(ctx, a.optString("query", "*"))
                    note = if (n == 0) "I found no reminder like that." else "Cancelled $n reminder${if (n == 1) "" else "s"}."; noteLang = "en"
                    done(true)
                }
                "reminder_list" -> { note = TaskReminders.describe(ctx); noteLang = "en"; done(true) }
                "tg_lookup" -> { TgBot.lookup(ctx, a.optString("number"), a.optString("source", "number")); done(true) }
                "tg_movie" -> { TgBot.movie(ctx, a.getString("name")); done(true) }
                "tg_choice" -> { TgBot.choose(a.optInt("idx", -2)); done(true) }
                "edge_swipe" -> a11y(done) { done(it.edgeSwipe(a.optString("corner", "right"), a.optBoolean("expanded"))) }
                "global" -> a11y(done) { done(it.globalOp(a.getString("op"))) }
                "type" -> a11y(done) {
                    val ok = it.typeText(a.getString("text"))
                    if (ok && a.optBoolean("send")) ui.postDelayed({ it.sendTyped(done) }, 600) else done(ok)
                }
                "send_typed" -> a11y(done) { it.sendTyped(done) }
                "ime_enter" -> a11y(done) { done(it.imeEnter()) }
                "clear_text" -> a11y(done) { done(it.clearText()) }
                "alarm" -> done(JerryAlarms.add(ctx, a.getInt("hour"), a.getInt("minute"), a.optBoolean("repeat"), a.optString("label")))
                "timer" -> done(JerryAlarms.addTimer(ctx, a.getInt("seconds")))
                "alarm_list" -> alarmList(ctx, a.optString("lang", "en"), done)
                "shop_app" -> ShopApp.run(ctx, a, done)
                "dump_screen" -> a11y(done) { svc ->
                    val snap = try { svc.snapshot() } catch (_: Throwable) { null }
                    if (snap == null) done(false) else {
                        // only nodes that say or do something, compact: enough to see where a button is and what it is called
                        val out = StringBuilder("app=${snap.pkg}\n")
                        try {
                            val arr = org.json.JSONArray(snap.json)
                            for (i in 0 until arr.length()) {
                                val o = arr.getJSONObject(i)
                                if (o.optString("t").isEmpty() && o.optString("d").isEmpty() && o.optString("r").isEmpty() && !o.optBoolean("c") && !o.optBoolean("e")) continue
                                out.append(o.toString()).append('\n')
                            }
                        } catch (_: Throwable) { out.append(snap.json) }
                        val cm = ctx.getSystemService(Context.CLIPBOARD_SERVICE) as android.content.ClipboardManager
                        cm.setPrimaryClip(android.content.ClipData.newPlainText("Jerry screen", out.toString().take(400_000)))
                        note = "I copied what I can see on the screen. Paste it to your developer."; noteLang = "en"
                        done(true)
                    }
                }
                "gh_sync" -> GitHubSync.start(ctx, a.optString("mode", "push")) { m -> note = m; noteLang = "en"; ui.post { done(true) } }
                "claude_type" -> ui.post {
                    ClaudeApp.type(ctx, a.optString("text"), true) { err -> if (err != null) { note = err; noteLang = "en" }; done(err == null) }
                }
                "claude_limit" -> {
                    if (!ClaudeApp.open(ctx)) { note = "I couldn't open the Claude app."; noteLang = "en"; done(false) }
                    else ui.postDelayed({
                        val s = ClaudeApp.checkLimit(ctx, false)
                        note = if (s > 0) "Claude's limit is reached. I'll type continue in ${ClaudeApp.human(s)}." else "I don't see a limit message on Claude's screen."
                        noteLang = "en"; done(true)
                    }, 2500)
                }
                "ai_mode" -> {
                    val q = a.optString("question")
                    val prompt = Brain.aiModePrompt(q, ChatWindow.turnsJson())        // carries the earlier chat as context
                    ChatWindow.question(ctx, q); ChatWindow.thinking(ctx)
                    Thread {
                        val (show, say) = GoogleAi.ask(ctx, q, prompt)
                        note = say; noteLang = if (Regex("[\\u0D00-\\u0D7F]").containsMatchIn(say)) "ml" else "en"
                        ui.post { ChatWindow.answer(ctx, if (show.isNotEmpty()) show else say); done(show.isNotEmpty()) }
                    }.also { it.isDaemon = true }.start()
                }
                "chat_show" -> {
                    ChatWindow.question(ctx, a.optString("question")); ChatWindow.answer(ctx, a.optString("show"))
                    val sp = a.optString("speak"); note = sp; noteLang = if (Regex("[\\u0D00-\\u0D7F]").containsMatchIn(sp)) "ml" else "en"
                    done(true)
                }
                "voice_learn" -> { VoiceLock.enable(ctx, true) { m -> ClaudeApp.say(ctx, m) }; done(true) }
                "voice_lock_on" -> { VoiceLock.enable(ctx, false) { m -> ClaudeApp.say(ctx, m) }; done(true) }
                "voice_lock_off" -> { VoiceLock.setOn(ctx, false); done(true) }
                "voice_forget" -> { VoiceLock.forget(ctx); done(true) }
                "lib_job" -> {
                    note = ""; 
                    LibraryJobs.download(ctx, a.optString("job", "all")) { m -> ClaudeApp.say(ctx, m) }
                    done(true)
                }
                "gmail_job" -> {
                    note = ""
                    LibraryJobs.gmailScan(ctx) { m -> ClaudeApp.say(ctx, m) }
                    done(true)
                }
                "lib_pick" -> {
                    ui.post {
                        try {
                            ctx.startActivity(android.content.Intent(ctx, LibraryPickActivity::class.java).addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK))
                            done(true)
                        } catch (_: Throwable) { done(false) }
                    }
                }
                "chat_close" -> { ChatWindow.close(); done(true) }
                "chat_history" -> { ChatWindow.history(ctx); done(true) }
                "mark" -> a11y(done) { svc ->
                    when (a.optString("op")) {
                        "start" -> MarkOverlay.start(svc)
                        "show" -> MarkOverlay.show(svc, a.optJSONArray("marks") ?: org.json.JSONArray())
                        else -> MarkOverlay.remove()
                    }
                    done(true)
                }
                "teach" -> {
                    val flow = a.optJSONObject("flow")
                    if (flow == null) done(false)
                    else Teach.run(ctx, flow) { ok, msg -> note = msg; noteLang = "en"; done(ok) }
                }
                "alarm_clear" -> done(JerryAlarms.clearAll(ctx))
                "install" -> install(ctx, a, done)
                "web_search" -> webSearch(ctx, a, done)
                "toggle" -> toggle(ctx, a, done)
                "volume" -> done(volume(ctx, a.getString("dir")))
                "micam" -> { AirHandService.stop(ctx); MiCamera.run(ctx, a, done) }     // one app can hold the camera at a time
                "open_url" -> done(start(ctx, Intent(Intent.ACTION_VIEW, Uri.parse(a.getString("url")))))
                "resume" -> {
                    val msg: String? = when (a.getString("op")) {
                        "add_skill" -> ResumeManager.addSkill(ctx, a.getString("value"))
                        "remove_skill" -> ResumeManager.removeSkill(ctx, a.getString("value"))
                        "summary" -> ResumeManager.setSummary(ctx, a.getString("value"))
                        "title" -> ResumeManager.setTitle(ctx, a.getString("value"))
                        "read" -> ResumeManager.read(ctx)
                        "export" -> ResumeManager.exportPdf(ctx)
                        else -> null
                    }
                    if (msg != null) { note = msg; noteLang = "en" }
                    done(msg != null)
                }
                "news" -> {
                    val open = a.optString("open")
                    if (open.isNotBlank()) start(ctx, Intent(Intent.ACTION_VIEW, Uri.parse(open)))
                    Thread {
                        val txt = NewsFetcher.brief(a.optString("feed", "tech"), if (open.isNotBlank()) 3 else 5)
                        ui.post { if (txt != null) { note = txt; noteLang = "en" }; done(txt != null) }
                    }.start()
                }
                "update_check" -> Thread {
                    val m = AutoUpdate.check(ctx)
                    ui.post { note = m; noteLang = "en"; done(true) }
                }.start()
                "update_install" -> Thread {
                    val err = AutoUpdate.installLatest(ctx)
                    ui.post { if (err != null) { note = err; noteLang = "en" }; done(err == null) }
                }.start()
                "priv" -> Thread {
                    val r = Priv.run(ctx, a)
                    ui.post { if (r.second.isNotBlank()) { note = r.second; noteLang = "en" }; done(r.first) }
                }.start()
                "health" -> Thread {
                    val m = Priv.health(ctx)
                    ui.post { note = m; noteLang = "en"; done(true) }
                }.start()
                "save_note" -> {
                    val ok = try {
                        val name = a.getString("name").replace(Regex("[^A-Za-z0-9._-]+"), "_")
                        val cv = android.content.ContentValues().apply {
                            put(MediaStore.Downloads.DISPLAY_NAME, name)
                            put(MediaStore.Downloads.MIME_TYPE, "text/markdown")
                            put(MediaStore.Downloads.RELATIVE_PATH, android.os.Environment.DIRECTORY_DOWNLOADS)
                        }
                        val uri = if (Build.VERSION.SDK_INT >= 29) ctx.contentResolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, cv) else null
                        if (uri != null) ctx.contentResolver.openOutputStream(uri)?.use { it.write(a.getString("text").toByteArray()) }
                        uri != null
                    } catch (_: Throwable) { false }
                    note = if (ok) "Saved to your Downloads folder." else "I couldn't save the file."; noteLang = "en"; done(ok)
                }
                "shop" -> JerryBrowser.start(ctx, JSONObject().put("type", "price").put("query", a.getString("query"))
                    .put("sites", a.getJSONArray("sites")).put("urls", a.getJSONObject("urls"))) { text -> note = text; noteLang = "en"; done(true) }
                "phone_info" -> JerryBrowser.start(ctx, JSONObject().put("type", "phone").put("query", a.getString("query"))
                    .put("feature", a.optString("feature"))) { text -> note = text; noteLang = "en"; done(true) }
                "speedtest" -> Thread { val r = NetSpeed.run(ctx); ui.post { note = r; noteLang = "en"; done(true) } }.start()
                "location" -> Thread { val r = Where.say(ctx); ui.post { note = r; noteLang = "en"; done(true) } }.start()
                "share_loc" -> Thread {
                    val txt = Where.message(ctx)
                    ui.post {
                        if (txt == null) { note = "I couldn't get your location to send."; noteLang = "en"; done(false) }
                        else whatsapp(ctx, JSONObject().put("phone", a.optString("phone")).put("text", txt), done)
                    }
                }.start()
                "job_hunt" -> Thread {
                    val (ok, say) = try { JobHunt.run(ctx, a.optString("site", "both"), a.optBoolean("apply", true)) } catch (e: Throwable) { false to "The job hunt stopped: ${e.message}" }
                    ui.post { note = say; noteLang = "en"; done(ok) }
                }.start()
                "click_text" -> Thread {
                    val r = try { ClickText.run(ctx, a.optString("text")) } catch (_: Throwable) { false }
                    ui.post { done(r) }
                }.start()
                "vision_on" -> { Vision.ask(ctx); done(true) }
                "vision_off" -> { Vision.stop(ctx); done(true) }
                "hear_device" -> {
                    if (!Vision.on) { done(false) } else Vision.hear(ctx, 12) { text ->
                        ui.post { note = if (text.isNullOrBlank()) "I couldn't hear anything. Some apps block sound capture." else "It says: $text"; noteLang = "en"; done(!text.isNullOrBlank()) }
                    }
                }
                "pc_sync" -> Thread {
                    val (ok, say) = try { PcSync.run(ctx) } catch (e: Throwable) { false to "The PC sync failed." }
                    ui.post { note = say; noteLang = "en"; done(ok) }
                }.start()
                "tv_cast" -> Thread {
                    val (ok, say) = try { TvCast.run(ctx, a.optString("q")) } catch (e: Throwable) { false to "I couldn't cast that to the TV." }
                    ui.post { note = say; noteLang = "en"; done(ok) }
                }.start()
                "tv" -> Thread {
                    val (ok, say) = try { TvRemote.run(ctx, a.optString("key"), a.optInt("n", 1), a.optString("app")) } catch (e: Throwable) { false to "I couldn't use the TV remote." }
                    ui.post { note = say; noteLang = "en"; done(ok) }
                }.start()
                "guide_open" -> done(start(ctx, Intent(ctx, GuideActivity::class.java).putExtra("q", a.optString("q", ""))))
                "press_search" -> done(pressSearch())
                "wake_term" -> {
                    val t = a.optString("term")
                    if (a.optString("op") == "remove") { val ok = WakeWord.removeTerm(ctx, t); note = if (ok) "Removed the wake word $t." else "I don't have $t as a wake word."; noteLang = "en"; done(ok) }
                    else { val err = WakeWord.addTerm(ctx, t); note = err ?: "Added the wake word $t."; noteLang = "en"; done(err == null) }
                }
                "cards_backup" -> { Thread { val n = CardBackup.run(ctx); Handler(Looper.getMainLooper()).post { done(n != null) } }.start() }
                "flow_editor" -> done(start(ctx, Intent(ctx, FlowActivity::class.java)))
                "resume_pick" -> done(start(ctx, Intent(ctx, ResumePickActivity::class.java)))
                "teach_draw" -> {
                    val svc = JerryAccessibilityService.instance
                    if (svc == null) { note = "Turn on Jerry's accessibility service first."; noteLang = "en"; done(false) }
                    else {
                        val (b0, l0, p0) = VideoNumbers.current()
                        svc.screenshot { bmp ->
                            ui.post {
                                if (bmp == null) { note = "I couldn't take a screenshot of this screen."; noteLang = "en"; done(false) }
                                else {
                                    LabelActivity.shot = bmp; LabelActivity.boxes = b0; LabelActivity.names = l0; LabelActivity.pkg = p0
                                    done(start(ctx, Intent(ctx, LabelActivity::class.java)))
                                }
                            }
                        }
                    }
                }
                "set_flag" -> { Prefs.setFlag(ctx, a.optString("key"), a.optBoolean("value")); done(true) }
                "timeline_open" -> done(start(ctx, Intent(ctx, TimelineActivity::class.java)))
                "yt_pick" -> {
                    val n = a.optInt("n")
                    if (!VideoNumbers.has() && Media.lastShown.isNotEmpty()) {   // no video list: maybe they meant a gallery photo
                        val it = Media.lastShown.getOrNull(n - 1)
                        val ok = it != null && start(ctx, Intent(Intent.ACTION_VIEW).setDataAndType(it.uri, Media.mime(it)).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION))
                        note = if (ok) "Opening photo $n." else "There is no photo $n."; noteLang = "en"; done(ok)
                    } else {
                        val msg = VideoNumbers.pick(ctx, n, a.optString("label", ""))
                        note = msg; noteLang = "en"; done(msg.isEmpty())
                    }
                }
                "photo_open" -> {
                    val it = Media.lastShown.getOrNull(a.optInt("n") - 1)
                    if (it == null) { note = if (Media.lastShown.isEmpty()) "Say show me my photos first." else "There is no photo ${a.optInt("n")}; I showed ${Media.lastShown.size}."; noteLang = "en"; done(false) }
                    else {
                        val ok = start(ctx, Intent(Intent.ACTION_VIEW).setDataAndType(it.uri, Media.mime(it)).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION))
                        note = if (ok) "Opening photo ${a.optInt("n")}." else ""; noteLang = "en"; done(ok)
                    }
                }
                "photo_share" -> {
                    val it = Media.lastShown.getOrNull(a.optInt("n") - 1)
                    if (it == null) { note = if (Media.lastShown.isEmpty()) "Say show me my photos first." else "There is no photo ${a.optInt("n")}; I showed ${Media.lastShown.size}."; noteLang = "en"; done(false) }
                    else {
                        val want = a.optString("app").lowercase()
                        val pkgs: List<String> = when {
                            want.isEmpty() -> emptyList()
                            want.contains("whatsapp") -> WHATSAPP
                            want.contains("telegram") -> TELEGRAM
                            want == "gmail" || want == "email" || want == "mail" -> listOf("com.google.android.gm")
                            else -> try {
                                val arr = JSONArray(Apps.json(ctx)); (0 until arr.length()).map { arr.getJSONObject(it) }
                                    .filter { o -> o.getString("label").lowercase().contains(want) }.map { o -> o.getString("pkg") }
                            } catch (_: Exception) { emptyList() }
                        }
                        val pkg = pkgs.firstOrNull { Apps.installed(ctx, it) }
                        val i = Intent(Intent.ACTION_SEND).setType(Media.mime(it)).putExtra(Intent.EXTRA_STREAM, it.uri).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                        if (want.isNotEmpty() && pkg == null) { note = "I couldn't find $want on this phone."; noteLang = "en"; done(false) }
                        else {
                            val go = if (pkg != null) i.setPackage(pkg) else Intent.createChooser(i, "Share photo ${a.optInt("n")}").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                            val ok = start(ctx, go)
                            note = if (ok) "Sharing photo ${a.optInt("n")}${if (pkg != null) " to ${Apps.label(ctx, pkg)}" else ""}. Pick who gets it." else ""; noteLang = "en"; done(ok)
                        }
                    }
                }
                "navigate" -> Thread {
                    val gpsWas = Nav.ensureGps(ctx)
                    val ok = Nav.start(ctx, a.optString("dest"), a.optString("mode", "d"), a.optString("avoid"))
                    ui.post { note = if (!ok) "I couldn't open Google Maps." else if (!gpsWas) "I turned location on." else ""; noteLang = "en"; done(ok) }
                }.start()
                "nav_stop" -> {
                    val s = JerryAccessibilityService.instance
                    if (s == null) done(false) else s.waitAndClick(listOf("Exit navigation", "Exit", "Close"), setOf("com.google.android.apps.maps"), false, 3_500, 0) { ok ->
                        if (!ok) { s.back(); s.waitAndClick(listOf("Exit", "Exit navigation"), setOf("com.google.android.apps.maps"), false, 2_500, 600) { ok2 -> note = if (ok2) "Navigation stopped." else ""; noteLang = "en"; done(ok2) } }
                        else { note = "Navigation stopped."; noteLang = "en"; done(true) }
                    }
                }
                "nav_voice" -> {
                    val s = JerryAccessibilityService.instance
                    if (s == null) done(false) else s.waitAndClick(if (a.optBoolean("mute")) listOf("Mute", "Mute voice") else listOf("Unmute", "Unmute voice"), setOf("com.google.android.apps.maps"), false, 3_000, 0) { ok -> done(ok) }
                }
                "gallery" -> Thread {
                    val r = try { Media.show(ctx, a) } catch (e: Throwable) { "I couldn't open your gallery." }
                    ui.post { note = r; noteLang = "en"; done(!r.startsWith("I couldn") && !r.startsWith("Allow")) }
                }.start()
                "send_media" -> Thread {
                    val items = if (Media.hasAccess(ctx)) Media.query(ctx, a) else emptyList()
                    ui.post {
                        if (items.isEmpty()) { note = if (Media.hasAccess(ctx)) "I found nothing to send." else "Allow photos and videos for Jerry first."; noteLang = "en"; done(false) }
                        else sendMedia(ctx, a, items, done)
                    }
                }.start()
                "tg_call" -> tgCall(ctx, a, done)
                "relay_call" -> {
                    val ok = CallRelay.schedule(ctx, a.getString("name"), a.getString("phone"), a.getInt("hour"), a.getInt("minute"),
                        a.optString("message"), a.optString("via", "phone"), a.optBoolean("video"))
                    note = if (ok) "Scheduled. I will call " + a.getString("name") + " at " + JerryAlarms.fmt(a.getInt("hour"), a.getInt("minute")) + "." else "I couldn't schedule that."
                    noteLang = "en"; done(ok)
                }
                "relay_play" -> CallRelay.playReplies(ctx) { played ->
                    ui.post { if (!played) { note = "There are no new replies."; noteLang = "en" }; done(true) }
                }
                "tap_at" -> a11y(done) { done(it.tapNorm(a.getDouble("x").toFloat(), a.getDouble("y").toFloat())) }
                "click_color" -> a11y(done) { svc ->
                    val rg = a.optJSONArray("region")
                    val region = if (rg != null && rg.length() == 4) floatArrayOf(rg.getDouble(0).toFloat(), rg.getDouble(1).toFloat(), rg.getDouble(2).toFloat(), rg.getDouble(3).toFloat()) else null
                    svc.findColorSpot(a.getString("color"), region) { p ->
                        if (p == null) done(false) else done(svc.tapNorm(p[0], p[1]))
                    }
                }
                "airhand" -> {
                    if (!a.optBoolean("on", true)) { AirHandService.stop(ctx); done(true) }
                    else {
                        val why = AirHandService.problem(ctx)
                        if (why.isNotEmpty()) note = tr(a, "I can't start air hand mode: I need $why.", "എയർ ഹാൻഡ് മോഡ് തുടങ്ങാൻ കഴിയില്ല.")
                        done(why.isEmpty() && AirHandService.start(ctx))
                    }
                }
                "click_any" -> a11y(done) {
                    val l = ArrayList<String>()
                    val arr = a.getJSONArray("labels")
                    for (k in 0 until arr.length()) l.add(arr.getString(k))
                    it.waitAndClick(l, WHATSAPP.toSet(), false, 4_000, 300, done)
                }
                "wa_call" -> waCall(ctx, a, done)
                "play_video" -> playVideo(ctx, a, done)
                "plan" -> PlanRunner.run(ctx, a) { ok ->
                    if (!ok && PlanRunner.lastError.isNotEmpty()) { note = PlanRunner.lastError; noteLang = "en" }
                    done(ok)
                }
                "skill_import" -> {
                    ui.post {
                        try {
                            ctx.startActivity(android.content.Intent(ctx, SkillPickActivity::class.java).addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK))
                            done(true)
                        } catch (_: Throwable) { done(false) }
                    }
                }
                "skill_export" -> done(SkillPickActivity.saveToDownloads(ctx, a.optString("name", "skills") + ".json", a.optString("json")))
                "highlight" -> {
                    val b = a.getJSONArray("b")
                    done(Highlight.show(ctx, intArrayOf(b.getInt(0), b.getInt(1), b.getInt(2), b.getInt(3))))
                }
                "unhighlight" -> { Highlight.hide(); done(true) }
                "tap_rect" -> a11y(done) {
                    val b = a.getJSONArray("b")
                    done(it.tapRect(intArrayOf(b.getInt(0), b.getInt(1), b.getInt(2), b.getInt(3))))
                }
                "autoscroll" -> a11y(done) { done(it.startAutoScroll(a.getString("dir"), a.optString("speed", "normal"))) }
                "autoscroll_stop" -> { JerryAccessibilityService.instance?.stopAutoScroll(); done(true) }
                "colors" -> colors(ctx, a, done)
                else -> done(false)
            }
        } catch (e: Exception) {
            done(false)
        }
    }

    /** Jerry's own alarms, the phone's next alarm, and whatever the Clock app's alarm list shows. */
    private fun alarmList(ctx: Context, lang: String, done: (Boolean) -> Unit) {
        val mine = JSONArray()
        try { JerryAlarms.list(ctx).forEach { mine.put(JerryAlarms.fmt(it.hour, it.minute) + if (it.repeat) " daily" else "") } } catch (_: Throwable) {}
        val next = try {
            val t = (ctx.getSystemService(Context.ALARM_SERVICE) as android.app.AlarmManager).nextAlarmClock?.triggerTime
            if (t == null) "" else java.text.SimpleDateFormat("EEEE h:mm a", Locale.getDefault()).format(java.util.Date(t))
        } catch (_: Throwable) { "" }
        val finish = { nodes: String ->
            note = Brain.alarmSummary(mine.toString(), nodes, next, lang); noteLang = "en"
            done(true)
        }
        val svc = JerryAccessibilityService.instance
        if (svc == null) { finish("[]"); return }
        try {
            ctx.startActivity(Intent(android.provider.AlarmClock.ACTION_SHOW_ALARMS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        } catch (_: Throwable) { finish("[]"); return }
        ui.postDelayed({
            val nodes = try { svc.snapshot()?.json ?: "[]" } catch (_: Throwable) { "[]" }
            finish(nodes)
        }, 2500)
    }

    private fun a11y(done: (Boolean) -> Unit, block: (JerryAccessibilityService) -> Unit) {
        val svc = JerryAccessibilityService.instance
        if (svc == null) done(false) else block(svc)
    }

    private fun start(ctx: Context, i: Intent): Boolean = try {
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        ctx.startActivity(i); true
    } catch (e: Exception) { false }

    // ------------------------------------------------------------ Gmail
    private fun email(ctx: Context, a: JSONObject, done: (Boolean) -> Unit) {
        val i = Intent(Intent.ACTION_SENDTO).apply {
            data = Uri.parse("mailto:")
            putExtra(Intent.EXTRA_EMAIL, arrayOf(a.getString("to")))
            putExtra(Intent.EXTRA_SUBJECT, a.optString("subject"))
            putExtra(Intent.EXTRA_TEXT, a.optString("body"))
        }
        val inGmail = start(ctx, Intent(i).setPackage(GMAIL))
        if (!inGmail && !start(ctx, i)) { done(false); return }
        val svc = JerryAccessibilityService.instance
        if (inGmail && svc != null) svc.clickGmailSend(setOf(GMAIL), done)
        else clickSend(if (inGmail) setOf(GMAIL) else null, done)
    }

    private fun clickSend(pkgs: Collection<String>?, done: (Boolean) -> Unit) {
        val svc = JerryAccessibilityService.instance
        if (svc == null) { done(false); return }
        svc.waitAndClick(JerryAccessibilityService.SEND_LABELS, pkgs, true, 10_000, 1_800, done)
    }

    // ------------------------------------------------------------ WhatsApp
    private fun whatsapp(ctx: Context, a: JSONObject, done: (Boolean) -> Unit) {
        val digits = e164(ctx, a.optString("phone"))
        if (digits.isEmpty()) { done(false); return }
        val uri = Uri.parse("https://wa.me/$digits?text=" + Uri.encode(a.optString("text")))
        val i = Intent(Intent.ACTION_VIEW, uri)
        WHATSAPP.firstOrNull { Apps.installed(ctx, it) }?.let { i.setPackage(it) }
        if (!start(ctx, i)) { done(false); return }
        clickSend(WHATSAPP.toSet(), done)
    }

    /** Shares the photos or videos to one WhatsApp contact, then presses Send. */
    private fun sendMedia(ctx: Context, a: JSONObject, items: List<Media.Item>, done: (Boolean) -> Unit) {
        val digits = e164(ctx, a.optString("phone"))
        val pkg = WHATSAPP.firstOrNull { Apps.installed(ctx, it) }
        if (digits.isEmpty() || pkg == null) { done(false); return }
        val uris = ArrayList(items.map { it.uri })
        val i = if (uris.size == 1) Intent(Intent.ACTION_SEND).putExtra(Intent.EXTRA_STREAM, uris[0])
                else Intent(Intent.ACTION_SEND_MULTIPLE).putParcelableArrayListExtra(Intent.EXTRA_STREAM, uris)
        i.type = when { items.all { it.video } -> "video/*"; items.none { it.video } -> "image/*"; else -> "*/*" }
        i.setPackage(pkg).putExtra("jid", "$digits@s.whatsapp.net").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        if (!start(ctx, i)) { done(false); return }
        note = "Sending ${items.size} to ${a.optString("name")}."; noteLang = "en"
        clickSend(WHATSAPP.toSet(), done)
    }

    // ------------------------------------------------------------ Telegram
    private fun telegram(ctx: Context, a: JSONObject, done: (Boolean) -> Unit) {
        val pkg = TELEGRAM.firstOrNull { Apps.installed(ctx, it) }
        val svc = JerryAccessibilityService.instance
        if (pkg == null || svc == null) { done(false); return }
        val names = ArrayList<String>()
        names.add(a.optString("name"))
        a.optJSONArray("alt_names")?.let { arr -> for (k in 0 until arr.length()) names.add(arr.getString(k)) }
        val i = Intent(Intent.ACTION_SEND).apply {
            type = "text/plain"
            putExtra(Intent.EXTRA_TEXT, a.optString("text"))
            setPackage(pkg)
        }
        if (!start(ctx, i)) { done(false); return }
        val pkgs = TELEGRAM.toSet()
        // 1) pick the chat in Telegram's share list, 2) press Send in the confirm sheet
        svc.waitAndClick(names.filter { it.isNotBlank() }.distinct(), pkgs, false, 8_000, 1_800) { picked ->
            if (!picked) done(false)
            else svc.waitAndClick(JerryAccessibilityService.SEND_LABELS, pkgs, true, 6_000, 900, done)
        }
    }

    // ------------------------------------------------------------ calls + apps
    private fun call(ctx: Context, a: JSONObject, done: (Boolean) -> Unit) {
        val granted = ContextCompat.checkSelfPermission(ctx, Manifest.permission.CALL_PHONE) == PackageManager.PERMISSION_GRANTED
        val action = if (granted) Intent.ACTION_CALL else Intent.ACTION_DIAL
        val ok = start(ctx, Intent(action, Uri.fromParts("tel", a.getString("phone"), null)))
        if (ok && granted && (a.optBoolean("speaker") || a.optBoolean("record"))) CallAssist.after(ctx, a.optBoolean("speaker"), a.optBoolean("record"))
        done(ok)
    }

    /** Presses the search / go button: the keyboard's search key first, then a button called Search / Go / the magnifier. */
    fun pressSearch(): Boolean {
        val svc = JerryAccessibilityService.instance ?: return false
        return svc.imeEnter() || svc.clickByLabel("Search") || svc.clickByLabel("Go") || svc.clickByLabel("Search or type web address")
    }

    /**
     * Closes an app without root: go Home, then end its background process. Works for most apps; with root / Shizuku
     * it is force-stopped. Apps that restart themselves may come back.
     */
    /**
     * Close an app the way you would by hand: open the recents screen, swipe that app's card away, then open its App info
     * page and press Force stop and OK (all through accessibility, no root). "self" closes Jerry itself.
     * Falls back to the older home + kill-background method when accessibility is off.
     */
    fun closeApp(ctx: Context, pkg0: String): Boolean {
        val pkg = if (pkg0 == "self") ctx.packageName else pkg0
        if (pkg.isBlank()) return false
        val svc = JerryAccessibilityService.instance
        if (svc != null) {
            try {
                val h = Handler(Looper.getMainLooper())
                val label = try { Apps.label(ctx, pkg) } catch (_: Exception) { "" }
                svc.globalOp("recents")
                h.postDelayed({ swipeAwayInRecents(svc, label) }, 1400)
                h.postDelayed({ forceStopViaSettings(ctx, svc, pkg) }, 2600)
                return true
            } catch (_: Exception) { /* fall through to the older way */ }
        }
        if (pkg == ctx.packageName) return false
        try { JerryAccessibilityService.instance?.home() } catch (_: Exception) {}
        var ok = false
        try {
            val am = ctx.getSystemService(Context.ACTIVITY_SERVICE) as android.app.ActivityManager
            Handler(Looper.getMainLooper()).postDelayed({ try { am.killBackgroundProcesses(pkg) } catch (_: Exception) {} }, 700)
            ok = true
        } catch (_: Exception) {}
        try { Thread { Priv.su("am force-stop $pkg") }.start() } catch (_: Throwable) {}
        return ok
    }

    /** On the recents screen: find the app's card by its name and swipe it up and off the screen. */
    private fun swipeAwayInRecents(svc: JerryAccessibilityService, label: String) {
        if (label.isBlank()) return
        try {
            val sn = svc.snapshot() ?: return
            val arr = org.json.JSONArray(sn.json)
            for (k in 0 until arr.length()) {
                val o = arr.getJSONObject(k)
                val txt = (o.optString("t") + " " + o.optString("d")).lowercase()
                val b = o.optJSONArray("b") ?: continue
                if (txt.contains(label.lowercase())) {
                    val cx = (b.getInt(0) + b.getInt(2)) / 2f; val cy = (b.getInt(1) + b.getInt(3)) / 2f
                    svc.swipeUpAt(cx, cy.coerceAtLeast(svc.resources.displayMetrics.heightPixels * 0.5f))
                    return
                }
            }
        } catch (_: Exception) {}
    }

    private fun forceStopViaSettings(ctx: Context, svc: JerryAccessibilityService, pkg: String) {
        try {
            ctx.startActivity(Intent(android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:$pkg"))
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_NO_ANIMATION))
            val h = Handler(Looper.getMainLooper())
            val force = listOf("Force stop", "Force Stop", "FORCE STOP", "Force close")
            var pressed = false
            fun press(labels: List<String>) = labels.any { l -> try { svc.clickByLabel(l) } catch (_: Exception) { false } }
            h.postDelayed({ pressed = press(force) }, 1100)
            h.postDelayed({ if (pressed) press(listOf("OK", "Ok", "Force stop", "Yes")) else press(force) }, 1900)
            h.postDelayed({ if (!pressed) press(listOf("OK", "Ok", "Force stop")); svc.home() }, 2900)
        } catch (_: Exception) {}
    }

    fun openApp(ctx: Context, pkg: String): Boolean {
        val i = ctx.packageManager.getLaunchIntentForPackage(pkg) ?: return false
        return start(ctx, i)
    }

    private fun e164(ctx: Context, raw: String): String {
        if (raw.isBlank()) return ""
        val tm = ctx.getSystemService(Context.TELEPHONY_SERVICE) as? TelephonyManager
        val iso = (tm?.simCountryIso?.takeIf { it.isNotBlank() }
            ?: tm?.networkCountryIso?.takeIf { it.isNotBlank() }
            ?: Locale.getDefault().country.takeIf { it.isNotBlank() } ?: "IN").uppercase()
        val formatted = try { PhoneNumberUtils.formatNumberToE164(raw, iso) } catch (_: Exception) { null }
        val digits = (formatted ?: raw).filter { it.isDigit() }
        return if (formatted == null && digits.length == 10 && iso == "IN") "91$digits" else digits
    }

    // ------------------------------------------------------------ Play Store, web
    private fun install(ctx: Context, a: JSONObject, done: (Boolean) -> Unit) {
        val svc = JerryAccessibilityService.instance
        val pkg = a.optString("package")
        val name = a.optString("name")
        val uri = if (pkg.isNotBlank()) Uri.parse("market://details?id=$pkg")
        else Uri.parse("market://search?q=" + Uri.encode(name) + "&c=apps")
        val i = Intent(Intent.ACTION_VIEW, uri).setPackage(PLAY)
        val opened = start(ctx, i) || start(ctx, Intent(Intent.ACTION_VIEW,
            Uri.parse(if (pkg.isNotBlank()) "https://play.google.com/store/apps/details?id=$pkg"
            else "https://play.google.com/store/search?q=" + Uri.encode(name) + "&c=apps")))
        if (!opened) { done(false); return }
        if (svc == null) { done(false); return }
        svc.waitAndClick(listOf("Install", "ഇൻസ്റ്റാൾ", "Get"), setOf(PLAY), true, 14_000, 2_800, done)
    }

    private fun webSearch(ctx: Context, a: JSONObject, done: (Boolean) -> Unit) {
        val q = Uri.encode(a.getString("query"))
        val yt = a.optString("site") == "youtube"
        val uri = Uri.parse(if (yt) "https://www.youtube.com/results?search_query=$q" else "https://www.google.com/search?q=$q")
        val i = Intent(Intent.ACTION_VIEW, uri)
        if (yt && Apps.installed(ctx, "com.google.android.youtube")) i.setPackage("com.google.android.youtube")
        done(start(ctx, i))
    }

    // ------------------------------------------------------------ toggles
    private fun tr(a: JSONObject, en: String, ml: String) = if (a.optString("lang", "en") == "ml") ml else en

    private fun toggle(ctx: Context, a: JSONObject, done: (Boolean) -> Unit) {
        val feature = a.getString("feature")
        val state = a.optString("state", "toggle")
        val name = a.optString("name", feature)
        fun already(on: Boolean) {
            note = tr(a, "$name is already ${if (on) "on" else "off"}.", "$name ഇപ്പോൾ തന്നെ ${if (on) "ഓൺ" else "ഓഫ്"} ആണ്.")
        }
        when (feature) {
            "torch" -> {
                val want = when (state) { "on" -> true; "off" -> false; else -> !torchOn }
                if (setTorch(ctx, want)) { torchOn = want; done(true) } else tile(a, feature, state, done)
                return
            }
            "wifi" -> if (Build.VERSION.SDK_INT < 29) {
                val wm = ctx.applicationContext.getSystemService(Context.WIFI_SERVICE) as? WifiManager
                if (wm != null) {
                    @Suppress("DEPRECATION")
                    val cur = wm.isWifiEnabled
                    val want = when (state) { "on" -> true; "off" -> false; else -> !cur }
                    if (cur == want) { already(want); done(true); return }
                    @Suppress("DEPRECATION")
                    val okSet = wm.setWifiEnabled(want)
                    if (okSet) { done(true); return }
                }
            }
            "bluetooth" -> if (Build.VERSION.SDK_INT < 31) {
                @Suppress("DEPRECATION")
                val ad = BluetoothAdapter.getDefaultAdapter()
                if (ad != null) {
                    try {
                        val cur = ad.isEnabled
                        val want = when (state) { "on" -> true; "off" -> false; else -> !cur }
                        if (cur == want) { already(want); done(true); return }
                        @Suppress("DEPRECATION")
                        val okSet = if (want) ad.enable() else ad.disable()
                        if (okSet) { done(true); return }
                    } catch (_: Exception) {}
                }
            }
            "dnd" -> {
                val nm = ctx.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
                if (nm.isNotificationPolicyAccessGranted) {
                    val cur = nm.currentInterruptionFilter != NotificationManager.INTERRUPTION_FILTER_ALL
                    val want = when (state) { "on" -> true; "off" -> false; else -> !cur }
                    if (cur == want) { already(want); done(true); return }
                    nm.setInterruptionFilter(
                        if (want) NotificationManager.INTERRUPTION_FILTER_PRIORITY else NotificationManager.INTERRUPTION_FILTER_ALL
                    )
                    done(true); return
                }
            }
        }
        // 3) the real Settings page (works on HyperOS / MIUI where the Control Center is awkward)
        val page = SETTINGS_PAGES[feature]
        val svc = JerryAccessibilityService.instance
        if (page != null && svc != null && start(ctx, Intent(page))) {
            svc.toggleSettingsSwitch(state) { r ->
                when (r) {
                    JerryAccessibilityService.TILE_OK -> done(true)
                    JerryAccessibilityService.TILE_ALREADY -> { already(state == "on"); done(true) }
                    else -> tile(a, feature, state, done)
                }
            }
            return
        }
        tile(a, feature, state, done)
    }

    /** Last resort for everything else: tap the tile in the Quick Settings panel. */
    private fun tile(a: JSONObject, feature: String, state: String, done: (Boolean) -> Unit) {
        val svc = JerryAccessibilityService.instance
        val names = TILES[feature]
        if (svc == null || names == null) { done(false); return }
        svc.toggleTile(names, state) { r ->
            if (r == JerryAccessibilityService.TILE_ALREADY) {
                val nm = a.optString("name", feature)
                note = tr(a, "$nm is already $state.", "$nm ഇപ്പോൾ തന്നെ ${if (state == "on") "ഓൺ" else "ഓഫ്"} ആണ്.")
            }
            done(r != JerryAccessibilityService.TILE_FAIL)
        }
    }

    private fun setTorch(ctx: Context, on: Boolean): Boolean = try {
        val cm = ctx.getSystemService(Context.CAMERA_SERVICE) as CameraManager
        val id = cm.cameraIdList.firstOrNull {
            val ch = cm.getCameraCharacteristics(it)
            ch.get(CameraCharacteristics.FLASH_INFO_AVAILABLE) == true &&
                ch.get(CameraCharacteristics.LENS_FACING) == CameraCharacteristics.LENS_FACING_BACK
        } ?: cm.cameraIdList.firstOrNull { cm.getCameraCharacteristics(it).get(CameraCharacteristics.FLASH_INFO_AVAILABLE) == true }
        if (id == null) false else { cm.setTorchMode(id, on); true }
    } catch (_: Exception) { false }

    private fun volume(ctx: Context, dir: String): Boolean = try {
        val am = ctx.getSystemService(Context.AUDIO_SERVICE) as AudioManager
        val s = AudioManager.STREAM_MUSIC
        when (dir) {
            "up" -> repeat(2) { am.adjustStreamVolume(s, AudioManager.ADJUST_RAISE, if (it == 1) AudioManager.FLAG_SHOW_UI else 0) }
            "down" -> repeat(2) { am.adjustStreamVolume(s, AudioManager.ADJUST_LOWER, if (it == 1) AudioManager.FLAG_SHOW_UI else 0) }
            "max" -> am.setStreamVolume(s, am.getStreamMaxVolume(s), AudioManager.FLAG_SHOW_UI)
            "mute" -> am.adjustStreamVolume(s, AudioManager.ADJUST_MUTE, AudioManager.FLAG_SHOW_UI)
            "unmute" -> am.adjustStreamVolume(s, AudioManager.ADJUST_UNMUTE, AudioManager.FLAG_SHOW_UI)
            else -> {}
        }
        true
    } catch (_: Exception) { false }

    // ------------------------------------------------------------ WhatsApp calls, YouTube, colours
    private fun waCall(ctx: Context, a: JSONObject, done: (Boolean) -> Unit) {
        val svc = JerryAccessibilityService.instance
        val digits = e164(ctx, a.optString("phone"))
        if (digits.isEmpty() || svc == null) { done(false); return }
        val video = a.optBoolean("video")
        val i = Intent(Intent.ACTION_VIEW, Uri.parse("https://wa.me/$digits"))
        WHATSAPP.firstOrNull { Apps.installed(ctx, it) }?.let { i.setPackage(it) }
        if (!start(ctx, i)) { done(false); return }
        val pkgs = WHATSAPP.toSet()
        val labels = if (video) listOf("Video call", "Video") else listOf("Voice call", "Audio call", "Call")
        svc.waitAndClick(labels, pkgs, false, 10_000, 2_500) { ok ->
            if (!ok) done(false)
            else svc.waitAndClick(listOf("Call", "Video call"), pkgs, true, 3_000, 700) { done(true) }   // confirm dialog, if shown
        }
    }

    /**
     * Telegram X call, following your screen recording: open the chat, open the top-right menu, press Call,
     * and allow the microphone if Android asks. The labels are in Prefs "tg_call_labels" (comma separated) so you
     * can fix them from the app if your Telegram X words them differently.
     */
    fun tgCall(ctx: Context, a: JSONObject, done: (Boolean) -> Unit) {
        val svc = JerryAccessibilityService.instance
        val pkg = TELEGRAM.firstOrNull { Apps.installed(ctx, it) }
        val digits = e164(ctx, a.optString("phone"))
        if (pkg == null || svc == null || digits.isEmpty()) { done(false); return }
        val pkgs = TELEGRAM.toSet()
        val video = a.optBoolean("video")
        val labels = (if (video) listOf("Video call") else
            Prefs.str(ctx, "tg_call_labels", "Voice call,Call,Audio call").split(",").map { it.trim() }.filter { it.isNotEmpty() })
        val i = Intent(Intent.ACTION_VIEW, Uri.parse("tg://resolve?phone=$digits")).setPackage(pkg)
        if (!start(ctx, i)) { done(false); return }
        val allowMic = {
            svc.waitAndClick(listOf("While using the app", "Only this time", "Allow"), null, false, 4_000, 900) { done(true) }
        }
        // the chat is open: try the Call item directly, otherwise open the top-right menu first
        svc.waitAndClick(labels, pkgs, true, 3_500, 2_500) { direct ->
            if (direct) allowMic()
            else svc.waitAndClick(listOf("More options", "More", "Menu"), pkgs, true, 4_000, 300) { menu ->
                if (!menu) done(false)
                else svc.waitAndClick(labels, pkgs, true, 4_000, 500) { ok -> if (ok) allowMic() else done(false) }
            }
        }
    }

    private fun playVideo(ctx: Context, a: JSONObject, done: (Boolean) -> Unit) {
        val svc = JerryAccessibilityService.instance
        val query = a.getString("query")
        val yt = "com.google.android.youtube"
        val pkg = a.optString("pkg", yt).ifEmpty { yt }
        val autoplay = a.optBoolean("autoplay", true)
        if (pkg == yt) {
            val i = Intent(Intent.ACTION_VIEW, Uri.parse("https://www.youtube.com/results?search_query=" + Uri.encode(query)))
            if (Apps.installed(ctx, yt)) i.setPackage(yt)
            if (!start(ctx, i)) { done(false); return }
            if (svc == null) { done(true); return }      // at least the results are open
            if (autoplay) svc.playFirstVideo(setOf(yt), 14_000, 3_500, done) else done(true)
            return
        }
        // a YouTube-styled app (Meow Ultimate ...): open it and use its own search box
        if (svc == null) { done(openApp(ctx, pkg)); return }
        if (!openApp(ctx, pkg)) { done(false); return }
        val pk = setOf(pkg)
        ui.postDelayed({
            svc.waitAndClick(listOf("Search", "id:search"), pk, false, 8_000, 0) { clicked ->
                if (!clicked) { done(false); return@waitAndClick }
                svc.awaitEditable(8_000) { has ->
                    if (!has) { done(false); return@awaitEditable }
                    svc.typeText(query, true)
                    ui.postDelayed({
                        svc.imeEnter()
                        if (autoplay) svc.playFirstVideo(pk, 14_000, 3_000, done) else done(true)
                    }, 700)
                }
            }
        }, 2_500)
    }

    private fun colors(ctx: Context, a: JSONObject, done: (Boolean) -> Unit) {
        val lang = a.optString("lang", "en")
        val svc = JerryAccessibilityService.instance
        if (svc == null) { done(false); return }
        if (Build.VERSION.SDK_INT < 30) {
            note = tr(a, "Colour detection needs Android 11 or newer.", "നിറം തിരിച്ചറിയാൻ ആൻഡ്രോയിഡ് 11 വേണം.")
            done(true); return
        }
        svc.sampleColors { json ->
            if (json == null) { done(false); return@sampleColors }
            val say = Brain.describeColors(json, lang)
            note = say
            // a short circle in the middle of what was measured
            val dm = ctx.resources.displayMetrics
            val cx = dm.widthPixels / 2; val cy = dm.heightPixels / 2
            Highlight.show(ctx, intArrayOf(cx - 130, cy - 130, cx + 130, cy + 130), 3_500)
            done(true)
        }
    }
}
