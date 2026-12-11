package com.techmallu.jerry

import android.app.Activity
import android.app.AlertDialog
import android.content.Intent
import android.graphics.Color
import android.os.Bundle
import android.text.InputType
import android.view.Gravity
import android.view.ViewGroup
import android.widget.EditText
import android.widget.HorizontalScrollView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import org.json.JSONArray
import org.json.JSONObject

/**
 * Flowchart maker (in Learning lessons): stack blocks — marked spots, taught workflows, open app, close app, type,
 * search, wait, back, home, scroll — and save them as one workflow. Run it with "run flowchart <name>".
 */
class FlowActivity : Activity() {
    private var blocks = JSONArray()
    private lateinit var listBox: LinearLayout
    private lateinit var nameBox: EditText
    private lateinit var saved: LinearLayout
    private var info = JSONObject()
    private val d by lazy { resources.displayMetrics.density }
    private fun dp(v: Int) = (v * d).toInt()

    private fun label(b: JSONObject): String = when (b.optString("t")) {
        "item" -> "Tap  " + b.optString("name")
        "flow" -> "Run  " + b.optString("name")
        "open" -> "Open  " + b.optString("label").ifEmpty { b.optString("pkg") }
        "close" -> "Close  " + b.optString("label").ifEmpty { b.optString("pkg") }
        "wait" -> "Wait  " + (b.optLong("ms", 1000) / 1000.0) + " s"
        "type" -> "Type  “" + b.optString("text") + "”"
        "scroll" -> "Scroll  " + b.optString("dir", "down")
        "google" -> "Google  “" + b.optString("query") + "”"
        "click_text" -> "Find and tap  “" + b.optString("text") + "”"
        "pick" -> "Open the best match for  “" + b.optString("text").ifEmpty { "{keyword}" } + "”"
        "read" -> "Read the screen, scrolling " + b.optInt("scrolls", 0) + " times"
        "gallery" -> "Swipe through " + b.optInt("n", 3) + " pictures"
        "report" -> "Say what was found"
        "url" -> "Open  " + b.optString("url")
        "zoom" -> "Zoom towards  “" + b.optString("text") + "”"
        "captcha_photo" -> "Read captcha (screenshot, Photos, Google Lens)"
        "paste_captcha" -> "Put the captcha / OTP in the box (keyboard chip or typing)"
        "otp_screen" -> "Read the newest OTP on the screen (lowest message)"
        "each" -> "For each  “" + b.optString("text") + "”:  tap it, then do the blocks below"
        "end_each" -> "End of each  (go to the next one)"
        "if_text" -> "If the screen shows  “" + b.optString("text") + "”  →  " + when (b.optString("do", "back_next")) { "skip" -> "next one"; "stop" -> "stop"; else -> "tap Back, next one" }
        "captcha" -> "Read captcha  " + b.optString("name") + "  with Google Lens"
        "search" -> "Press search"
        "back" -> "Press back"
        "home" -> "Press home"
        else -> b.optString("t")
    }

