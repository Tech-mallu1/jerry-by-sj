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
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import androidx.appcompat.widget.SwitchCompat
import androidx.core.app.ActivityCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat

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
        row(c2, "Location (weather)", "Rain and thunderstorm alerts for where you are", {
            has(Manifest.permission.ACCESS_COARSE_LOCATION)
        }) { ActivityCompat.requestPermissions(this, arrayOf(Manifest.permission.ACCESS_COARSE_LOCATION), 3) }
        row(c2, "Camera", "Jerry's own camera: photo, selfie, switch, video", { has(Manifest.permission.CAMERA) }) {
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
        switch(c3, "Ask before tapping on screen", Prefs.CONFIRM_SCREEN, true)
        switch(c3, "Silence the mic beeps", Prefs.SILENT_MIC, true)
        switch(c3, "While a video plays, wait for \"hey Jerry\"", Prefs.MEDIA_WAKE, true)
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

        // typed commands + learned skills
        val c5 = card(col, "Type a command / Teach Jerry")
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
        val skillBox = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        fun showSkills() {
            skillBox.removeAllViews()
            val l = Skills.all(this)
            if (l.isEmpty()) { skillBox.addView(text("No skills yet.", 13f, color = C_SECONDARY), matchWrap()); return }
            for (sk in l) {
                val row = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL; setPadding(0, dp(4), 0, dp(4)) }
                row.addView(text("• " + sk.name + "  (" + sk.steps.length() + " steps)", 13f, color = C_SECONDARY),
                    LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
                row.addView(text("Delete", 13f, color = C_PRIMARY).apply {
                    setPadding(dp(14), dp(8), dp(14), dp(8))
                    setOnClickListener { Skills.remove(this@MainActivity, sk.name); showSkills() }
                })
                skillBox.addView(row, matchWrap())
            }
        }
        val runBtn = text("Run", 14f, color = C_PRIMARY).apply {
            gravity = Gravity.CENTER; setBackgroundResource(R.drawable.bg_button)
            setPadding(dp(16), dp(9), dp(16), dp(9)); setOnClickListener { runTyped() }
        }
        val learnBtn = text("Start learning", 14f, color = C_PRIMARY).apply {
            gravity = Gravity.CENTER; setPadding(dp(16), dp(9), dp(16), dp(9))
            setOnClickListener { JerryService.runText(this@MainActivity, "learning mode") }
        }
        val row5 = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL; setPadding(0, dp(8), 0, dp(8)) }
        row5.addView(runBtn); row5.addView(learnBtn)
        c5.addView(row5, matchWrap())
        c5.addView(skillBox, matchWrap())
        c5.addView(text("Teach: say or type \"learning mode\", do the steps on your phone, say \"done learning\", then give it a name. " +
            "Later say or type that name and Jerry repeats the steps. Tap Delete to remove one, or say \"delete skill <name>\".", 12f, color = C_SECONDARY)
            .apply { setPadding(0, dp(6), 0, 0) }, matchWrap())
        checks.add { showSkills() }

        col.addView(text("Jerry always asks you to confirm before it sends, calls or taps. " +
            "Say yes / അതെ to go ahead, no / വേണ്ട to cancel.", 12f, color = C_SECONDARY).apply { setPadding(dp(4), dp(14), dp(4), 0) }, matchWrap())

        val scroll = ScrollView(this).apply { isFillViewport = true; fitsSystemWindows = true; addView(col) }
        setContentView(scroll)
        paintChips()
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
    override fun onResume() { super.onResume(); refresh(); handler.postDelayed({ refresh() }, 1500) }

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

    private fun card(parent: LinearLayout, title: String): LinearLayout {
        val c = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundResource(R.drawable.bg_glass)
            setPadding(dp(16), dp(14), dp(16), dp(14))
        }
        c.addView(text(title, 15f, bold = true, color = ContextCompat.getColor(this, R.color.accent_cyan)).apply { setPadding(0, 0, 0, dp(8)) })
        parent.addView(c, matchWrap().apply { topMargin = dp(14) })
        return c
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
