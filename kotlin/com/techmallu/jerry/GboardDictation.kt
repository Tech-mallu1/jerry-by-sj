package com.techmallu.jerry

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.provider.Settings
import android.text.Editable
import android.text.TextWatcher
import android.view.Gravity
import android.view.ViewGroup
import android.view.WindowManager
import android.view.inputmethod.InputMethodManager
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.TextView

/**
 * Hearing through Gboard's own voice typing (experimental, Settings > "Hear me with the Gboard mic").
 * A small see-through screen with a text box opens, the keyboard comes up, Jerry presses Gboard's mic key through the accessibility
 * service, and what Gboard types is the sentence. When the text stops changing for a moment it is handed to Jerry.
 * If the mic key can't be found, [listen] answers null and Jerry uses his normal ears instead.
 */
object GboardDictation {
    @Volatile private var cb: ((String?) -> Unit)? = null

    fun available(ctx: Context): Boolean {
        val ime = Settings.Secure.getString(ctx.contentResolver, Settings.Secure.DEFAULT_INPUT_METHOD) ?: ""
        return ime.contains("com.google.android.inputmethod.latin") && JerryAccessibilityService.instance != null && Settings.canDrawOverlays(ctx)
    }

    fun listen(ctx: Context, onResult: (String?) -> Unit) {
        cb = onResult
        try {
            ctx.startActivity(Intent(ctx, DictateActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_NO_ANIMATION))
        } catch (_: Throwable) { deliver(null) }
    }

    fun deliver(text: String?) { val c = cb; cb = null; c?.invoke(text) }
}

class DictateActivity : Activity() {
    private val h = Handler(Looper.getMainLooper())
    private lateinit var box: EditText
    private var micPressed = false
    private var pressedAt = 0L
    private var changedAt = 0L
    private var born = 0L
    private var done = false

    private val micLabels = listOf("voice typing", "voice input", "microphone", "dictat")

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        born = SystemClock.uptimeMillis()
        window.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_STATE_ALWAYS_VISIBLE or WindowManager.LayoutParams.SOFT_INPUT_ADJUST_NOTHING)
        window.setGravity(Gravity.TOP)
        val d = resources.displayMetrics.density
        val panel = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(Color.parseColor("#EE15181F"))
            setPadding((16 * d).toInt(), (36 * d).toInt(), (16 * d).toInt(), (12 * d).toInt())
        }
        panel.addView(TextView(this).apply { text = "Jerry is listening (Gboard mic)"; setTextColor(Color.WHITE); textSize = 13f })
        box = EditText(this).apply {
            setTextColor(Color.WHITE); textSize = 17f; setBackgroundColor(Color.TRANSPARENT); minLines = 2
            addTextChangedListener(object : TextWatcher {
                override fun afterTextChanged(e: Editable?) { changedAt = SystemClock.uptimeMillis() }
                override fun beforeTextChanged(s: CharSequence?, a: Int, c: Int, d2: Int) {}
                override fun onTextChanged(s: CharSequence?, a: Int, c: Int, d2: Int) {}
            })
        }
        panel.addView(box, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        setContentView(panel, ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        window.setLayout(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)
    }

    override fun onResume() {
        super.onResume()
        box.requestFocus()
        h.postDelayed({ (getSystemService(INPUT_METHOD_SERVICE) as InputMethodManager).showSoftInput(box, InputMethodManager.SHOW_IMPLICIT) }, 300)
        h.postDelayed({ pressMic(0) }, 1100)
    }

    private fun pressMic(n: Int) {
        if (done) return
        val svc = JerryAccessibilityService.instance
        if (svc != null && svc.clickIme(micLabels)) {
            micPressed = true; pressedAt = SystemClock.uptimeMillis(); changedAt = pressedAt
            h.postDelayed(watch, 500)
        } else if (n < 8) h.postDelayed({ pressMic(n + 1) }, 600)
        else finishWith(null)
    }

    private val watch = object : Runnable {
        override fun run() {
            if (done) return
            val now = SystemClock.uptimeMillis()
            val t = box.text.toString().trim()
            when {
                t.isNotEmpty() && now - changedAt > 1700 -> finishWith(t)
                t.isEmpty() && now - pressedAt > 12_000 -> finishWith("")           // nothing heard
                now - born > 45_000 -> finishWith(t)
                else -> h.postDelayed(this, 400)
            }
        }
    }

    private fun finishWith(t: String?) {
        if (done) return
        done = true
        h.removeCallbacksAndMessages(null)
        try { (getSystemService(INPUT_METHOD_SERVICE) as InputMethodManager).hideSoftInputFromWindow(box.windowToken, 0) } catch (_: Throwable) {}
        finish()
        overridePendingTransition(0, 0)
        Handler(Looper.getMainLooper()).postDelayed({ GboardDictation.deliver(t) }, 350)
    }

    override fun onBackPressed() { finishWith("") }

    override fun onDestroy() {
        super.onDestroy()
        if (!done) { done = true; GboardDictation.deliver("") }
    }
}
