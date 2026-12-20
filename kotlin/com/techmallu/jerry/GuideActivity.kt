package com.techmallu.jerry

import android.app.Activity
import android.graphics.Color
import android.os.Bundle
import android.text.Editable
import android.text.InputType
import android.text.TextWatcher
import android.view.ViewGroup
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import org.json.JSONArray

/** The Jerry guide: every feature, what it does and the best way to use it. Tap a title to open it; type to search. */
class GuideActivity : Activity() {
    private lateinit var box: LinearLayout
    private var data = JSONArray()
    private val open = HashSet<Int>()
    private val d by lazy { resources.displayMetrics.density }
    private fun dp(v: Int) = (v * d).toInt()

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        data = try { JSONArray(assets.open("guide.json").bufferedReader().use { it.readText() }) } catch (_: Exception) { JSONArray() }
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setBackgroundColor(Color.parseColor("#0B1220")); setPadding(dp(14), dp(26), dp(14), dp(8)) }
        root.addView(TextView(this).apply { text = "Jerry guide"; setTextColor(Color.WHITE); textSize = 24f })
        root.addView(TextView(this).apply { text = "Tap a feature to open it. Type to search."; setTextColor(Color.parseColor("#9CA3AF")); textSize = 13f })
        val q = EditText(this).apply { hint = "Search (e.g. youtube, resume, flowchart)"; setTextColor(Color.WHITE); setHintTextColor(Color.GRAY); inputType = InputType.TYPE_CLASS_TEXT; textSize = 15f }
        root.addView(q)
        box = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        root.addView(ScrollView(this).apply { addView(box) }, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        setContentView(root)
        q.addTextChangedListener(object : TextWatcher {
            override fun afterTextChanged(s: Editable?) { draw(s?.toString() ?: "") }
            override fun beforeTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
            override fun onTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
        })
        val start = intent.getStringExtra("q") ?: ""
        if (start.isNotBlank()) q.setText(start) else draw("")
    }

    private fun lines(a: JSONArray?) = buildString { if (a != null) for (i in 0 until a.length()) append("• ").append(a.getString(i)).append('\n') }.trimEnd()

    private fun draw(filter: String) {
        box.removeAllViews()
        val f = filter.trim().lowercase()
        var lastGroup = ""
        var shown = 0
        for (i in 0 until data.length()) {
            val g = data.getJSONObject(i)
            val hay = (g.optString("title") + " " + g.optString("what") + " " + lines(g.optJSONArray("how")) + " " + lines(g.optJSONArray("tips"))).lowercase()
            if (f.isNotEmpty() && !f.split(" ").all { hay.contains(it) }) continue
            shown++
            if (g.optString("group") != lastGroup) {
                lastGroup = g.optString("group")
                box.addView(TextView(this).apply { text = lastGroup.uppercase(); setTextColor(Color.parseColor("#22D3EE")); textSize = 12f; setPadding(0, dp(16), 0, dp(4)) })
            }
            val isOpen = f.isNotEmpty() || open.contains(i)
            val head = TextView(this).apply {
                text = (if (isOpen) "▾  " else "▸  ") + g.optString("title"); setTextColor(Color.WHITE); textSize = 16f
                setPadding(dp(12), dp(12), dp(12), dp(12)); setBackgroundColor(Color.parseColor("#22FFFFFF"))
                setOnClickListener { if (!open.add(i)) open.remove(i); draw(filter) }
            }
            box.addView(head, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { topMargin = dp(4) })
            if (isOpen) {
                val body = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(14), dp(8), dp(10), dp(8)) }
                body.addView(TextView(this).apply { text = g.optString("what"); setTextColor(Color.parseColor("#E5E7EB")); textSize = 14f })
                fun sec(title: String, a: JSONArray?) {
                    if (a == null || a.length() == 0) return
                    body.addView(TextView(this).apply { text = title; setTextColor(Color.parseColor("#22D3EE")); textSize = 13f; setPadding(0, dp(10), 0, dp(2)) })
                    body.addView(TextView(this).apply { text = lines(a); setTextColor(Color.WHITE); textSize = 14f; setTextIsSelectable(true) })
                }
                sec("How to use it", g.optJSONArray("how"))
                sec("Best way", g.optJSONArray("tips"))
                sec("Needs", g.optJSONArray("check"))
                box.addView(body)
            }
        }
        if (shown == 0) box.addView(TextView(this).apply { text = "Nothing found. Try another word."; setTextColor(Color.GRAY); setPadding(0, dp(20), 0, 0) })
    }
}
