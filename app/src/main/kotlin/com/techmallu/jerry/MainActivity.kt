package com.techmallu.jerry

import android.Manifest
import android.app.NotificationManager
import android.app.TimePickerDialog
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Typeface
import android.net.Uri
import android.graphics.Bitmap
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.PowerManager
import android.provider.Settings
import android.view.Gravity
import android.view.View
import android.text.Editable
import android.text.TextWatcher
import android.view.ViewGroup
import android.widget.ImageView
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import androidx.appcompat.widget.SwitchCompat
import androidx.core.app.ActivityCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AlertDialog
import android.widget.Toast
import org.json.JSONArray
import org.json.JSONObject

/** One screen: the orb (tap to talk), language, setup checklist and announcement switches. */
class MainActivity : AppCompatActivity() {

    private lateinit var orb: OrbView
    private lateinit var status: TextView
    private lateinit var convo: TextView
    private val checks = ArrayList<() -> Unit>()
    private val chips = LinkedHashMap<String, TextView>()
    private val handler = Handler(Looper.getMainLooper())
    private val render: () -> Unit = { renderState() }

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()
    private fun has(p: String) = ContextCompat.checkSelfPermission(this, p) == PackageManager.PERMISSION_GRANTED

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val col = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(18), dp(14), dp(18), dp(28))
        }
        col.addView(text("Jerry", 30f, bold = true, color = C_PRIMARY))
        col.addView(text("Voice assistant  ·  മലയാളം + English", 13f, color = C_SECONDARY))

        orb = OrbView(this).apply {
            setOnClickListener { toggle() }
            contentDescription = "Tap to start or stop Jerry"
        }
        col.addView(orb, LinearLayout.LayoutParams(dp(250), dp(250)).apply {
            gravity = Gravity.CENTER_HORIZONTAL; topMargin = dp(8)
        })
        status = text("", 16f, color = C_PRIMARY).apply { gravity = Gravity.CENTER }
        col.addView(status, matchWrap())

        // language chips
        val chipRow = LinearLayout(this).apply { gravity = Gravity.CENTER; setPadding(0, dp(12), 0, dp(4)) }
        for ((key, label) in listOf("auto" to "Auto  ML+EN", "ml" to "മലയാളം", "en" to "English")) {
            val chip = text(label, 14f, color = C_PRIMARY).apply {
                gravity = Gravity.CENTER
                setPadding(dp(16), dp(8), dp(16), dp(8))
                setOnClickListener { Prefs.setStr(this@MainActivity, Prefs.LANG, key); paintChips() }
            }
            chips[key] = chip
            chipRow.addView(chip, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply {
                marginStart = dp(4); marginEnd = dp(4)
            })
        }
        col.addView(chipRow, matchWrap())

        // conversation card
        col.addView(button("Guide: every feature and how to use it", true) { startActivity(Intent(this, GuideActivity::class.java)) }, matchWrap())
        val cmo = card(col, "Modes (the six filters)")
        cmo.addView(text("Every command goes through these filters. Switch one off and Jerry says so instead of doing it. Anything Jerry can't answer or do is saved with a number in My learning, for training later.",
            12f, color = C_SECONDARY).apply { setPadding(0, 0, 0, dp(6)) }, matchWrap())
        val upd = { Brain.setModes(this) }
        switch(cmo, "1. Google AI mode (open questions use only Google AI results)", Prefs.AI_ON, true) { upd() }
        switch(cmo, "2. Basic navigation (voice + maps, Claude and GitHub, TV, alarms, voice lock, library, mark mode, Truecaller bot)", Prefs.MODE_NAV, true) { upd() }
        switch(cmo, "3. Air hand mode (also works in YouTube and other players)", Prefs.MEDIA_AIR, true) { upd() }
        switch(cmo, "4. Job hunt mode (Gmail address scan, Naukri, LinkedIn, Indeed and Apna, resume editor)", Prefs.MODE_JOB, true) { upd() }
        switch(cmo, "5. My learning mode (saves what Jerry doesn't know, numbered)", Prefs.MODE_LEARN, true) { upd() }
        switch(cmo, "6. Automation mode (movie download with the Telegram bot)", Prefs.MODE_AUTO, true) { upd() }
        cmo.addView(button("Show My learning") { JerryService.runText(this, "show my learning") }, matchWrap().apply { topMargin = dp(6) })

        val c1 = card(col, "Conversation")
        convo = text("Nothing yet. Tap the orb and talk.", 14f, color = C_SECONDARY)
        c1.addView(convo, matchWrap())

        // setup card
        val c2 = card(col, "Setup (one time)")
        row(c2, "Microphone", "So Jerry can hear you", { has(Manifest.permission.RECORD_AUDIO) }) {
            ActivityCompat.requestPermissions(this, arrayOf(Manifest.permission.RECORD_AUDIO), 1)
        }
        row(c2, "Contacts, calls and phone", "Call and message by name, announce callers", {
            has(Manifest.permission.READ_CONTACTS) && has(Manifest.permission.CALL_PHONE) && has(Manifest.permission.READ_PHONE_STATE)
        }) {
            ActivityCompat.requestPermissions(this, arrayOf(
                Manifest.permission.READ_CONTACTS, Manifest.permission.CALL_PHONE,
                Manifest.permission.READ_PHONE_STATE, Manifest.permission.READ_CALL_LOG), 2)
        }
        row(c2, "Screen control (Accessibility)", "Read the screen, click, scroll, press Send", { a11yOn() }) {
            openSettings(Settings.ACTION_ACCESSIBILITY_SETTINGS)
        }
        row(c2, "Read notifications", "Announce messages and notifications", {
            NotificationManagerCompat.getEnabledListenerPackages(this).contains(packageName)
        }) { openSettings(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS) }
        row(c2, "Display over other apps", "Floating orb + lets Jerry open apps in the background", {
            Settings.canDrawOverlays(this)
        }) { openSettings(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, "package:$packageName") }
        row(c2, "Location", "Weather alerts, \"where am I\" and \"send my location\"", {
            has(Manifest.permission.ACCESS_FINE_LOCATION)
        }) { ActivityCompat.requestPermissions(this, arrayOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION), 3) }
        row(c2, "Photos and videos", "So Jerry can show and send your gallery items", { Media.hasAccess(this) }) {
            ActivityCompat.requestPermissions(this, if (Build.VERSION.SDK_INT >= 33)
                arrayOf(Manifest.permission.READ_MEDIA_IMAGES, Manifest.permission.READ_MEDIA_VIDEO)
            else arrayOf(Manifest.permission.READ_EXTERNAL_STORAGE), 6)
        }
        row(c2, "Camera (Air hand mode)", "Front camera watches your hand; nothing leaves the phone", { has(Manifest.permission.CAMERA) }) {
            ActivityCompat.requestPermissions(this, arrayOf(Manifest.permission.CAMERA), 5)
        }
        if (Build.VERSION.SDK_INT >= 33) {
            row(c2, "Notifications", "Show the 'Jerry is listening' notice", { has(Manifest.permission.POST_NOTIFICATIONS) }) {
                ActivityCompat.requestPermissions(this, arrayOf(Manifest.permission.POST_NOTIFICATIONS), 4)
            }
        }
        row(c2, "Silent mic (optional)", "Do-Not-Disturb access removes every last beep", {
            (getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager).isNotificationPolicyAccessGranted
        }) { openSettings(Settings.ACTION_NOTIFICATION_POLICY_ACCESS_SETTINGS) }
        row(c2, "Keep Jerry alive", "Stops the phone from killing background alerts", {
            (getSystemService(Context.POWER_SERVICE) as PowerManager).isIgnoringBatteryOptimizations(packageName)
        }) { openSettings(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, "package:$packageName") }
        row(c2, "Malayalam voice", "Install the Malayalam voice in Google text-to-speech", { Speaker.mlAvailable }) {
            try { startActivity(Intent("com.android.settings.TTS_SETTINGS")) } catch (_: Exception) { openSettings(Settings.ACTION_SETTINGS) }
        }
        c2.addView(text("Xiaomi/MIUI: also set Jerry to Autostart ON and Battery saver: No restrictions.", 12f, color = C_SECONDARY)
            .apply { setPadding(0, dp(8), 0, 0) }, matchWrap())

        // switches
        val c3 = card(col, "Behaviour")
        switch(c3, "Just do it: don't ask before acting (emails & messages still ask)", Prefs.NO_CONFIRM, true)
        switch(c3, "Silence the mic beeps", Prefs.SILENT_MIC, true)
        switch(c3, "While a video plays, wait for \"Jerry\"", Prefs.MEDIA_WAKE, true)
        switch(c3, "Strict: mic fully off in video and music players while they play", Prefs.STRICT_MEDIA, true)
        switch(c3, "Show the mic bubble faintly (default: fully transparent)", Prefs.BUBBLE_SEE, false)
        switch(c3, "Own microphone, less pausing (Android 13+)", Prefs.OWN_MIC, true)
        switch(c3, "Keep videos playing while Jerry listens", Prefs.KEEP_MEDIA, true)
        switch(c3, "Announce incoming calls", Prefs.ANN_CALLS, true)
        switch(c3, "Announce messages", Prefs.ANN_MSGS, true)
        switch(c3, "…and read the message text", Prefs.ANN_PREVIEW, true)
        switch(c3, "Announce other notifications", Prefs.ANN_NOTIFS, false)
        switch(c3, "Weather alerts (rain, thunderstorm)", Prefs.ANN_WEATHER, true) { WeatherScheduler.apply(this) }
        switch(c3, "Remind me to charge below 20%", Prefs.REM_BATTERY, true) { ReminderScheduler.apply(this) }
        switch(c3, "Drink-water reminder every 4 hours", Prefs.REM_WATER, true) { ReminderScheduler.apply(this) }
        switch(c3, "Quiet hours 10 pm – 6 am (not calls)", Prefs.QUIET_HOURS, true)
        switch(c3, "While music or video plays: turn the mic off and use air hand (tap the dot to talk)", Prefs.MEDIA_AIR, true)
        switch(c3, "Air hand: swap palm / back-of-hand (use if Back fires on your palm)", Prefs.AIR_BACK_FLIP, false)
        switch(c3, "Professional emails (greeting, blank line, message, sign-off)", Prefs.PRO_MAIL, true) {
            Toast.makeText(this, "Applies the next time Jerry starts.", Toast.LENGTH_SHORT).show()
        }

        // voice and manner
        val cv = card(col, "Voice and manner")
        switch(cv, "Talk like a person (varied replies, small talk, \"Sure.\")", Prefs.HUMAN_TALK, true) {
            Toast.makeText(this, "Applies the next time Jerry starts.", Toast.LENGTH_SHORT).show()
        }
        switch(cv, "Natural pauses and tone when speaking", Prefs.HUMAN_VOICE, true)
        switch(cv, "Talk over Jerry: it stops, hears you and answers (earphones work best)", Prefs.BARGE_IN, true)
        for ((code, label) in listOf("en" to "English voice", "ml" to "Malayalam voice")) {
            val line = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL; setPadding(0, dp(5), 0, dp(5)) }
            val btn = text("", 13f, color = C_PRIMARY).apply {
                gravity = Gravity.CENTER; setBackgroundResource(R.drawable.bg_button); setPadding(dp(12), dp(6), dp(12), dp(6))
            }
            fun paint() { val v = Prefs.str(this@MainActivity, "voice_$code", ""); btn.text = if (v.isEmpty()) "Auto" else v.takeLast(18) }
            paint()
            btn.setOnClickListener {
                val names = listOf("") + Speaker.voiceNames(code)
                if (names.size == 1) { Toast.makeText(this, "No voices found yet. Install one in Google text-to-speech.", Toast.LENGTH_LONG).show(); return@setOnClickListener }
                val cur = names.indexOf(Prefs.str(this, "voice_$code", "")).coerceAtLeast(0)
                Prefs.setStr(this, "voice_$code", names[(cur + 1) % names.size]); paint()
                Speaker.sample(this, code)
            }
            line.addView(text(label + " (tap to try the next)", 14f, color = C_PRIMARY), LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
            line.addView(btn)
            cv.addView(line, matchWrap())
        }
        run {
            val line = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL; setPadding(0, dp(5), 0, dp(5)) }
            val btn = text("", 13f, color = C_PRIMARY).apply {
                gravity = Gravity.CENTER; setBackgroundResource(R.drawable.bg_button); setPadding(dp(12), dp(6), dp(12), dp(6))
            }
            fun paint() { btn.text = Prefs.str(this@MainActivity, "speech_speed", "normal").replaceFirstChar { it.uppercase() } }
            paint()
            btn.setOnClickListener {
                val next = when (Prefs.str(this, "speech_speed", "normal")) { "slow" -> "normal"; "normal" -> "brisk"; else -> "slow" }
                Prefs.setStr(this, "speech_speed", next); paint(); Speaker.sample(this, "en")
            }
            line.addView(text("Speaking speed", 14f, color = C_PRIMARY), LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
            line.addView(btn)
            cv.addView(line, matchWrap())
        }
        run {
            val line = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL; setPadding(0, dp(5), 0, dp(5)) }
            val btn = text("", 13f, color = C_PRIMARY).apply {
                gravity = Gravity.CENTER; setBackgroundResource(R.drawable.bg_button); setPadding(dp(12), dp(6), dp(12), dp(6))
            }
            val steps = listOf("30", "60", "120", "300")
            fun paint() { val v = Prefs.str(this@MainActivity, "idle_secs", "60").toInt(); btn.text = if (v >= 120) "${v / 60} min" else "$v s" }
            paint()
            btn.setOnClickListener {
                val cur = Prefs.str(this, "idle_secs", "60")
                Prefs.setStr(this, "idle_secs", steps[(steps.indexOf(cur) + 1) % steps.size]); paint()
            }
            line.addView(text("Sleep after silence (mic is released)", 14f, color = C_PRIMARY), LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
            line.addView(btn)
            cv.addView(line, matchWrap())
        }

        // per-app listening rules
        val cr = card(col, "Listening rules (per app)")
        cr.addView(text("Tap an app to change when Jerry listens in it. \"Mic off while media plays\" lets a video keep its " +
            "sound; tap the orb to talk to Jerry anyway.", 12f, color = C_SECONDARY).apply { setPadding(0, 0, 0, dp(6)) }, matchWrap())
        for ((key, label) in ListenRules.APPS) {
            val line = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL; setPadding(0, dp(5), 0, dp(5)) }
            val name = text(label, 14f, color = C_PRIMARY)
            val val_ = text("", 13f, color = C_PRIMARY).apply {
                gravity = Gravity.CENTER; setBackgroundResource(R.drawable.bg_button); setPadding(dp(12), dp(6), dp(12), dp(6))
            }
            fun paint() { val_.text = ListenRules.describe(ListenRules.mode(this@MainActivity, key)) }
            paint()
            val_.setOnClickListener {
                ListenRules.setMode(this@MainActivity, key, ListenRules.next(ListenRules.mode(this@MainActivity, key))); paint()
            }
            line.addView(name, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
            line.addView(val_)
            cr.addView(line, matchWrap())
        }

        // "Jerry" wake word
        val cw = card(col, "Wake word: Jerry")
        cw.addView(text("Say \"Jerry\" or \"eda Jerry\" to wake Jerry, even with the screen off, and keep talking: \"Jerry open YouTube\" works in one go. A small offline model (about 40 MB, downloaded once) " +
            "listens only for that name; nothing leaves the phone. It uses some battery, so there is a charging-only option.",
            12f, color = C_SECONDARY).apply { setPadding(0, 0, 0, dp(6)) }, matchWrap())
        val wakeStatus = text("", 12f, color = C_PRIMARY)
        switch(cw, "Wake Jerry with \"Jerry\" / \"eda Jerry\"", Prefs.WAKE_WORD, false) {
            if (!WakeWord.enabled(this)) { WakeWord.apply(this); wakeStatus.text = "Off" }
            else if (WakeWord.ready(this)) { WakeWord.apply(this); wakeStatus.text = "On" }
            else if (!has(Manifest.permission.RECORD_AUDIO)) { Toast.makeText(this, "Allow the microphone first.", Toast.LENGTH_SHORT).show() }
            else {
                wakeStatus.text = "Downloading the model..."
                WakeWord.download(this, { s -> runOnUiThread { wakeStatus.text = s } }) { ok ->
                    runOnUiThread {
                        wakeStatus.text = if (ok) "On" else "The download failed. Check the internet and switch it off and on."
                        if (ok) WakeWord.apply(this)
                    }
                }
            }
        }
        switch(cw, "Only while charging", Prefs.WAKE_CHARGING, false)
        cw.addView(text("Extra wake words: press + to add a name that wakes Jerry as well as \"Jerry\" (letters a to z, up to 3 words). Pick sounds that are not common words, or Jerry will wake by accident. Say \"add wake word buddy\" or \"remove wake word buddy\" too.",
            12f, color = C_SECONDARY).apply { setPadding(0, dp(8), 0, dp(4)) }, matchWrap())
        val termList = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        fun showTerms() {
            termList.removeAllViews()
            for (t in WakeWord.terms(this)) {
                val row = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL }
                row.addView(text(t, 14f, color = C_PRIMARY), LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
                row.addView(button("Remove", false) { WakeWord.removeTerm(this, t); showTerms() })
                termList.addView(row, matchWrap())
            }
        }
        cw.addView(termList, matchWrap())
        val newTerm = field("a new wake word, for example hey buddy", "")
        val addRow = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL }
        addRow.addView(newTerm, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        addRow.addView(button("+") {
            val err = WakeWord.addTerm(this, newTerm.text.toString())
            if (err != null) Toast.makeText(this, err, Toast.LENGTH_LONG).show() else { newTerm.setText(""); showTerms() }
        })
        cw.addView(addRow, matchWrap())
        showTerms()
        wakeStatus.text = if (WakeWord.enabled(this) && WakeWord.ready(this)) "On" else "Off"
        cw.addView(wakeStatus, matchWrap())

        // Default assistant: power button / assistant gesture starts Jerry instead of Google
        val ca = card(col, "Jerry as the phone's assistant")
        val roleView = text("", 13f, color = C_PRIMARY).apply { setPadding(0, 0, 0, dp(6)) }
        ca.addView(roleView, matchWrap())
        ca.addView(text("Makes Jerry answer the assistant button instead of Google. Then set the power button: Settings > Additional settings > " +
            "Button shortcuts > Long press power button > Voice assistant (the name differs a little on HyperOS). Xiaomi controls that setting, " +
            "so test it once.", 12f, color = C_SECONDARY).apply { setPadding(0, 0, 0, dp(8)) }, matchWrap())
        fun showRole() { roleView.text = if (AssistantRole.isDefault(this)) "✓ Jerry is the default assistant" else "Jerry is not the default assistant yet" }
        showRole(); checks.add { showRole() }
        val roleBtn = text("Make Jerry the default assistant", 13f, color = C_PRIMARY).apply {
            gravity = Gravity.CENTER; setBackgroundResource(R.drawable.bg_button); setPadding(dp(12), dp(8), dp(12), dp(8))
        }
        roleBtn.setOnClickListener {
            try { startActivity(AssistantRole.requestIntent(this)) }
            catch (_: Throwable) { try { startActivity(Intent(Settings.ACTION_VOICE_INPUT_SETTINGS)) } catch (_: Throwable) { Toast.makeText(this, "Open Settings > Apps > Default apps > Digital assistant app.", Toast.LENGTH_LONG).show() } }
        }
        ca.addView(roleBtn, matchWrap())
        val rootBtn = text("Set it with root (and the power button)", 13f, color = C_PRIMARY).apply {
            gravity = Gravity.CENTER; setBackgroundResource(R.drawable.bg_button); setPadding(dp(12), dp(8), dp(12), dp(8))
        }
        rootBtn.setOnClickListener {
            Thread { val r = AssistantRole.rootSet(this); runOnUiThread { Toast.makeText(this, r, Toast.LENGTH_LONG).show(); showRole() } }.also { it.isDaemon = true }.start()
        }
        ca.addView(rootBtn, matchWrap().apply { topMargin = dp(8) })

        // Google AI Mode: answers for open questions
        val cg = card(col, "Google AI Mode (answers open questions)")
        cg.addView(text("Anything Jerry has no command for is typed into AI Mode in the Google app. Jerry reads the whole answer from the screen, " +
            "types it in a chat window while reading it out, and keeps it in his notes. Also say \"ask Google AI mode ...\". " +
            "Needs the accessibility service and the Google app signed in. No API and no key. Jerry never asks about passwords, OTPs or card numbers.", 12f, color = C_SECONDARY)
            .apply { setPadding(0, 0, 0, dp(6)) }, matchWrap())
        switch(cg, "Use Google AI Mode for questions", Prefs.AI_ON, true) { Toast.makeText(this, "Applies the next time Jerry starts.", Toast.LENGTH_SHORT).show() }
        switch(cg, "Ask in Jerry's hidden browser (nothing opens on screen)", Prefs.AI_WEB, true)
        switch(cg, "Hear me with the Gboard mic (experimental)", Prefs.GBOARD_MIC, false) {
            Toast.makeText(this, "Needs Gboard as your keyboard. If its mic key isn't found Jerry falls back to the normal ears.", Toast.LENGTH_LONG).show()
        }

        // GitHub + Claude loop
        fun box(hint: String, key: String, secret: Boolean) = EditText(this).apply {
            this.hint = hint
            setText(Prefs.str(this@MainActivity, key, ""))
            setTextColor(C_PRIMARY); setHintTextColor(C_SECONDARY); textSize = 14f; isSingleLine = true
            if (secret) inputType = android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_VARIATION_PASSWORD
            addTextChangedListener(object : TextWatcher {
                override fun afterTextChanged(e: Editable?) { Prefs.setStr(this@MainActivity, key, e?.toString()?.trim().orEmpty()) }
                override fun beforeTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
                override fun onTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
            })
        }
        val cgh = card(col, "Claude and GitHub (build and update loop)")
        cgh.addView(text("Say \"type in Claude ...\" to write in the Claude app. Say \"push the zip to GitHub\" (or \"update Jerry from Claude\") and Jerry uploads the newest zip " +
            "from Downloads, watches the build, then updates itself. If the build fails he sends the error to Claude. If Claude's limit is reached he types continue when it is back. " +
            "Make a token at github.com/settings/tokens (repo: Contents write, Actions read). It stays only on this phone. Reading Downloads needs root; without root use the picker below.", 12f, color = C_SECONDARY)
            .apply { setPadding(0, 0, 0, dp(6)) }, matchWrap())
        cgh.addView(box("GitHub token", Prefs.GH_TOKEN, true), matchWrap())
        cgh.addView(box("Claude chat that holds the Jerry zips (blank = Jerry android assistant)", "claude_chat", false), matchWrap())
        cgh.addView(box("Repository (blank = Tech-mallu1/jerry-by-sj)", Prefs.GH_REPO, false), matchWrap())
        cgh.addView(box("Branch (blank = main)", Prefs.GH_BRANCH, false), matchWrap())
        val pushBtn = text("Push newest zip in Downloads now", 13f, color = C_PRIMARY).apply {
            gravity = Gravity.CENTER; setBackgroundResource(R.drawable.bg_button); setPadding(dp(12), dp(8), dp(12), dp(8))
        }
        pushBtn.setOnClickListener {
            GitHubSync.start(this, "push") { m -> runOnUiThread { Toast.makeText(this, m, Toast.LENGTH_LONG).show() } }
        }
        cgh.addView(pushBtn, matchWrap().apply { topMargin = dp(6) })
        val pickBtn = text("Pick a zip and push", 13f, color = C_PRIMARY).apply {
            gravity = Gravity.CENTER; setBackgroundResource(R.drawable.bg_button); setPadding(dp(12), dp(8), dp(12), dp(8))
        }
        pickBtn.setOnClickListener { zipPicker.launch(arrayOf("application/zip", "application/x-zip-compressed", "application/octet-stream")) }
        cgh.addView(pickBtn, matchWrap().apply { topMargin = dp(6) })

        val ctv = card(col, "TV (play on tv)")
        ctv.addView(text("Say \"play khali bali on tv\". Jerry searches it in YouTube and casts it to this TV. Type the TV's name exactly as it shows in YouTube's cast list (default: Living Room TV).",
            12f, color = C_SECONDARY).apply { setPadding(0, 0, 0, dp(6)) }, matchWrap())
        ctv.addView(box("TV name in cast list", Prefs.TV_NAME, false), matchWrap())

        val ctg = card(col, "Telegram bots (number lookup, movies)")
        ctg.addView(text("Type the bots' @usernames (open the chat, tap its name to see it). Jerry opens them directly, even in Telegram X. Leave blank to search by name.",
            12f, color = C_SECONDARY).apply { setPadding(0, 0, 0, dp(6)) }, matchWrap())
        ctg.addView(box("Truecaller bot @username", Prefs.TG_TRUE_USER, false), matchWrap())
        ctg.addView(box("Movie bot @username", Prefs.TG_MOVIE_USER, false), matchWrap())

        val crm = card(col, "Reminders")
        crm.addView(text("Say \"remind me to drink water at 3 pm\" or \"remind me to drink water after 5 minutes\". Jerry says the reminder out loud and repeats it twice until you tap Done.",
            12f, color = C_SECONDARY).apply { setPadding(0, 0, 0, dp(6)) }, matchWrap())
        switch(crm, "Also set a clock-app alarm for clock times", Prefs.REM_CLOCK, true)

        val cvl = card(col, "Voice lock (only my voice)")
        cvl.addView(text("Jerry can answer only your voice and ignore everyone else. Say \"learn my voice\" and then three sentences, or press the button. " +
            "Say \"listen to everyone\" to turn it off. It needs the wake-word model and a 13 MB voice model (downloaded once). Everything stays on the phone. " +
            "A person next to you can still wake Jerry with the wake word, but their commands are ignored.", 12f, color = C_SECONDARY)
            .apply { setPadding(0, 0, 0, dp(6)) }, matchWrap())
        val vlState = text("", 12f, color = C_PRIMARY)
        cvl.addView(vlState, matchWrap())
        fun paintVl() { vlState.text = "Voice lock: " + (if (VoiceLock.on(this) && VoiceLock.enrolled(this)) "ON" else "off") + "   Voice learned: " + (if (VoiceLock.enrolled(this)) "yes" else "no") }
        paintVl()
        val vlLearn = text("Teach Jerry my voice", 13f, color = C_PRIMARY).apply {
            gravity = Gravity.CENTER; setBackgroundResource(R.drawable.bg_button); setPadding(dp(12), dp(8), dp(12), dp(8))
        }
        vlLearn.setOnClickListener {
            if (!JerryService.isActive()) { Toast.makeText(this, "Start Jerry first, then say three sentences.", Toast.LENGTH_LONG).show(); return@setOnClickListener }
            VoiceLock.enable(this, true) { m -> runOnUiThread { Toast.makeText(this, m, Toast.LENGTH_LONG).show(); paintVl() } }
            if (VoiceLock.modelReady(this)) Toast.makeText(this, "Say three different sentences to Jerry now.", Toast.LENGTH_LONG).show()
        }
        cvl.addView(vlLearn, matchWrap().apply { topMargin = dp(6) })
        val vlOff = text("Voice lock off / forget my voice", 13f, color = C_PRIMARY).apply {
            gravity = Gravity.CENTER; setBackgroundResource(R.drawable.bg_button); setPadding(dp(12), dp(8), dp(12), dp(8))
        }
        vlOff.setOnClickListener { VoiceLock.forget(this); paintVl() }
        cvl.addView(vlOff, matchWrap().apply { topMargin = dp(6) })
        val vlThr = text("", 13f, color = C_PRIMARY).apply {
            gravity = Gravity.CENTER; setBackgroundResource(R.drawable.bg_button); setPadding(dp(12), dp(8), dp(12), dp(8))
        }
        val thrs = listOf("0.45" to "Strict", "0.55" to "Normal", "0.7" to "Loose")
        fun paintThr() { val cur = Prefs.str(this, "voice_thr", "0.55"); vlThr.text = "Match: " + (thrs.firstOrNull { it.first == cur }?.second ?: "Normal") + " (tap to change)" }
        paintThr()
        vlThr.setOnClickListener {
            val cur = Prefs.str(this, "voice_thr", "0.55")
            Prefs.setStr(this, "voice_thr", thrs[(thrs.indexOfFirst { it.first == cur }.coerceAtLeast(0) + 1) % thrs.size].first); paintThr()
        }
        cvl.addView(vlThr, matchWrap().apply { topMargin = dp(6) })

        val clib = card(col, "Library (dictionaries and books)")
        clib.addView(text("Jerry keeps dictionaries and books on this phone and answers from them before asking Google. Say \"meaning of serendipity\", " +
            "\"dog in Hindi\", \"search my books for coroutines\". Downloads need internet and only use free sources: Wordset English dictionary, FreeDict " +
            "English-Hindi (small, rough), Python 3.12 docs, Kotlin docs. Add your own txt, md, html, epub or zip files with the button.", 12f, color = C_SECONDARY)
            .apply { setPadding(0, 0, 0, dp(6)) }, matchWrap())
        val libState = text("", 12f, color = C_PRIMARY)
        clib.addView(libState, matchWrap())
        fun libBtn(label: String, onTap: () -> Unit) {
            val b = text(label, 13f, color = C_PRIMARY).apply {
                gravity = Gravity.CENTER; setBackgroundResource(R.drawable.bg_button); setPadding(dp(12), dp(8), dp(12), dp(8))
            }
            b.setOnClickListener { onTap() }
            clib.addView(b, matchWrap().apply { topMargin = dp(6) })
        }
        fun refreshLib() {
            Thread {
                val s = try { org.json.JSONObject(LibraryJobs.status()) } catch (_: Throwable) { null }
                runOnUiThread {
                    if (s == null) { libState.text = "Library not started yet. Start Jerry once."; return@runOnUiThread }
                    val j = s.optJSONObject("job")
                    val bks = s.optJSONArray("books")
                    val names = (0 until (bks?.length() ?: 0)).joinToString(", ") { bks!!.getString(it) }
                    libState.text = "English words: ${s.optInt("en")}   Hindi words: ${s.optInt("hi")}\nBooks: ${if (names.isEmpty()) "none" else names}\nEmail addresses: ${s.optInt("emails")}" +
                        (if (j != null && j.optString("job").isNotEmpty()) "\nWorking: ${j.optString("job")} - ${j.optString("phase")} ${j.optInt("done")}/${j.optInt("total")}" else "")
                }
            }.start()
        }
        fun dl(key: String) {
            Toast.makeText(this, "Downloading, I'll tell you when it's ready.", Toast.LENGTH_SHORT).show()
            LibraryJobs.download(this, key) { m -> runOnUiThread { Toast.makeText(this, m, Toast.LENGTH_LONG).show(); refreshLib() } }
        }
        libBtn("Download English dictionary") { dl("english") }
        libBtn("Download Hindi dictionary") { dl("hindi") }
        libBtn("Download Python docs") { dl("python") }
        libBtn("Download Kotlin docs") { dl("kotlin") }
        libBtn("Download everything above") { dl("all") }
        libBtn("Add my own book or file") { bookPicker.launch(arrayOf("*/*")) }
        libBtn("Refresh status") { refreshLib() }
        refreshLib()

        val cgm = card(col, "Gmail address scan")
        cgm.addView(text("Reads only the headers (From, To, Cc) of your Gmail through IMAP and saves every email address on this phone. Needs 2-step verification and an " +
            "app password: Google account > Security > App passwords. Use the app password here, never your normal password. Turn on IMAP in Gmail settings. " +
            "Say \"scan my Gmail\", \"how many email addresses\" or \"email address of Ravi\".", 12f, color = C_SECONDARY).apply { setPadding(0, 0, 0, dp(6)) }, matchWrap())
        cgm.addView(box("Gmail address", Prefs.GM_USER, false), matchWrap())
        cgm.addView(box("App password (16 letters)", Prefs.GM_PASS, true), matchWrap())
        val scanBtn = text("Scan Gmail now", 13f, color = C_PRIMARY).apply {
            gravity = Gravity.CENTER; setBackgroundResource(R.drawable.bg_button); setPadding(dp(12), dp(8), dp(12), dp(8))
        }
        scanBtn.setOnClickListener {
            Toast.makeText(this, "Scanning, this can take a few minutes.", Toast.LENGTH_SHORT).show()
            LibraryJobs.gmailScan(this) { m -> runOnUiThread { Toast.makeText(this, m, Toast.LENGTH_LONG).show(); refreshLib() } }
        }
        cgm.addView(scanBtn, matchWrap().apply { topMargin = dp(6) })

        // learned skills + card file
        val cl = card(col, "Learned")
        cl.addView(button("Flowchart maker (join spots and steps into a workflow)", false) { startActivity(Intent(this, FlowActivity::class.java)) }, matchWrap())
        switch(cl, "Back up my cards every day at 4 am (Documents/Jerry cards, newest 30 days)", "cards_backup", true) { CardBackupScheduler.apply(this) }
        cl.addView(button("Back up my cards now", false) {
            Thread { val n = CardBackup.run(this); runOnUiThread { Toast.makeText(this, if (n != null) "Saved Documents/${CardBackup.FOLDER}/$n" else "Backup failed", Toast.LENGTH_LONG).show() } }.start()
        }, matchWrap())
        learnedBox = cl
        showLearned()

        // alarms
        val c4 = card(col, "Alarms (Jerry wakes you up)")
        val alarmText = text("", 14f, color = C_SECONDARY)
        fun showAlarms() {
            val l = JerryAlarms.list(this)
            alarmText.text = if (l.isEmpty()) "No alarms yet. Say \"set alarm for 6:30 am\" or add one here."
            else l.joinToString("\n") { "⏰ " + JerryAlarms.fmt(it.hour, it.minute) + if (it.repeat) "  (daily)" else "" }
        }
        c4.addView(alarmText, matchWrap())
        switch(c4, "New alarms repeat every day", "alarm_daily_new", false)
        val addBtn = text("＋ Add alarm", 14f, color = C_PRIMARY).apply {
            gravity = Gravity.CENTER; setBackgroundResource(R.drawable.bg_button)
            setPadding(dp(14), dp(9), dp(14), dp(9))
            setOnClickListener {
                TimePickerDialog(this@MainActivity, { _, h, m ->
                    JerryAlarms.add(this@MainActivity, h, m, Prefs.flag(this@MainActivity, "alarm_daily_new", false), "")
                    showAlarms()
                }, 7, 0, false).show()
            }
        }
        val clearBtn = text("Clear all", 14f, color = C_SECONDARY).apply {
            gravity = Gravity.CENTER; setPadding(dp(14), dp(9), dp(14), dp(9))
            setOnClickListener { JerryAlarms.clearAll(this@MainActivity); showAlarms() }
        }
        val btnRow = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL; setPadding(0, dp(8), 0, 0) }
        btnRow.addView(addBtn); btnRow.addView(clearBtn)
        c4.addView(btnRow, matchWrap())
        val nameBox = EditText(this).apply {
            hint = "Your name (for the wake-up greeting)"
            setText(Prefs.str(this@MainActivity, "user_name", "Sai"))
            setTextColor(C_PRIMARY); setHintTextColor(C_SECONDARY); textSize = 14f
            isSingleLine = true
            addTextChangedListener(object : TextWatcher {
                override fun afterTextChanged(e: Editable?) { Prefs.setStr(this@MainActivity, "user_name", e?.toString()?.trim().orEmpty()) }
                override fun beforeTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
                override fun onTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
            })
        }
        c4.addView(nameBox, matchWrap())
        c4.addView(text("When an alarm rings Jerry greets you, then reads the weather, messages and notifications. " +
            "Xiaomi/MIUI: allow Autostart and 'Display pop-up windows while running in background' for Jerry.", 12f, color = C_SECONDARY)
            .apply { setPadding(0, dp(6), 0, 0) }, matchWrap())
        checks.add { showAlarms() }

        // typed commands
        // skills pack 1: job and vacancy alerts
        val cj = card(col, "Job and vacancy alerts")
        cj.addView(text(Prefs.str(this, "jobwatch_last", "No alerts yet. Say: any new job alerts."), 12f, color = C_SECONDARY), matchWrap())
        switch(cj, "Look for new PSC, forensic and cyber openings every 4 hours", "jobwatch_on", false) { JobWatchScheduler.apply(this) }

        val cvi = card(col, "Live eyes and ears")
        cvi.addView(text("Live screen: Android streams the screen to Jerry (you accept once each time). Jerry waits for the screen to settle instead of fixed delays, checks that taps worked, and can find buttons it has tapped before by their looks. Say \"start live screen\" or tap below. Taps still go through accessibility.",
            12f, color = C_SECONDARY).apply { setPadding(0, 0, 0, dp(6)) }, matchWrap())
        switch(cvi, "Live eyes and ears on by default (asks to share the screen when Jerry opens; Jerry uses it for every task)", Prefs.VISION_AUTO, true) {}
        cvi.addView(button("Start live screen") { Vision.ask(this) }, matchWrap())
        cvi.addView(button("Stop live screen") { Vision.stop(this) }, matchWrap().apply { topMargin = dp(4) })
        val live = ImageView(this).apply { adjustViewBounds = true; scaleType = ImageView.ScaleType.FIT_CENTER; setBackgroundColor(0x22000000) }
        cvi.addView(live, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, dp(240)).apply { topMargin = dp(8) })
        val liveTick = object : Runnable {
            override fun run() {
                if (cvi.visibility == View.VISIBLE && Vision.on) Vision.bitmap()?.let { live.setImageBitmap(Bitmap.createScaledBitmap(it, it.width / 4, it.height / 4, true)) }
                live.postDelayed(this, 500)
            }
        }
        live.post(liveTick)
        cvi.addView(text("Reply speed: type fast, normal or patient. Fast answers sooner after you stop talking; patient waits longer for slow talkers.",
            12f, color = C_SECONDARY).apply { setPadding(0, dp(8), 0, 0) }, matchWrap())
        cvi.addView(box("Reply speed (fast / normal / patient)", Prefs.REPLY_SPEED, false), matchWrap())
        cvi.addView(text("How long Jerry waits after you stop talking, in milliseconds (for example 1200). Raise it if Jerry cuts you off after the first word; lower it for quicker answers. Empty = follow Reply speed.",
            12f, color = C_SECONDARY).apply { setPadding(0, dp(8), 0, 0) }, matchWrap())
        cvi.addView(box("Wait after I stop talking (ms, empty = automatic)", Prefs.HEAR_MS, false), matchWrap())
        cvi.addView(button("Teach Jerry by drawing (say \"teach screen\")", false) {
            Toast.makeText(this, "Say \"teach screen\" while the app you want to teach is open.", Toast.LENGTH_LONG).show()
        }, matchWrap())
        cvi.addView(button("My life timeline (photos by year)", false) { startActivity(Intent(this, TimelineActivity::class.java)) }, matchWrap())
        switch(cvi, "Auto-skip video ads (presses Skip ad in YouTube and other video apps)", Prefs.SKIP_ADS, true) {}
        switch(cvi, "Number the videos on the YouTube screen (say play video 3)", Prefs.NUMBER_VIDEOS, true) { VideoNumbers.hide() }
        switch(cvi, "See-through captions over every app (what Jerry hears and says)", Prefs.CAPTIONS, true) { Captions.reload(this) }
        cvi.addView(box("Caption position (bottom / top)", Prefs.CAPTION_POS, false), matchWrap())
        cvi.addView(box("Caption text size (11 to 30, default 17)", Prefs.CAPTION_SIZE, false), matchWrap())
        cvi.addView(button("Apply caption position and size", false) { Captions.reload(this) }, matchWrap())
        switch(cvi, "Fast end-of-speech detection (answers shortly after you stop talking)", Prefs.VAD, true) {}
        switch(cvi, "Act early on safe commands (scroll, back, volume, open an app)", Prefs.EARLY_ACT, true) {}
        cvi.addView(text("Say \"what is playing\" with the live screen on and Jerry listens to the sound an app is playing and tells you what it says. Many apps and calls block this.",
            12f, color = C_SECONDARY).apply { setPadding(0, dp(4), 0, 0) }, matchWrap())

        val cig = card(col, "Instagram control")
        cig.addView(text("Voice commands for Instagram: \"instagram reels\", \"follow all\", \"like my friends' new posts\", \"stop instagram\" and more (see the guide). Bulk actions tap as fast as they can by default. They stop at your session limit and stop at once if Instagram shows \"Try again later\". You can add pauses and rests below. Instagram's rules do not allow automation and fast, large runs can get an account limited. Leave a box empty for its default.",
            12f, color = C_SECONDARY).apply { setPadding(0, 0, 0, dp(6)) }, matchWrap())
        cig.addView(box("Session limit (actions per command, default 200)", Prefs.IG_CAP, false), matchWrap())
        cig.addView(box("Shortest pause between taps, seconds (default 0 = fastest)", Prefs.IG_MIN, false), matchWrap())
        cig.addView(box("Longest pause between taps, seconds (default 0 = fastest)", Prefs.IG_MAX, false), matchWrap())
        cig.addView(box("Rest after this many actions (default 0 = never)", Prefs.IG_BATCH, false), matchWrap())
        cig.addView(box("Rest length in minutes (default 5)", Prefs.IG_REST, false), matchWrap())
        cig.addView(button("Show what Jerry did on Instagram", false) { Toast.makeText(this, IgBulk.logText(this), Toast.LENGTH_LONG).show() }, matchWrap())
        cig.addView(button("Forget who was already followed", false) { IgBulk.clearMemory(this); Toast.makeText(this, "Cleared.", Toast.LENGTH_SHORT).show() }, matchWrap())

        val cpay = card(col, "Payment pause (Google Pay, PhonePe, bank apps)")
        cpay.addView(text("Google Pay and many bank apps refuse to open while any accessibility service is on. With this switch on, Jerry turns its own screen access off when one of these apps opens, and shows a notification button to turn it back on. You can also say \"screen access on\". Flowcharts and screen control do not work while it is off.",
            12f, color = C_SECONDARY).apply { setPadding(0, 0, 0, dp(6)) }, matchWrap())
        switch(cpay, "Pause screen access while a payment app is open", Prefs.PAY_PAUSE, false) {}
        cpay.addView(box("Apps (package names, comma separated; blank = Google Pay, PhonePe, Paytm, BHIM, SBI, HDFC, ICICI, Axis, Kotak)", Prefs.PAY_APPS, false), matchWrap())
        val payState = text(if (PaymentPause.hasSecure(this)) "One-time permission: granted. Jerry can turn itself back on." else
            "One-time permission: not granted yet. Jerry can switch itself off, but turning it back on needs you (the notification button opens Android's accessibility settings). To let Jerry do it, connect the phone to a computer once and run:\n" + PaymentPause.ADB +
            "\n(On Xiaomi first turn on USB debugging (Security settings) in Developer options.)", 12f, color = C_SECONDARY).apply { setPadding(0, dp(4), 0, dp(4)) }
        cpay.addView(payState, matchWrap())
        cpay.addView(button("Copy the adb command", false) {
            (getSystemService(CLIPBOARD_SERVICE) as android.content.ClipboardManager).setPrimaryClip(android.content.ClipData.newPlainText("adb", PaymentPause.ADB))
            Toast.makeText(this, "Copied.", Toast.LENGTH_SHORT).show()
        }, matchWrap())
        cpay.addView(button("Turn screen access on now", false) {
            if (!PaymentPause.enable(this)) startActivity(Intent(android.provider.Settings.ACTION_ACCESSIBILITY_SETTINGS))
        }, matchWrap())

        val cpc = card(col, "PC sync (Jerry for Windows)")
        cpc.addView(text("Open Jerry PC and say \"sync with phone\" there to see its address and token. Phone and PC must be on the same Wi-Fi. Then say \"sync with pc\" here. Learning items and astrology profiles are merged; logins never leave a device.",
            12f, color = C_SECONDARY).apply { setPadding(0, 0, 0, dp(6)) }, matchWrap())
        cpc.addView(box("PC address (for example 192.168.1.20)", "pc_host", false), matchWrap())
        cpc.addView(box("Port (default 8765)", "pc_port", false), matchWrap())
        cpc.addView(box("Token", "pc_token", true), matchWrap())
        cpc.addView(text(Prefs.str(this, "pc_last", "Not synced yet."), 12f, color = C_SECONDARY).apply { setPadding(0, dp(4), 0, 0) }, matchWrap())
        cpc.addView(button("Sync now") { JerryService.runText(this, "sync with pc") }, matchWrap().apply { topMargin = dp(6) })

        val cjh = card(col, "Job hunt (Naukri, LinkedIn, Indeed, Apna)")
        cjh.addView(button("Choose the resume to upload", false) { startActivity(Intent(this, ResumePickActivity::class.java)) }, matchWrap())
        cjh.addView(text("Say \"apply for jobs\". Jerry refreshes your resume on Naukri, then applies to beginner cyber security and digital forensic roles in the Naukri, LinkedIn, Indeed and Apna apps (say \"apply on Indeed\" or \"apply on Apna\" for one). Keep the phone unlocked.",
            12f, color = C_SECONDARY).apply { setPadding(0, 0, 0, dp(6)) }, matchWrap())
        cjh.addView(text(Prefs.str(this, "jobhunt_last", "No run yet."), 12f, color = C_SECONDARY), matchWrap())
        cjh.addView(box("Applications per site per run (default 8)", "jobhunt_max", false), matchWrap())
        switch(cjh, "Do it every day at 9 am", "jobhunt_daily", false) { JobHuntScheduler.apply(this) }
        cjh.addView(button("Run now") { JerryService.runText(this, "apply for jobs") }, matchWrap().apply { topMargin = dp(6) })

        // v1.10: resume editor
        val resCard = card(col, "Resume editor")
        val rj = ResumeManager.load(this)
        fun rl(t: String) = resCard.addView(text(t, 12f, color = C_SECONDARY).apply { setPadding(0, dp(8), 0, 0) }, matchWrap())
        fun rf(hint: String, v: String, lines: Int = 1) = field(hint, v, lines).also { resCard.addView(it, matchWrap()) }
        fun rArr(k: String, sep: String) = rj.optJSONArray(k)?.let { a -> (0 until a.length()).joinToString(sep) { a.getString(it) } } ?: ""
        rl("Contact and headline")
        val rName = rf("Full name", rj.optString("name")); val rTitle = rf("Headline / target role", rj.optString("title"))
        val rMail = rf("Email", rj.optString("email")); val rPhone = rf("Phone", rj.optString("phone")); val rLoc = rf("Location", rj.optString("location"))
        rl("Summary (3 to 4 lines)"); val rSum = rf("Summary", rj.optString("summary"), 5)
        rl("Skills, separated by commas"); val rSk = rf("Skills", rArr("skills", ", "), 3)
        rl("Experience, one line each"); val rEx = rf("Experience", rArr("experience", "\n"), 5)
        rl("Education, one line each"); val rEd = rf("Education", rArr("education", "\n"), 4)
        rl("Projects and certifications, one line each"); val rPr = rf("Projects", rArr("projects", "\n"), 4)
        val rrow = LinearLayout(this).apply { setPadding(0, dp(8), 0, dp(4)) }
        fun rLines(e: EditText) = org.json.JSONArray(e.text.toString().split("\n").map { it.trim() }.filter { it.isNotEmpty() })
        fun saveResume() {
            val j = ResumeManager.load(this)
            j.put("name", rName.text.toString().trim()); j.put("title", rTitle.text.toString().trim()); j.put("email", rMail.text.toString().trim())
            j.put("phone", rPhone.text.toString().trim()); j.put("location", rLoc.text.toString().trim()); j.put("summary", rSum.text.toString().trim())
            j.put("skills", org.json.JSONArray(rSk.text.toString().split(",").map { it.trim() }.filter { it.isNotEmpty() }))
            j.put("experience", rLines(rEx)); j.put("education", rLines(rEd)); j.put("projects", rLines(rPr))
            ResumeManager.update(this, j)
        }
        rrow.addView(button("Save") { saveResume(); Toast.makeText(this, "Resume saved.", Toast.LENGTH_SHORT).show() })
        rrow.addView(button("Save and make PDF", false) {
            saveResume()
            val r = ResumeManager.exportPdf(this)
            Toast.makeText(this, if (r != null) "PDF saved in Downloads." else "Could not make the PDF.", Toast.LENGTH_LONG).show()
        })
        resCard.addView(rrow, matchWrap())

        // v1.8: Device Owner / root, updates, relay calls
        val cp = card(col, "Device power and updates")
        val statusTv = text(Priv.status(this), 12f, color = C_SECONDARY)
        cp.addView(statusTv, matchWrap())
        val prow = LinearLayout(this).apply { setPadding(0, dp(8), 0, dp(4)) }
        prow.addView(button("Refresh") { Thread { val st = Priv.status(this); runOnUiThread { statusTv.text = st } }.start() })
        prow.addView(button("Grant permissions", false) {
            val r = Priv.grantOwnPermissions(this); Toast.makeText(this, r.second, Toast.LENGTH_LONG).show()
        })
        cp.addView(prow, matchWrap())
        cp.addView(button("Release Device Owner (safety)", false) {
            AlertDialog.Builder(this).setTitle("Release Device Owner?")
                .setMessage("Jerry loses silent installs and lock/reboot control, and can be uninstalled normally.")
                .setPositiveButton("Release") { _, _ ->
                    Toast.makeText(this, if (Priv.release(this)) "Released." else "Jerry was not Device Owner.", Toast.LENGTH_LONG).show()
                    statusTv.text = Priv.status(this)
                }.setNegativeButton("Cancel", null).show()
        }, matchWrap())
        cp.addView(text("Focus mode apps (comma separated package names)", 12f, color = C_SECONDARY).apply { setPadding(0, dp(10), 0, 0) }, matchWrap())
        val focusBox = field("com.instagram.android,...", Prefs.str(this, "focus_pkgs", Priv.focusList(this).joinToString(",")))
        cp.addView(focusBox, matchWrap())
        cp.addView(text("Telegram X call button names (comma separated, if yours differ)", 12f, color = C_SECONDARY).apply { setPadding(0, dp(10), 0, 0) }, matchWrap())
        val tgBox = field("Voice call,Call,Audio call", Prefs.str(this, "tg_call_labels", "Voice call,Call,Audio call"))
        cp.addView(tgBox, matchWrap())
        cp.addView(text("Update address (a JSON file you host, see README)", 12f, color = C_SECONDARY).apply { setPadding(0, dp(10), 0, 0) }, matchWrap())
        val urlBox = field("https://raw.githubusercontent.com/.../update.json", Prefs.str(this, AutoUpdate.KEY_URL, ""))
        cp.addView(urlBox, matchWrap())
        switch(cp, "Install updates automatically at night (needs Device Owner)", AutoUpdate.KEY_AUTO, false)
        switch(cp, "Play voice replies when I unlock the phone", "relay_unlock_play", true)
        cp.addView(button("Save") {
            Prefs.setStr(this, "focus_pkgs", focusBox.text.toString().trim())
            Prefs.setStr(this, "tg_call_labels", tgBox.text.toString().trim().ifBlank { "Voice call,Call,Audio call" })
            Prefs.setStr(this, AutoUpdate.KEY_URL, urlBox.text.toString().trim())
            UpdateScheduler.apply(this)
            Toast.makeText(this, "Saved.", Toast.LENGTH_SHORT).show()
        }, matchWrap())

        val c5 = card(col, "Type a command")
        val cmdBox = EditText(this).apply {
            hint = "Type a command, e.g. open youtube"
            setTextColor(C_PRIMARY); setHintTextColor(C_SECONDARY); textSize = 14f
            isSingleLine = true
            imeOptions = android.view.inputmethod.EditorInfo.IME_ACTION_SEND
        }
        fun runTyped() {
            val t = cmdBox.text.toString().trim()
            if (t.isNotEmpty()) { JerryService.runText(this, t); cmdBox.setText("") }
        }
        cmdBox.setOnEditorActionListener { _, _, _ -> runTyped(); true }
        c5.addView(cmdBox, matchWrap())
        val runBtn = text("Run", 14f, color = C_PRIMARY).apply {
            gravity = Gravity.CENTER; setBackgroundResource(R.drawable.bg_button)
            setPadding(dp(16), dp(9), dp(16), dp(9)); setOnClickListener { runTyped() }
        }
        val row5 = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL; setPadding(0, dp(8), 0, dp(8)) }
        row5.addView(runBtn)
        c5.addView(row5, matchWrap())

        col.addView(text("Emails and messages are always confirmed before sending. " +
            "Say yes / അതെ to go ahead, no / വേണ്ട to cancel.", 12f, color = C_SECONDARY).apply { setPadding(dp(4), dp(14), dp(4), 0) }, matchWrap())

        val scroll = ScrollView(this).apply { isFillViewport = true; fitsSystemWindows = true; addView(col) }
        setContentView(scroll)
        paintChips()
    }

    // ------------------------------------------------------------ Learned section
    private var learnedBox: LinearLayout? = null

    private val zipPicker = registerForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri == null) return@registerForActivityResult
        val ok = try {
            contentResolver.openInputStream(uri)?.use { i -> GitHubSync.pickedZip(this).outputStream().use { o -> i.copyTo(o) } }; true
        } catch (_: Exception) { false }
        if (!ok) { Toast.makeText(this, "Could not read that file.", Toast.LENGTH_LONG).show(); return@registerForActivityResult }
        Toast.makeText(this, "Pushing to GitHub...", Toast.LENGTH_SHORT).show()
        GitHubSync.start(this, "picked") { m -> runOnUiThread { Toast.makeText(this, m, Toast.LENGTH_LONG).show() } }
    }
    private val bookPicker = registerForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { uris ->
        Thread {
            for (u in uris) {
                while (LibraryJobs.busy()) Thread.sleep(400)
                LibraryJobs.addFile(applicationContext, u) { m -> runOnUiThread { Toast.makeText(this, m, Toast.LENGTH_LONG).show() } }
                Thread.sleep(300)
            }
        }.also { it.isDaemon = true }.start()
    }
    private val exportLauncher = registerForActivityResult(ActivityResultContracts.CreateDocument("application/json")) { uri ->
        if (uri == null) return@registerForActivityResult
        try {
            contentResolver.openOutputStream(uri)?.use { it.write(Brain.exportCard().toByteArray(Charsets.UTF_8)) }
            Toast.makeText(this, "Card saved.", Toast.LENGTH_SHORT).show()
        } catch (_: Exception) { Toast.makeText(this, "Could not save the card.", Toast.LENGTH_LONG).show() }
    }
    private val importLauncher = registerForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri == null) return@registerForActivityResult
        val msg = try {
            val t = contentResolver.openInputStream(uri)?.use { String(it.readBytes(), Charsets.UTF_8) } ?: ""
            Brain.importCard(t)
        } catch (_: Exception) { "Could not read that file." }
        Toast.makeText(this, msg, Toast.LENGTH_LONG).show()
        showLearned()
    }

    private fun button(label: String, primary: Boolean = true, onClick: () -> Unit) =
        text(label, 14f, color = if (primary) C_PRIMARY else C_SECONDARY).apply {
            gravity = Gravity.CENTER; setPadding(dp(14), dp(9), dp(14), dp(9))
            if (primary) setBackgroundResource(R.drawable.bg_button)
            setOnClickListener { onClick() }
        }

    private fun ruleSummary(r: JSONObject?): String {
        if (r == null || r.length() == 0) return "No conditions: works anywhere, any time."
        val p = ArrayList<String>()
        r.optJSONArray("apps")?.takeIf { it.length() > 0 }?.let { a -> p.add("in " + (0 until a.length()).joinToString(", ") { a.getString(it) }) }
        when (r.optString("media")) { "playing" -> p.add("while media plays"); "idle" -> p.add("when nothing plays") }
        if (r.optString("from").isNotBlank() && r.optString("to").isNotBlank()) p.add("${r.optString("from")}–${r.optString("to")}")
        if (r.optInt("battery_below") > 0) p.add("battery below ${r.optInt("battery_below")}%")
        r.optJSONArray("days")?.takeIf { it.length() > 0 }?.let { a -> p.add((0 until a.length()).joinToString(" ") { DAYS[a.getInt(it).coerceIn(0, 6)] }) }
        if (!r.optBoolean("enabled", true)) p.add("(switched off)")
        return "Only " + p.joinToString(", ") + "."
    }

    private val DAYS = listOf("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

    private fun showLearned() {
        val box = learnedBox ?: return
        box.removeAllViews()
        box.addView(text("Learned", 15f, bold = true, color = ContextCompat.getColor(this, R.color.accent_cyan)).apply { setPadding(0, 0, 0, dp(8)) })
        box.addView(text("Teach Jerry a phrase, the commands it runs (in order) and the rules when it may run. " +
            "Jerry also adds phrases here when you explain something it asked about.", 12f, color = C_SECONDARY)
            .apply { setPadding(0, 0, 0, dp(6)) }, matchWrap())
        val arr = try { JSONArray(Brain.skillsJson()) } catch (_: Exception) { JSONArray() }
        if (arr.length() == 0) box.addView(text("Nothing learned yet.", 14f, color = C_SECONDARY), matchWrap())
        for (i in 0 until arr.length()) {
            val sk = arr.getJSONObject(i)
            val name = sk.optString("name")
            val ph = sk.optJSONArray("phrases") ?: JSONArray()
            val cm = sk.optJSONArray("commands") ?: JSONArray()
            val item = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(0, dp(8), 0, dp(8)) }
            item.addView(text(name, 15f, bold = true, color = C_PRIMARY))
            item.addView(text("Say: " + (0 until ph.length()).joinToString(" / ") { ph.getString(it) }, 12f, color = C_SECONDARY))
            item.addView(text("Does: " + (0 until cm.length()).joinToString("  →  ") { cm.getString(it) }, 12f, color = C_SECONDARY))
            item.addView(text("Rules: " + ruleSummary(sk.optJSONObject("rules")), 12f, color = C_SECONDARY))
            val br = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL }
            br.addView(button("Edit / Rules") { editSkill(sk) })
            br.addView(button("Delete", false) {
                AlertDialog.Builder(this).setMessage("Delete \"$name\"?")
                    .setPositiveButton("Delete") { _, _ -> Brain.skillDelete(name); showLearned() }
                    .setNegativeButton("Keep", null).show()
            })
            item.addView(br)
            box.addView(item, matchWrap())
        }
        addTaught(box)
        val bottom = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL; setPadding(0, dp(8), 0, 0) }
        bottom.addView(button("＋ Teach Jerry") { editSkill(null) })
        bottom.addView(button("Export card", false) { exportLauncher.launch("jerry-card.json") })
        bottom.addView(button("Load card", false) { importLauncher.launch(arrayOf("application/json", "text/plain", "*/*")) })
        box.addView(bottom, matchWrap())
    }

    private fun toast(m: String) = Toast.makeText(this, m, Toast.LENGTH_SHORT).show()

    /** What Jerry learned from "let's learn" and mark mode: marked spots, taught buttons, workflows, spoken shortcuts. */
    private fun addTaught(box: LinearLayout) {
        box.addView(text("Taught buttons and marked spots", 15f, bold = true, color = ContextCompat.getColor(this, R.color.accent_cyan))
            .apply { setPadding(0, dp(14), 0, dp(4)) })
        box.addView(text("Made with \"mark mode\" and \"let's learn\". Rename, delete, or re-mark a spot that moved.", 12f, color = C_SECONDARY)
            .apply { setPadding(0, 0, 0, dp(6)) }, matchWrap())
        val ov = SwitchCompat(this).apply {
            text = "Marked names come before other commands"; textSize = 14f; setTextColor(C_PRIMARY)
            isChecked = Brain.teachOverride()
            setOnCheckedChangeListener { _, v -> Brain.teachOverride(if (v) "1" else "0") }
        }
        box.addView(ov, matchWrap())
        box.addView(text("On: saying a taught name, or \"click <name>\", always taps it, even if another command uses the same word (like capture).", 12f, color = C_SECONDARY)
            .apply { setPadding(0, 0, 0, dp(6)) }, matchWrap())
        val rows = try { JSONArray(Brain.teachList()) } catch (_: Exception) { JSONArray() }
        if (rows.length() == 0) box.addView(text("Nothing taught yet. Say \"mark mode\" or \"let's learn\".", 14f, color = C_SECONDARY), matchWrap())
        for (i in 0 until rows.length()) {
            val r = rows.getJSONObject(i)
            val kind = r.optString("kind"); val label = r.optString("label"); val pkg = r.optString("pkg")
            val appName = if (pkg.isNotBlank() && pkg != "-") Apps.label(this, pkg).ifBlank { pkg } else ""
            val item = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(0, dp(8), 0, dp(8)) }
            item.addView(text(label, 15f, bold = true, color = C_PRIMARY))
            item.addView(text(r.optString("detail") + if (appName.isNotBlank()) " · $appName" else "", 12f, color = C_SECONDARY))
            val br = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL }
            br.addView(button("Rename") {
                val f = field("New name", label)
                AlertDialog.Builder(this).setTitle("Rename").setView(f)
                    .setPositiveButton("Save") { _, _ -> if (!Brain.teachRename(kind, label, f.text.toString().trim())) toast("Couldn't rename that."); showLearned() }
                    .setNegativeButton("Cancel", null).show()
            })
            if (kind == "flow") {
                br.addView(button("Run", false) { JerryService.runText(this, "run workflow $label") })
                br.addView(button("Edit", false) { startActivity(Intent(this, FlowActivity::class.java).putExtra("edit", label)) })
            }
            if (r.optBoolean("remark")) {
                br.addView(button("Show", false) { showMark(label, pkg) })
                br.addView(button("Re-mark", false) { remark(label) })
            }
            br.addView(button("Delete", false) {
                AlertDialog.Builder(this).setMessage("Delete \"$label\"?")
                    .setPositiveButton("Delete") { _, _ -> Brain.teachDelete(kind, label); showLearned() }
                    .setNegativeButton("Keep", null).show()
            })
            item.addView(br)
            box.addView(item, matchWrap())
        }
    }

    /** Open the app the spot belongs to and draw where the spot is, so you can check it. */
    private fun showMark(label: String, pkg: String) {
        val svc = JerryAccessibilityService.instance
        if (svc == null) { toast("Turn on Jerry's screen access first."); return }
        if (pkg.isNotBlank() && pkg != "-") packageManager.getLaunchIntentForPackage(pkg)?.let { startActivity(it.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK)) }
        android.os.Handler(mainLooper).postDelayed({
            JerryAccessibilityService.instance?.let { MarkOverlay.show(it, JSONArray(Brain.teachMarks(label))) }
        }, 1800)
    }

    /** Open the app the spot belongs to, then show the mark layer: your next tap replaces the saved spot. */
    private fun remark(label: String) {
        val svc = JerryAccessibilityService.instance
        if (svc == null) { toast("Turn on Jerry's screen access first."); return }
        val pkg = Brain.teachRemark(label)
        if (pkg.isEmpty()) { toast("That has no marked spot."); return }
        if (pkg != "-") packageManager.getLaunchIntentForPackage(pkg)?.let { startActivity(it.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK)) }
        toast("Move the dot onto the new spot for \"$label\", then press MARK HERE.")
        android.os.Handler(mainLooper).postDelayed({ JerryAccessibilityService.instance?.let { MarkOverlay.start(it) } }, 1800)
    }

    private fun field(hint: String, value: String, lines: Int = 1) = EditText(this).apply {
        this.hint = hint; setText(value); textSize = 14f
        setTextColor(C_PRIMARY); setHintTextColor(C_SECONDARY)
        if (lines == 1) isSingleLine = true else { minLines = lines; gravity = Gravity.TOP }
    }

    private fun editSkill(sk: JSONObject?) {
        val oldName = sk?.optString("name").orEmpty()
        val ph = sk?.optJSONArray("phrases") ?: JSONArray()
        val cm = sk?.optJSONArray("commands") ?: JSONArray()
        val rules = sk?.optJSONObject("rules") ?: JSONObject()
        val apps = rules.optJSONArray("apps") ?: JSONArray()
        val days = rules.optJSONArray("days") ?: JSONArray()
        val fName = field("Name, e.g. Night mode", oldName)
        val fPhr = field("Phrases to say, one per line", (0 until ph.length()).joinToString("\n") { ph.getString(it) }, 2)
        val fCmd = field("Commands to run, one per line (in order)", (0 until cm.length()).joinToString("\n") { cm.getString(it) }, 3)
        val fApps = field("Only in apps (keys, comma separated: youtube, hotstar, gmail…)", (0 until apps.length()).joinToString(", ") { apps.getString(it) })
        val media = arrayOf("any", "playing", "idle")
        var mediaSel = media.indexOf(rules.optString("media", "any")).coerceAtLeast(0)
        val bMedia = button("Media: " + media[mediaSel]) { }
        bMedia.setOnClickListener { mediaSel = (mediaSel + 1) % 3; bMedia.text = "Media: " + media[mediaSel] }
        val fFrom = field("From time (HH:MM, optional)", rules.optString("from"))
        val fTo = field("To time (HH:MM, optional)", rules.optString("to"))
        val fBat = field("Only when battery below % (optional)", if (rules.optInt("battery_below") > 0) rules.optInt("battery_below").toString() else "")
        fBat.inputType = android.text.InputType.TYPE_CLASS_NUMBER
        val fDays = field("Days (Mon, Tue… optional)", (0 until days.length()).joinToString(", ") { DAYS[days.getInt(it).coerceIn(0, 6)] })
        val sw = SwitchCompat(this).apply { text = "Enabled"; setTextColor(C_PRIMARY); isChecked = rules.optBoolean("enabled", true) }
        val form = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(20), dp(8), dp(20), 0) }
        form.addView(fName); form.addView(fPhr); form.addView(fCmd)
        form.addView(text("Rules and conditions", 14f, bold = true, color = ContextCompat.getColor(this, R.color.accent_cyan)).apply { setPadding(0, dp(12), 0, 0) })
        form.addView(fApps); form.addView(bMedia); form.addView(fFrom); form.addView(fTo); form.addView(fBat); form.addView(fDays); form.addView(sw)
        AlertDialog.Builder(this).setTitle(if (sk == null) "Teach Jerry" else "Edit skill")
            .setView(ScrollView(this).apply { addView(form) })
            .setPositiveButton("Save") { _, _ ->
                fun lines(e: EditText) = JSONArray(e.text.toString().split('\n').map { it.trim() }.filter { it.isNotEmpty() })
                val r = JSONObject()
                val appList = fApps.text.toString().split(',').map { it.trim().lowercase() }.filter { it.isNotEmpty() }
                if (appList.isNotEmpty()) r.put("apps", JSONArray(appList))
                if (mediaSel != 0) r.put("media", media[mediaSel])
                val f = fFrom.text.toString().trim(); val t = fTo.text.toString().trim()
                if (f.isNotEmpty() && t.isNotEmpty()) { r.put("from", f); r.put("to", t) }
                fBat.text.toString().trim().toIntOrNull()?.let { if (it > 0) r.put("battery_below", it) }
                val dl = fDays.text.toString().split(',', ' ').map { it.trim().take(3).lowercase() }.filter { it.isNotEmpty() }
                    .mapNotNull { d -> DAYS.indexOfFirst { it.lowercase() == d }.takeIf { it >= 0 } }
                if (dl.isNotEmpty()) r.put("days", JSONArray(dl))
                if (!sw.isChecked) r.put("enabled", false)
                val data = JSONObject().put("name", fName.text.toString().trim()).put("phrases", lines(fPhr))
                    .put("commands", lines(fCmd)).put("rules", r)
                val err = Brain.skillSave(data.toString(), oldName)
                if (err.isNotEmpty()) Toast.makeText(this, err, Toast.LENGTH_LONG).show()
                showLearned()
            }
            .setNegativeButton("Cancel", null).show()
    }

    // ------------------------------------------------------------ actions
    private fun toggle() {
        if (JerryService.instance != null) { JerryService.stop(this); return }
        if (!has(Manifest.permission.RECORD_AUDIO)) {
            ActivityCompat.requestPermissions(this, arrayOf(Manifest.permission.RECORD_AUDIO), 1)
            return
        }
        JerryService.start(this)
    }

    private fun openSettings(action: String, uri: String? = null) {
        try {
            startActivity(Intent(action).apply { if (uri != null) data = Uri.parse(uri) })
        } catch (_: Exception) {
            try { startActivity(Intent(Settings.ACTION_SETTINGS)) } catch (_: Exception) {}
        }
    }

    private fun a11yOn(): Boolean {
        val s = Settings.Secure.getString(contentResolver, Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES) ?: return false
        val me = ComponentName(this, JerryAccessibilityService::class.java)
        return s.split(':').any { ComponentName.unflattenFromString(it) == me }
    }

    override fun onRequestPermissionsResult(code: Int, perms: Array<out String>, res: IntArray) {
        super.onRequestPermissionsResult(code, perms, res)
        refresh()
    }

    // ------------------------------------------------------------ lifecycle / rendering
    override fun onStart() { super.onStart(); JerryBus.subscribe(render); renderState() }
    override fun onStop() { JerryBus.unsubscribe(render); super.onStop() }
    override fun onResume() {
        super.onResume(); refresh(); handler.postDelayed({ refresh() }, 1500)
        // Live eyes are on by default: ask Android once per app start (it needs your tap each time).
        if (!askedLive && !Vision.on && Prefs.flag(this, Prefs.VISION_AUTO, true)) {
            askedLive = true
            handler.postDelayed({ if (!Vision.on) Vision.ask(this) }, 1200)
        }
    }
    private var askedLive = false

    private fun refresh() { for (c in checks) c() }

    private fun renderState() {
        status.text = when (JerryBus.state) {
            JState.IDLE -> "Tap the orb to start"
            JState.LISTENING -> "Listening…  speak any time"
            JState.THINKING -> "Thinking…"
            JState.SPEAKING -> "Jerry is speaking…"
        }
        val lines = synchronized(JerryBus.history) { ArrayList(JerryBus.history) }
        val live = if (JerryBus.state == JState.LISTENING && JerryBus.heard.isNotBlank()) listOf("…${JerryBus.heard}") else emptyList()
        val all = lines + live
        convo.text = if (all.isEmpty()) "Nothing yet. Tap the orb and talk." else all.joinToString("\n\n")
    }

    private fun paintChips() {
        val cur = Prefs.lang(this)
        for ((k, v) in chips) v.setBackgroundResource(if (k == cur) R.drawable.bg_chip_on else R.drawable.bg_chip_off)
    }

    // ------------------------------------------------------------ tiny view helpers
    private val C_PRIMARY get() = ContextCompat.getColor(this, R.color.text_primary)
    private val C_SECONDARY get() = ContextCompat.getColor(this, R.color.text_secondary)

    private fun matchWrap() = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)

    private fun text(s: String, size: Float, bold: Boolean = false, color: Int = 0xFFFFFFFF.toInt()) =
        TextView(this).apply {
            text = s; textSize = size; setTextColor(color)
            if (bold) setTypeface(typeface, Typeface.BOLD)
        }

    /** A section: tap the title to expand or collapse it. The returned layout is the content; callers add their views to it as before.
     *  Only one section stays open at a time and the last one opened is remembered. */
    private val sections = ArrayList<Triple<String, LinearLayout, TextView>>()
    private fun card(parent: LinearLayout, title: String): LinearLayout {
        val outer = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundResource(R.drawable.bg_glass)
            setPadding(dp(16), dp(2), dp(16), dp(2))
        }
        val body = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(0, 0, 0, dp(12)) }
        val head = text("▸  $title", 15f, bold = true, color = ContextCompat.getColor(this, R.color.accent_cyan)).apply { setPadding(0, dp(14), 0, dp(14)) }
        fun paint(open: Boolean) { body.visibility = if (open) View.VISIBLE else View.GONE; head.text = (if (open) "▾  " else "▸  ") + title }
        val key = "sec_open"
        paint(Prefs.str(this, key, "") == title)
        head.setOnClickListener {
            val open = body.visibility != View.VISIBLE
            if (open) for ((t, b, h) in sections) { b.visibility = View.GONE; h.text = "▸  $t" }
            paint(open)
            Prefs.setStr(this, key, if (open) title else "")
        }
        sections.add(Triple(title, body, head))
        outer.addView(head)
        outer.addView(body)
        parent.addView(outer, matchWrap().apply { topMargin = dp(10) })
        return body
    }

    private fun row(card: LinearLayout, title: String, sub: String, ok: () -> Boolean, onClick: () -> Unit) {
        val r = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL; setPadding(0, dp(7), 0, dp(7)) }
        val left = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        left.addView(text(title, 15f, color = C_PRIMARY))
        left.addView(text(sub, 12f, color = C_SECONDARY))
        val btn = text("", 13f, color = C_PRIMARY).apply {
            gravity = Gravity.CENTER; setPadding(dp(14), dp(7), dp(14), dp(7)); setOnClickListener { onClick() }
        }
        r.addView(left, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        r.addView(btn)
        card.addView(r, matchWrap())
        checks.add {
            if (ok()) {
                btn.text = "✓ On"; btn.setTextColor(ContextCompat.getColor(this, R.color.ok_green)); btn.background = null
            } else {
                btn.text = "Enable"; btn.setTextColor(C_PRIMARY); btn.setBackgroundResource(R.drawable.bg_button)
            }
        }
    }

    private fun switch(card: LinearLayout, label: String, key: String, def: Boolean, after: (() -> Unit)? = null) {
        val sw = SwitchCompat(this).apply {
            text = label; textSize = 14f; setTextColor(C_PRIMARY)
            isChecked = Prefs.flag(this@MainActivity, key, def)
            setPadding(0, dp(6), 0, dp(6))
            setOnCheckedChangeListener { _, v -> Prefs.setFlag(this@MainActivity, key, v); after?.invoke() }
        }
        card.addView(sw, matchWrap())
    }
}