    private fun chip(t: String, on: () -> Unit) = TextView(this).apply {
        text = t; setTextColor(Color.WHITE); textSize = 13f; gravity = Gravity.CENTER
        setPadding(dp(12), dp(8), dp(12), dp(8)); setBackgroundColor(Color.parseColor("#33FFFFFF")); setOnClickListener { on() }
        layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT).apply { setMargins(dp(3), dp(4), dp(3), dp(4)) }
    }

    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setBackgroundColor(Color.parseColor("#0B1220")); setPadding(dp(12), dp(24), dp(12), dp(8)) }
        root.addView(TextView(this).apply { text = "Flowchart"; setTextColor(Color.WHITE); textSize = 22f })
        root.addView(TextView(this).apply { text = "Stack blocks, name it, Save. Run it by saying “run flowchart <name>”."; setTextColor(Color.parseColor("#9CA3AF")); textSize = 13f })
        saved = LinearLayout(this)
        root.addView(HorizontalScrollView(this).apply { addView(saved) })
        nameBox = EditText(this).apply { hint = "Flowchart name"; setTextColor(Color.WHITE); setHintTextColor(Color.GRAY); inputType = InputType.TYPE_CLASS_TEXT; textSize = 15f }
        root.addView(nameBox)
        listBox = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        root.addView(ScrollView(this).apply { addView(listBox) }, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))

        val add1 = LinearLayout(this); val add2 = LinearLayout(this); val add3 = LinearLayout(this)
        add1.addView(chip("+ Marked spot") { pickName("items", "Tap which spot?", "item") })
        add1.addView(chip("+ Workflow") { pickName("flows", "Run which workflow?", "flow") })
        add1.addView(chip("+ Open app") { pickApp("open") })
        add1.addView(chip("+ Close app") { pickApp("close") })
        add2.addView(chip("+ Google search") { askText("Words to search on Google") { add(JSONObject().put("t", "google").put("query", it)) } })
        add2.addView(chip("+ Find & tap text/site") { askText("Word, title or web address to find and tap") { add(JSONObject().put("t", "click_text").put("text", it)) } })
        add2.addView(chip("+ Type") { askText("Text to type") { add(JSONObject().put("t", "type").put("text", it)) } })
        add2.addView(chip("+ Search") { add(JSONObject().put("t", "search")) })
        add2.addView(chip("+ Wait") { askText("Seconds to wait", true) { add(JSONObject().put("t", "wait").put("ms", ((it.toDoubleOrNull() ?: 1.0) * 1000).toLong())) } })
        add2.addView(chip("+ Back") { add(JSONObject().put("t", "back")) })
        add2.addView(chip("+ Home") { add(JSONObject().put("t", "home")) })
        add3.addView(chip("+ Open best match") { add(JSONObject().put("t", "pick").put("text", "{keyword}")) })
        add3.addView(chip("+ Read screen") { askText("How many times to scroll down while reading (0 to 12)", true, "3") { add(JSONObject().put("t", "read").put("scrolls", (it.toIntOrNull() ?: 3).coerceIn(0, 12))) } })
        add3.addView(chip("+ Pictures") { askText("How many pictures to swipe through (1 to 10)", true, "3") { add(JSONObject().put("t", "gallery").put("n", (it.toIntOrNull() ?: 3).coerceIn(1, 10))) } })
        add3.addView(chip("+ Zoom to text") { askText("Text to zoom towards (for example User ID)") { add(JSONObject().put("t", "zoom").put("text", it)) } })
        add3.addView(chip("+ For each…") { askText("Button or words to tap for each item on the screen (for example Check Eligibility)") { add(JSONObject().put("t", "each").put("text", it).put("max", 40)) } })
        add3.addView(chip("+ End of each") { add(JSONObject().put("t", "end_each")) })
        add3.addView(chip("+ If screen shows…") { askText("If the screen shows these words (for example Ineligible)") { w -> chooseDo { d -> add(JSONObject().put("t", "if_text").put("text", w).put("do", d).put("wait", 6)) } } })
        add3.addView(chip("+ Read OTP from screen") { add(JSONObject().put("t", "otp_screen")) })
        add3.addView(chip("+ Captcha via Photos") { add(JSONObject().put("t", "captcha_photo")) })
        add3.addView(chip("+ Captcha (Google Lens)") { pickName("items", "Which marked spot is the captcha picture?", "captcha") })
        add3.addView(chip("+ Type captcha") { add(JSONObject().put("t", "paste_captcha")) })
        add3.addView(chip("+ Say findings") { add(JSONObject().put("t", "report")) })
        add2.addView(chip("+ Scroll") { add(JSONObject().put("t", "scroll").put("dir", "down")) })
        root.addView(HorizontalScrollView(this).apply { addView(add1) })
        root.addView(HorizontalScrollView(this).apply { addView(add2) })
        root.addView(HorizontalScrollView(this).apply { addView(add3) })
        val bar = LinearLayout(this).apply { gravity = Gravity.CENTER }
        bar.addView(chip("Save") { save() })
        bar.addView(chip("Save & run") { save(true) })
        bar.addView(chip("Delete") { confirmDelete(nameBox.text.toString().trim()) })
        bar.addView(chip("Clear") { blocks = JSONArray(); redraw() })
        bar.addView(chip("Close") { finish() })
        root.addView(bar)
        setContentView(root)
        reload(); redraw()
    }

    private fun reload() {
        Thread {
            val j = try { JSONObject(Brain.chartLists()) } catch (_: Exception) { JSONObject() }
            runOnUiThread {
                info = j; saved.removeAllViews()
                val ch = j.optJSONObject("charts") ?: JSONObject()
                val order = j.optJSONArray("order")
                val names = ArrayList<String>()
                if (order != null) for (x in 0 until order.length()) names.add(order.getString(x)) else for (k in ch.keys()) names.add(k)
                for ((n, k) in names.withIndex()) saved.addView(chip("${n + 1}. $k") {
                    nameBox.setText(k); blocks = ch.optJSONArray(k) ?: JSONArray(); redraw()
                }.also { it.setOnLongClickListener { confirmDelete(k); true } })
                val want = intent.getStringExtra("edit")
                if (want != null) {
                    intent.removeExtra("edit"); nameBox.setText(want)
                    blocks = ch.optJSONArray(want) ?: JSONArray().put(JSONObject().put("t", "flow").put("name", want))   // a recorded workflow becomes one block
                    redraw()
                }
                if (ch.length() == 0) saved.addView(TextView(this).apply { text = "No saved flowcharts yet"; setTextColor(Color.GRAY); textSize = 12f })
            }
        }.start()
    }

    /** Delete a saved flowchart (tap Delete with its name in the box, or long-press its number chip). */
    private fun confirmDelete(name: String) {
        if (name.isEmpty()) { Toast.makeText(this, "Pick a flowchart first (tap its number), then Delete.", Toast.LENGTH_SHORT).show(); return }
        AlertDialog.Builder(this).setTitle("Delete flowchart “$name”?").setMessage("The numbers of the flowcharts after it move up by one.")
            .setPositiveButton("Delete") { _, _ ->
                Thread {
                    val msg = Brain.chartDelete(name)
                    runOnUiThread { Toast.makeText(this, msg, Toast.LENGTH_SHORT).show(); nameBox.setText(""); blocks = JSONArray(); redraw(); reload() }
                }.start()
            }.setNegativeButton("Cancel", null).show()
    }

    private fun add(o: JSONObject) { blocks.put(o); redraw() }

    private fun redraw() {
        listBox.removeAllViews()
        for (i in 0 until blocks.length()) {
            val b = blocks.getJSONObject(i)
            val row = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL }
            row.addView(TextView(this).apply { text = "${i + 1}"; setTextColor(Color.parseColor("#22D3EE")); textSize = 16f; setPadding(0, 0, dp(10), 0) })
            row.addView(TextView(this).apply { text = label(b); setTextColor(Color.WHITE); textSize = 15f; setPadding(dp(10), dp(12), dp(10), dp(12)); setBackgroundColor(Color.parseColor("#22FFFFFF"))
                setOnClickListener { editBlock(b) } },
                LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
            row.addView(chip("↑") { move(i, -1) }); row.addView(chip("↓") { move(i, 1) }); row.addView(chip("✕") { remove(i) })
            listBox.addView(row)
            if (i < blocks.length() - 1) listBox.addView(TextView(this).apply { text = "↓"; setTextColor(Color.GRAY); gravity = Gravity.CENTER })
        }
        if (blocks.length() == 0) listBox.addView(TextView(this).apply { text = "Add blocks below."; setTextColor(Color.GRAY); setPadding(0, dp(20), 0, 0) })
    }

    /** Tap a block to change it: text, seconds, scroll direction; others are replaced or removed. */
    private fun editBlock(b: JSONObject) {
        when (b.optString("t")) {
            "type" -> askText("Text to type", false, b.optString("text")) { b.put("text", it); redraw() }
            "google" -> askText("Words to search on Google", false, b.optString("query")) { b.put("query", it); redraw() }
            "click_text" -> askText("Word, title or web address to find and tap", false, b.optString("text")) { b.put("text", it); redraw() }
            "wait" -> askText("Seconds to wait", true, (b.optLong("ms", 1000) / 1000.0).toString()) { b.put("ms", ((it.toDoubleOrNull() ?: 1.0) * 1000).toLong()); redraw() }
            "pick" -> askText("Words the result must contain ({keyword} = what you say)", false, b.optString("text")) { b.put("text", it); redraw() }
            "read" -> askText("Scroll down how many times while reading (0 to 12)", true, b.optInt("scrolls", 3).toString()) { b.put("scrolls", (it.toIntOrNull() ?: 3).coerceIn(0, 12)); redraw() }
            "gallery" -> askText("Swipe through how many pictures (1 to 10)", true, b.optInt("n", 3).toString()) { b.put("n", (it.toIntOrNull() ?: 3).coerceIn(1, 10)); redraw() }
            "scroll" -> AlertDialog.Builder(this).setItems(arrayOf("down", "up")) { _, w -> b.put("dir", if (w == 0) "down" else "up"); redraw() }.show()
            "zoom" -> askText("Text to zoom towards", false, b.optString("text")) { b.put("text", it); redraw() }
            "each" -> askText("Button or words to tap for each item", false, b.optString("text")) { b.put("text", it); redraw() }
            "if_text" -> askText("If the screen shows these words", false, b.optString("text")) { b.put("text", it); chooseDo { d -> b.put("do", d); redraw() } }
            "captcha" -> pickName("items", "Which marked spot is the captcha picture?", "captcha", b)
            "item", "flow" -> pickName(if (b.optString("t") == "item") "items" else "flows", "Choose another", b.optString("t"), b)
            "open", "close" -> pickApp(b.optString("t"), b)
            else -> Toast.makeText(this, "Nothing to change here. Use ✕ to remove it.", Toast.LENGTH_SHORT).show()
        }
    }

    private fun move(i: Int, by: Int) {
        val j = i + by
        if (j < 0 || j >= blocks.length()) return
        val a = blocks.get(i); blocks.put(i, blocks.get(j)); blocks.put(j, a); redraw()
    }

    private fun remove(i: Int) {
        val n = JSONArray(); for (k in 0 until blocks.length()) if (k != i) n.put(blocks.get(k)); blocks = n; redraw()
    }

    private fun pickName(key: String, title: String, type: String, replace: JSONObject? = null) {
        val names = ArrayList<String>(); val arr = info.optJSONArray(key)
        if (arr != null) for (i in 0 until arr.length()) names.add(arr.getString(i))
        if (names.isEmpty()) { Toast.makeText(this, "Nothing taught yet. Say “let’s learn”, or mark a spot, first.", Toast.LENGTH_LONG).show(); return }
        AlertDialog.Builder(this).setTitle(title).setItems(names.toTypedArray()) { _, w -> if (replace != null) { replace.put("name", names[w]); redraw() } else add(JSONObject().put("t", type).put("name", names[w])) }.show()
    }

    private fun pickApp(type: String, replace: JSONObject? = null) {
        val pm = packageManager
        val apps = try {
            pm.queryIntentActivities(Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0)
                .map { it.loadLabel(pm).toString() to it.activityInfo.packageName }.distinctBy { it.second }.sortedBy { it.first.lowercase() }
        } catch (_: Exception) { emptyList() }
        if (apps.isEmpty()) return
        AlertDialog.Builder(this).setTitle(if (type == "open") "Open which app?" else "Close which app?")
            .setItems(apps.map { it.first }.toTypedArray()) { _, w -> if (replace != null) { replace.put("pkg", apps[w].second).put("label", apps[w].first); redraw() } else add(JSONObject().put("t", type).put("pkg", apps[w].second).put("label", apps[w].first)) }.show()
    }

    /** What to do when the words are on the screen. */
    private fun chooseDo(got: (String) -> Unit) {
        val opts = arrayOf("Tap Back, then go to the next one", "Go to the next one (no Back)", "Stop the flowchart")
        val keys = arrayOf("back_next", "skip", "stop")
        AlertDialog.Builder(this).setTitle("Then what?").setItems(opts) { _, w -> got(keys[w]) }.show()
    }

    private fun askText(title: String, number: Boolean = false, start: String = "", got: (String) -> Unit) {
        val e = EditText(this).apply { setText(start); inputType = if (number) InputType.TYPE_CLASS_NUMBER or InputType.TYPE_NUMBER_FLAG_DECIMAL else InputType.TYPE_CLASS_TEXT }
        AlertDialog.Builder(this).setTitle(title).setView(e).setPositiveButton("Add") { _, _ -> got(e.text.toString()) }.setNegativeButton("Cancel", null).show()
    }

    private fun save(run: Boolean = false) {
        val name = nameBox.text.toString().trim()
        val arr = blocks.toString()
        Thread {
            val say = Brain.chartSave(name, arr)
            runOnUiThread {
                Toast.makeText(this, say, Toast.LENGTH_LONG).show(); reload()
                if (run && say.startsWith("Saved")) { JerryService.runText(this, "run flowchart $name"); finish() }
            }
        }.start()
    }
}
