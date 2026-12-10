package com.techmallu.jerry

import android.content.Context
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo
import org.json.JSONArray
import org.json.JSONObject

/**
 * "create a flowchart from opening flipkart": watches what you do (app opened, buttons tapped, text typed, scrolling) through
 * accessibility events and turns it into a flowchart when you say "save the flowchart". Taps are saved by the words on the button,
 * so the replay finds them again on the screen. Passwords are never recorded.
 */
object FlowRecorder {
    @Volatile var active = false
    private var name = ""
    private var ctxApp: Context? = null
    private val blocks = JSONArray()
    private var lastPkg = ""
    private var pendingType: String? = null
    private var pendingSearch = false
    private val SKIP_PKGS = Regex("systemui|inputmethod|keyboard|launcher|com\\.google\\.android\\.apps\\.nexuslauncher|miui\\.home")

    fun start(ctx: Context, chartName: String, pkg: String, label: String) {
        ctxApp = ctx.applicationContext; name = chartName; active = true
        while (blocks.length() > 0) blocks.remove(0)
        lastPkg = ""; pendingType = null; pendingSearch = false
        if (pkg.isNotBlank()) { lastPkg = pkg; blocks.put(JSONObject().put("t", "open").put("pkg", pkg).put("label", label)); blocks.put(JSONObject().put("t", "wait").put("ms", 3500)) }
    }

    private fun flushType() {
        val t = pendingType ?: return
        pendingType = null
        if (t.isBlank()) return
        blocks.put(JSONObject().put("t", "type").put("text", t))
        if (pendingSearch) blocks.put(JSONObject().put("t", "search")).put(JSONObject().put("t", "wait").put("ms", 3000))
        pendingSearch = false
    }

    private fun last(): JSONObject? = if (blocks.length() > 0) blocks.getJSONObject(blocks.length() - 1) else null

    fun onEvent(svc: JerryAccessibilityService, e: AccessibilityEvent) {
        if (!active || blocks.length() >= 60 || svc.isSelfGesture()) return
        val pkg = e.packageName?.toString() ?: return
        if (pkg == svc.packageName) return
        when (e.eventType) {
            AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED -> {
                if (SKIP_PKGS.containsMatchIn(pkg) || pkg == lastPkg || pkg == "android") return
                flushType()
                lastPkg = pkg
                blocks.put(JSONObject().put("t", "open").put("pkg", pkg).put("label", try { Apps.label(svc, pkg) } catch (_: Throwable) { pkg }))
                blocks.put(JSONObject().put("t", "wait").put("ms", 3000))
            }
            AccessibilityEvent.TYPE_VIEW_CLICKED -> {
                if (SKIP_PKGS.containsMatchIn(pkg)) return
                val src: AccessibilityNodeInfo? = try { e.source } catch (_: Throwable) { null }
                if (src != null && src.isPassword) return
                var txt = e.text?.joinToString(" ")?.trim().orEmpty()
                if (txt.isBlank()) txt = e.contentDescription?.toString()?.trim().orEmpty()
                if (txt.isBlank() && src != null) txt = (src.text?.toString() ?: src.contentDescription?.toString() ?: (if (android.os.Build.VERSION.SDK_INT >= 26) src.hintText?.toString() else null) ?: "").trim()
                if (txt.isBlank() || txt.length > 80) return
                flushType()
                val l = last()
                if (l != null && l.optString("t") == "click_text" && l.optString("text") == txt) return
                blocks.put(JSONObject().put("t", "click_text").put("text", txt))
                blocks.put(JSONObject().put("t", "wait").put("ms", 1800))
            }
            AccessibilityEvent.TYPE_VIEW_TEXT_CHANGED -> {
                val src: AccessibilityNodeInfo? = try { e.source } catch (_: Throwable) { null }
                if (src != null && src.isPassword) return
                val t = e.text?.joinToString("")?.trim().orEmpty()
                pendingType = t
                val hint = ((if (android.os.Build.VERSION.SDK_INT >= 26) src?.hintText?.toString() else null) ?: "") + " " + (src?.contentDescription ?: "") + " " + (src?.viewIdResourceName ?: "")
                pendingSearch = hint.contains("search", true)
            }
            AccessibilityEvent.TYPE_VIEW_SCROLLED -> {
                if (SKIP_PKGS.containsMatchIn(pkg)) return
                flushType()
                val dir = if (android.os.Build.VERSION.SDK_INT >= 28 && e.scrollDeltaY < 0) "up" else "down"
                val l = last()
                if (l != null && l.optString("t") == "wait" && blocks.length() >= 2) {
                    val p = blocks.getJSONObject(blocks.length() - 2)
                    if (p.optString("t") == "scroll" && p.optString("dir") == dir) return          // one block per run of scrolling
                }
                blocks.put(JSONObject().put("t", "scroll").put("dir", dir))
                blocks.put(JSONObject().put("t", "wait").put("ms", 900))
            }
        }
    }

    /** Stops recording and saves the flowchart. Returns what Jerry says. */
    fun stop(ctx: Context): String {
        if (!active) return "I'm not recording a flowchart."
        flushType()
        active = false
        // trailing waits are useless
        while (blocks.length() > 0 && blocks.getJSONObject(blocks.length() - 1).optString("t") == "wait") blocks.remove(blocks.length() - 1)
        if (blocks.length() == 0) return "I didn't see any steps, so nothing was saved."
        val n = blocks.length()
        val saved = Brain.chartSave(name, blocks.toString())
        return "Recorded $n blocks. $saved"
    }
}
